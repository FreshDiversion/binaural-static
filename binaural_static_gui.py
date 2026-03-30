"""
Binaural Static — GUI
RTL-SDR + binaural beats with a tkinter control panel.

Usage: python binaural_static_gui.py [--freq 300e6] [--gain 49.6] [--carrier 432]
"""

import sys
import os
import time
import math
import threading
import argparse
import numpy as np
import tkinter as tk

IS_WINDOWS = sys.platform == "win32"

SAMPLE_RATE_SDR   = 2.4e6
AUDIO_SAMPLE_RATE = 44100
FREQ_MIN_SDR      = 24e6
FREQ_MAX_SDR      = 1766e6
COSMIC_VARIANCE   = 0.5
MICRO_FLUTTER     = 0.05

# ── Palette ───────────────────────────────────────────────
BG     = "#0d0d0d"
BG2    = "#1a1a1a"
BG3    = "#262626"
FG     = "#e0e0e0"
DIM    = "#555555"
GREEN  = "#00ff88"
BLUE   = "#2288ff"
PURPLE = "#9944ff"
RED    = "#ff4040"


# ── DSP helpers ───────────────────────────────────────────

def journey_freq(elapsed, loop_duration, f_min, f_max):
    # Ping-pong: triangle wave over 2x loop_duration
    cycle = elapsed % (2 * loop_duration)
    t     = cycle if cycle <= loop_duration else 2 * loop_duration - cycle
    p     = t / loop_duration
    mid   = (f_max + f_min) / 2.0
    if p < 0.25:
        return f_max
    elif p < 0.50:
        return f_max - (p - 0.25) / 0.25 * (f_max - mid)
    elif p < 0.75:
        return mid - (p - 0.50) / 0.25 * (mid - f_min)
    elif p < 0.90:
        return f_min + (p - 0.75) / 0.15 * (f_max - f_min)
    else:
        return f_max


def cosmic_influence(samples):
    return COSMIC_VARIANCE * math.sin(np.var(np.abs(samples)) * 1000)


# ── App ───────────────────────────────────────────────────

class App:
    def __init__(self, root, args):
        self.root          = root
        self.args          = args
        self.current_freq  = args.freq
        self.mix           = args.mix
        self.loop_duration = args.loop_duration
        self.sdr           = None
        self.audio_stream  = None
        self.available_gains    = []
        self.current_gain_index = 0
        self.audio_start_time   = None
        self.running        = False
        self.journey_paused = False
        self.paused_pct     = None
        self.scanning       = False
        self.scan_direction = 1

        self.audio_state = {
            "beat_freq":    args.freq_max,
            "phase_left":   0.0,
            "phase_right":  0.0,
            "cosmic_samples": None,
        }

        self._build_ui()
        threading.Thread(target=self._init_and_run, daemon=True).start()

    # ── UI construction ───────────────────────────────────

    def _build_ui(self):
        r = self.root
        r.title("Binaural Static")
        r.configure(bg=BG)
        r.resizable(False, False)

        MONO   = "Courier New"
        PAD    = 14
        W      = 400     # content width

        def label(parent, text, size=9, color=FG, bold=False, **kw):
            weight = "bold" if bold else "normal"
            return tk.Label(parent, text=text, font=(MONO, size, weight),
                            bg=kw.pop("bg", BG), fg=color, **kw)

        def hsep(parent):
            tk.Frame(parent, height=1, bg=BG3).pack(fill="x", padx=PAD, pady=3)

        def row_frame(parent, bg=BG):
            return tk.Frame(parent, bg=bg)

        # ── Header ────────────────────────────────────────
        label(r, "BINAURAL STATIC", size=16, color=GREEN, bold=True).pack(pady=(PAD, 1))
        label(r, "RTL-SDR  ·  Brainwave Entrainment", size=9, color=DIM).pack(pady=(0, PAD//2))
        hsep(r)

        # ── Status grid ───────────────────────────────────
        stat_bg = BG2
        stat_frame = tk.Frame(r, bg=stat_bg, padx=PAD, pady=8)

        def stat_col(parent, title, default_val, attr):
            col = tk.Frame(parent, bg=stat_bg)
            label(col, title, size=8, color=DIM, bg=stat_bg).pack()
            val = tk.Label(col, text=default_val, font=(MONO, 13, "bold"),
                           bg=stat_bg, fg=GREEN, width=12)
            val.pack()
            setattr(self, attr, val)
            return col

        grid = row_frame(stat_frame, bg=stat_bg)
        stat_col(grid, "FREQUENCY",  "—",     "lbl_freq").pack(side="left", padx=8)
        tk.Frame(grid, width=1, bg=BG3).pack(side="left", fill="y", pady=4)
        stat_col(grid, "GAIN",       "—",     "lbl_gain").pack(side="left", padx=8)
        tk.Frame(grid, width=1, bg=BG3).pack(side="left", fill="y", pady=4)
        stat_col(grid, "ΔFREQ",      "—",     "lbl_beat").pack(side="left", padx=8)
        tk.Frame(grid, width=1, bg=BG3).pack(side="left", fill="y", pady=4)
        stat_col(grid, "JOURNEY",    "—",     "lbl_journey").pack(side="left", padx=8)
        grid.pack()

        # Journey progress bar
        self.journey_canvas = tk.Canvas(stat_frame, width=W - PAD * 2, height=14,
                                         bg=BG3, highlightthickness=0)
        self.journey_canvas.pack(pady=(6, 2))

        self.lbl_phase = tk.Label(stat_frame, text="", font=(MONO, 8),
                                   bg=stat_bg, fg=BLUE)
        self.lbl_phase.pack()

        stat_frame.pack(fill="x", padx=PAD, pady=4)
        hsep(r)

        # ── Frequency controls ────────────────────────────
        label(r, "FREQUENCY", size=8, color=DIM, bold=True).pack(pady=(6, 3))

        freq_row = row_frame(r)
        for txt, delta in [("−100M", -100e6), ("−10M", -10e6), ("−1M", -1e6), ("−100k", -0.1e6)]:
            self._ctrl_btn(freq_row, txt, lambda d=delta: self.shift_freq(d)).pack(side="left", padx=2)
        tk.Frame(freq_row, width=8, bg=BG).pack(side="left")
        for txt, delta in [("+100k", 0.1e6), ("+1M", 1e6), ("+10M", 10e6), ("+100M", 100e6)]:
            self._ctrl_btn(freq_row, txt, lambda d=delta: self.shift_freq(d)).pack(side="left", padx=2)
        freq_row.pack(pady=(0, 4))

        scan_row = row_frame(r)
        self.btn_scan = self._ctrl_btn(scan_row, "SCAN", self.toggle_scan, width=10)
        self.btn_scan.pack(side="left", padx=(0, 8))
        label(scan_row, "speed  MHz/s", size=8, color=DIM).pack(side="left")
        self.scan_speed_var = tk.DoubleVar(value=50)
        tk.Scale(scan_row, variable=self.scan_speed_var, from_=1, to=500, resolution=1,
                 orient="horizontal", length=160,
                 bg=BG, fg=FG, troughcolor=BG3, highlightthickness=0,
                 activebackground=GREEN, sliderrelief="flat", showvalue=True,
                 font=(MONO, 8)).pack(side="left")
        scan_row.pack(pady=(0, 6))
        hsep(r)

        # ── Gain controls ─────────────────────────────────
        label(r, "GAIN", size=8, color=DIM, bold=True).pack(pady=(6, 3))

        gain_row = row_frame(r)
        self._ctrl_btn(gain_row, "−", self.gain_down, width=4).pack(side="left", padx=6)
        self.lbl_gain_step = tk.Label(gain_row, text="step —/—",
                                       font=(MONO, 9), bg=BG, fg=FG, width=14)
        self.lbl_gain_step.pack(side="left")
        self._ctrl_btn(gain_row, "+", self.gain_up, width=4).pack(side="left", padx=6)
        gain_row.pack(pady=(0, 6))
        hsep(r)

        # ── Mix slider ────────────────────────────────────
        label(r, "MIX   0 = pure static  ·  1 = full ring modulation", size=8, color=DIM, bold=True).pack(pady=(6, 3))

        self.mix_var = tk.DoubleVar(value=self.mix)
        tk.Scale(r, variable=self.mix_var, from_=0.0, to=1.0, resolution=0.01,
                 orient="horizontal", length=W - PAD * 2,
                 bg=BG, fg=FG, troughcolor=BG3, highlightthickness=0,
                 activebackground=GREEN, sliderrelief="flat", showvalue=True,
                 font=(MONO, 8),
                 command=lambda v: setattr(self, "mix", float(v))).pack(pady=(0, 6))
        hsep(r)

        # ── Journey speed ─────────────────────────────────
        label(r, "JOURNEY SPEED   (minutes per cycle)", size=8, color=DIM, bold=True).pack(pady=(6, 3))

        self.loop_dur_var = tk.DoubleVar(value=self.loop_duration / 60.0)
        tk.Scale(r, variable=self.loop_dur_var, from_=1, to=60, resolution=1,
                 orient="horizontal", length=W - PAD * 2,
                 bg=BG, fg=FG, troughcolor=BG3, highlightthickness=0,
                 activebackground=GREEN, sliderrelief="flat", showvalue=True,
                 font=(MONO, 8),
                 command=lambda v: setattr(self, "loop_duration", float(v) * 60)).pack(pady=(0, 6))
        hsep(r)

        # ── Pause journey ────────────────────────────────
        self.btn_pause = tk.Button(r, text="PAUSE JOURNEY", font=(MONO, 9, "bold"),
                                    bg=BG3, fg=FG, activebackground="#333333",
                                    relief="flat", padx=16, pady=6,
                                    cursor="hand2", command=self.toggle_pause)
        self.btn_pause.pack(pady=(6, 2))
        hsep(r)

        # ── Status bar + stop button ──────────────────────
        self.lbl_status = tk.Label(r, text="Initializing…",
                                    font=(MONO, 9), bg=BG, fg=DIM)
        self.lbl_status.pack(pady=(6, 4))

        self.btn_stop = tk.Button(r, text="STOP", font=(MONO, 11, "bold"),
                                   bg=RED, fg="white", activebackground="#cc2222",
                                   relief="flat", padx=28, pady=8,
                                   cursor="hand2", command=self.stop, state="disabled")
        self.btn_stop.pack(pady=(0, PAD))

    def _ctrl_btn(self, parent, text, command, width=6):
        return tk.Button(parent, text=text, command=command,
                         font=("Courier New", 9), bg=BG3, fg=FG,
                         activebackground="#333333", relief="flat",
                         padx=4, pady=5, width=width, cursor="hand2")

    # ── Actions ───────────────────────────────────────────

    def shift_freq(self, delta):
        self.current_freq = max(FREQ_MIN_SDR, min(FREQ_MAX_SDR, self.current_freq + delta))
        if self.sdr:
            try:
                self.sdr.center_freq = self.current_freq
            except Exception:
                pass

    def gain_up(self):
        if self.available_gains and self.current_gain_index < len(self.available_gains) - 1:
            self.current_gain_index += 1
            self._apply_gain()

    def gain_down(self):
        if self.available_gains and self.current_gain_index > 0:
            self.current_gain_index -= 1
            self._apply_gain()

    def _apply_gain(self):
        if self.sdr:
            try:
                self.sdr.gain = self.available_gains[self.current_gain_index]
            except Exception:
                pass

    def toggle_scan(self):
        self.scanning = not self.scanning
        if self.scanning:
            self.btn_scan.configure(text="PAUSE SCAN", fg=GREEN)
        else:
            self.btn_scan.configure(text="SCAN", fg=FG)

    def toggle_pause(self):
        self.journey_paused = not self.journey_paused
        if self.journey_paused:
            self.btn_pause.configure(text="RESUME JOURNEY", fg=GREEN)
        else:
            self.paused_pct = None
            self.btn_pause.configure(text="PAUSE JOURNEY", fg=FG)

    def stop(self):
        self.running = False

    def set_status(self, msg, color=DIM):
        self.root.after(0, lambda: self.lbl_status.configure(text=msg, fg=color))

    # ── Init + capture thread ─────────────────────────────

    def _init_and_run(self):
        if IS_WINDOWS and hasattr(os, "add_dll_directory"):
            os.add_dll_directory(os.path.dirname(os.path.abspath(__file__)))

        self.set_status("Loading pyrtlsdr…")
        try:
            from rtlsdr import RtlSdr
        except ImportError as e:
            self.set_status(f"ERROR: {e}", RED)
            return

        self.set_status("Connecting to RTL-SDR…")
        try:
            self.sdr = RtlSdr()
            self.sdr.sample_rate = SAMPLE_RATE_SDR
            self.sdr.center_freq = self.current_freq
            gains = [g / 10.0 for g in self.sdr.get_gains()]
            self.available_gains = gains
            self.current_gain_index = min(
                range(len(gains)), key=lambda i: abs(gains[i] - self.args.gain))
            self.sdr.gain = gains[self.current_gain_index]
        except Exception as e:
            self.set_status(f"RTL-SDR error: {e}", RED)
            return

        self.set_status("Starting audio…")
        try:
            import sounddevice as sd
        except ImportError:
            self.set_status("sounddevice not installed  (pip install sounddevice)", RED)
            self.sdr.close()
            return

        self.audio_start_time = time.time()
        args = self.args

        def audio_callback(outdata, frames, time_info, status):
            try:
                elapsed = time.time() - self.audio_start_time
                if not self.journey_paused:
                    target = journey_freq(elapsed, self.loop_duration, args.freq_min, args.freq_max)

                    if self.audio_state["cosmic_samples"] is not None:
                        target += cosmic_influence(self.audio_state["cosmic_samples"])

                    target += np.random.uniform(-MICRO_FLUTTER, MICRO_FLUTTER)
                    self.audio_state["beat_freq"] = self.audio_state["beat_freq"] * 0.99 + target * 0.01

                t    = np.arange(frames) / AUDIO_SAMPLE_RATE
                base = args.carrier
                beat = self.audio_state["beat_freq"]
                ph_l = self.audio_state["phase_left"]
                ph_r = self.audio_state["phase_right"]

                am_left  = np.sin(2 * np.pi * base         * t + ph_l)
                am_right = np.sin(2 * np.pi * (base + beat) * t + ph_r)

                self.audio_state["phase_left"]  = (ph_l + 2 * np.pi * base         * frames / AUDIO_SAMPLE_RATE) % (2 * np.pi)
                self.audio_state["phase_right"] = (ph_r + 2 * np.pi * (base + beat) * frames / AUDIO_SAMPLE_RATE) % (2 * np.pi)

                depth = self.mix
                rf    = self.audio_state["cosmic_samples"]
                if rf is not None:
                    step = len(rf) // frames
                    if step > 0:
                        rf_r = np.real(rf[::step][:frames]); rf_r /= (np.max(np.abs(rf_r)) + 1e-10)
                        rf_i = np.imag(rf[::step][:frames]); rf_i /= (np.max(np.abs(rf_i)) + 1e-10)
                        left  = rf_r * (1.0 - depth + depth * am_left)  * 0.4
                        right = rf_i * (1.0 - depth + depth * am_right) * 0.4
                    else:
                        left = np.zeros(frames); right = np.zeros(frames)
                else:
                    left = np.zeros(frames); right = np.zeros(frames)

                outdata[:, 0] = left
                outdata[:, 1] = right
            except Exception:
                outdata.fill(0)

        try:
            self.audio_stream = sd.OutputStream(
                samplerate=AUDIO_SAMPLE_RATE, channels=2,
                callback=audio_callback, blocksize=args.buffer)
            self.audio_stream.start()
        except Exception as e:
            self.set_status(f"Audio error: {e}", RED)
            self.sdr.close()
            return

        self.running = True
        self.root.after(0, lambda: self.btn_stop.configure(state="normal"))
        self.set_status("Running — put on headphones", GREEN)
        self.root.after(200, self._update_display)

        try:
            while self.running:
                try:
                    self.audio_state["cosmic_samples"] = self.sdr.read_samples(120000)
                except Exception as e:
                    self.set_status(f"SDR read error: {e}", RED)
                    break
        finally:
            self._shutdown()

    def _shutdown(self):
        self.running = False
        self.set_status("Stopped.")
        for obj, method in [(self.audio_stream, "stop"), (self.audio_stream, "close"), (self.sdr, "close")]:
            try:
                getattr(obj, method)()
            except Exception:
                pass
        self.root.after(0, lambda: self.btn_stop.configure(state="disabled", text="STOPPED"))

    # ── Display refresh (main thread, every 150 ms) ────────

    def _update_display(self):
        if not self.audio_start_time:
            self.root.after(150, self._update_display)
            return

        elapsed    = time.time() - self.audio_start_time
        loop_dur   = self.loop_duration

        # Frequency scan (ping-pong across full SDR range)
        if self.scanning:
            step = self.scan_speed_var.get() * 1e6 * 0.15  # MHz/s × 150ms
            self.current_freq += step * self.scan_direction
            if self.current_freq >= FREQ_MAX_SDR:
                self.current_freq = FREQ_MAX_SDR
                self.scan_direction = -1
            elif self.current_freq <= FREQ_MIN_SDR:
                self.current_freq = FREQ_MIN_SDR
                self.scan_direction = 1
            if self.sdr:
                try:
                    self.sdr.center_freq = self.current_freq
                except Exception:
                    pass
        if self.journey_paused and self.paused_pct is not None:
            pct = self.paused_pct
        else:
            cycle       = elapsed % (2 * loop_dur)
            journey_pos = cycle if cycle <= loop_dur else 2 * loop_dur - cycle
            pct         = journey_pos / loop_dur
            if self.journey_paused:
                self.paused_pct = pct

        self.lbl_freq.configure(text=f"{self.current_freq / 1e6:.2f} MHz")

        if self.available_gains:
            g = self.available_gains[self.current_gain_index]
            n = len(self.available_gains)
            self.lbl_gain.configure(text=f"{g:.1f} dB")
            self.lbl_gain_step.configure(text=f"step {self.current_gain_index + 1}/{n}")

        beat = self.audio_state["beat_freq"]
        self.lbl_beat.configure(text=f"{beat:.2f} Hz")

        pos_min  = journey_pos / 60.0
        loop_min = loop_dur / 60.0
        self.lbl_journey.configure(text=f"{pos_min:.1f}/{loop_min:.0f} min")

        self._draw_journey(pct)

        phases = [
            (0.25, "Alpha  ·  alert, curious",       BLUE),
            (0.50, "Alpha → Theta  ·  deepening",     BLUE),
            (0.75, "Theta  ·  deep receptivity",      PURPLE),
            (0.90, "Theta → Alpha  ·  returning",     BLUE),
            (1.00, "Alpha  ·  completion",             BLUE),
        ]
        for threshold, name, color in phases:
            if pct < threshold:
                self.lbl_phase.configure(text=name, fg=color)
                break

        self.root.after(150, self._update_display)

    def _draw_journey(self, pct):
        c = self.journey_canvas
        c.delete("all")
        W = int(c["width"])
        H = int(c["height"])

        # zone bands (stippled background)
        zones = [(0.00, 0.25, BLUE), (0.25, 0.50, "#4466dd"),
                 (0.50, 0.75, PURPLE), (0.75, 0.90, "#4466dd"), (0.90, 1.00, BLUE)]
        for s, e, col in zones:
            c.create_rectangle(int(s * W), 0, int(e * W), H,
                                fill=col, outline="", stipple="gray25")

        # filled progress
        fw = int(pct * W)
        if fw > 0:
            c.create_rectangle(0, 0, fw, H, fill=GREEN, outline="")

        # playhead
        c.create_line(fw, 0, fw, H, fill="white", width=2)


# ── CLI args ──────────────────────────────────────────────

def parse_args():
    p = argparse.ArgumentParser(
        description="Binaural Static GUI — RTL-SDR + binaural beats")
    p.add_argument("--freq",          type=float, default=300e6,  help="SDR center frequency Hz")
    p.add_argument("--gain",          type=float, default=49.6,   help="SDR gain dB")
    p.add_argument("--carrier",       type=float, default=432.0,  help="Binaural carrier Hz")
    p.add_argument("--mix",           type=float, default=1.0,    help="AM depth 0=pure static  1=full ring modulation")
    p.add_argument("--loop-duration", type=float, default=1200,   help="Journey cycle seconds")
    p.add_argument("--freq-min",      type=float, default=5.0,    help="Lowest beat Hz (Theta)")
    p.add_argument("--freq-max",      type=float, default=9.0,    help="Highest beat Hz (Alpha)")
    p.add_argument("--buffer",        type=int,   default=2048,   help="Audio buffer samples")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    root = tk.Tk()
    app  = App(root, args)

    def on_close():
        app.stop()
        root.after(400, root.destroy)

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.bind("<q>", lambda e: on_close())
    root.mainloop()
