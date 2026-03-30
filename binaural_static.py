"""
Binaural Static — Audio-Only RTL-SDR Demo
Extracted from "Is Anyone Home" by Todd Holoubek

Captures RF static from an RTL-SDR dongle and outputs binaural audio
through headphones. No video, no Spout, no TouchDesigner dependencies.

Usage: python binaural_static.py [--freq 300e6] [--gain 49.6] [--carrier 432]
"""

import sys
import os
import time
import argparse
import platform
import math
import numpy as np

# Platform-specific keyboard input
IS_WINDOWS = platform.system() == "Windows"
if IS_WINDOWS:
    import msvcrt
else:
    import select
    import termios
    import tty
    import atexit

# Arrow key constants (Windows msvcrt uses two-byte sequences)
KEY_UP = "UP"
KEY_DOWN = "DOWN"
KEY_LEFT = "LEFT"
KEY_RIGHT = "RIGHT"


def get_key_nonblocking():
    """Return a key string if one is available, else None. Cross-platform."""
    if IS_WINDOWS:
        if not msvcrt.kbhit():
            return None
        ch = msvcrt.getch()
        if ch in (b"\x00", b"\xe0"):
            # Arrow / special key — read second byte
            ch2 = msvcrt.getch()
            mapping = {b"H": KEY_UP, b"P": KEY_DOWN, b"K": KEY_LEFT, b"M": KEY_RIGHT}
            return mapping.get(ch2)
        return ch.decode("latin-1", errors="replace")
    else:
        # Unix: check stdin with select
        if select.select([sys.stdin], [], [], 0)[0]:
            ch = sys.stdin.read(1)
            if ch == "\x1b":
                # Escape sequence — try to read more
                if select.select([sys.stdin], [], [], 0.05)[0]:
                    ch2 = sys.stdin.read(1)
                    if ch2 == "[" and select.select([sys.stdin], [], [], 0.05)[0]:
                        ch3 = sys.stdin.read(1)
                        mapping = {"A": KEY_UP, "B": KEY_DOWN, "D": KEY_LEFT, "C": KEY_RIGHT}
                        return mapping.get(ch3)
                return None  # bare Escape
            return ch
        return None


def setup_terminal():
    """Put terminal in raw mode on Unix. Returns cleanup function."""
    if IS_WINDOWS:
        return lambda: None
    old_settings = termios.tcgetattr(sys.stdin)

    def restore():
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)

    tty.setcbreak(sys.stdin.fileno())
    atexit.register(restore)
    return restore


def calculate_journey_frequency(time_elapsed, loop_duration, freq_min, freq_max):
    """
    Calculate target binaural beat frequency based on brainwave journey.

    Journey map (proportional to loop_duration):
    0-25%:   freq_max (Alpha — curious, alert)
    25-50%:  freq_max -> mid (Alpha -> Theta — deepening)
    50-75%:  mid -> freq_min (Theta — deep receptivity)
    75-90%:  freq_min -> freq_max (returning to Alpha)
    90-100%: freq_max (completion, loop restart)
    """
    t = time_elapsed % loop_duration
    p = t / loop_duration  # 0.0 to 1.0

    mid = (freq_max + freq_min) / 2.0

    if p < 0.25:
        return freq_max
    elif p < 0.50:
        progress = (p - 0.25) / 0.25
        return freq_max - progress * (freq_max - mid)
    elif p < 0.75:
        progress = (p - 0.50) / 0.25
        return mid - progress * (mid - freq_min)
    elif p < 0.90:
        progress = (p - 0.75) / 0.15
        return freq_min + progress * (freq_max - freq_min)
    else:
        return freq_max


def calculate_cosmic_influence(samples, cosmic_variance=0.5):
    """
    Calculate frequency modulation based on RF signal variance.
    Higher signal variance = higher frequency shift.
    """
    signal_variance = np.var(np.abs(samples))
    return cosmic_variance * math.sin(signal_variance * 1000)


def parse_args():
    p = argparse.ArgumentParser(
        description="Binaural Static — RF static + binaural beats from an RTL-SDR dongle"
    )
    p.add_argument("--freq", type=float, default=300e6, help="SDR center frequency in Hz (default: 300 MHz)")
    p.add_argument("--gain", type=float, default=49.6, help="SDR gain in dB (default: 49.6)")
    p.add_argument("--carrier", type=float, default=432.0, help="Binaural carrier frequency in Hz (default: 432)")
    p.add_argument("--mix", type=float, default=1.0, help="AM depth 0=pure unmodulated static, 1=full ring modulation (default: 1.0)")
    p.add_argument("--loop-duration", type=float, default=1200, help="Journey cycle length in seconds (default: 1200)")
    p.add_argument("--freq-min", type=float, default=5.0, help="Lowest beat frequency / Theta in Hz (default: 5.0)")
    p.add_argument("--freq-max", type=float, default=9.0, help="Highest beat frequency / Alpha in Hz (default: 9.0)")
    p.add_argument("--buffer", type=int, default=2048, help="Audio buffer size (default: 2048)")
    return p.parse_args()


def main():
    args = parse_args()

    SAMPLE_RATE_SDR = 2.4e6  # RTL-SDR sample rate
    AUDIO_SAMPLE_RATE = 44100
    COSMIC_VARIANCE = 0.5
    MICRO_FLUTTER = 0.05

    # RTL-SDR frequency limits
    FREQ_MIN_SDR = 24e6
    FREQ_MAX_SDR = 1766e6

    # ── Import RTL-SDR ──────────────────────────────────────────
    # Python 3.8+ no longer searches CWD for DLLs; add script dir explicitly
    if IS_WINDOWS and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(os.path.dirname(os.path.abspath(__file__)))

    try:
        from rtlsdr import RtlSdr
    except ImportError as e:
        if "DLL" in str(e) or "library" in str(e).lower():
            print("ERROR: Could not load rtlsdr native library.")
            print("  Ensure rtlsdr.dll and libusb-1.0.dll are next to this script,")
            print("  or install the WinUSB driver via Zadig.")
        else:
            print("ERROR: pyrtlsdr not installed.")
            print("  pip install pyrtlsdr")
            print("  Also ensure librtlsdr is installed (Zadig on Windows).")
        sys.exit(1)

    # ── Import sounddevice ──────────────────────────────────────
    try:
        import sounddevice as sd
    except ImportError:
        print("ERROR: sounddevice not installed.")
        print("  pip install sounddevice")
        sys.exit(1)

    # ── Initialize RTL-SDR ──────────────────────────────────────
    print("=" * 60)
    print("BINAURAL STATIC — RTL-SDR Audio Demo")
    print("=" * 60)
    print("\nInitializing RTL-SDR...")

    try:
        sdr = RtlSdr()
        sdr.sample_rate = SAMPLE_RATE_SDR
        sdr.center_freq = args.freq

        # Discover hardware gain steps
        available_gains_tenths = sdr.get_gains()
        available_gains = [g / 10.0 for g in available_gains_tenths]

        print(f"  Available gains: {len(available_gains)} steps "
              f"({available_gains[0]:.1f} – {available_gains[-1]:.1f} dB)")

        # Snap to nearest hardware gain
        current_gain_index = min(
            range(len(available_gains)),
            key=lambda i: abs(available_gains[i] - args.gain),
        )
        sdr.gain = available_gains[current_gain_index]

        try:
            device_name = sdr.get_device_name()
            print(f"  Device: {device_name}")
        except AttributeError:
            print("  Device: RTL-SDR detected")

        print(f"  Sample rate: {sdr.sample_rate / 1e6:.1f} MSPS")
        print(f"  Frequency: {sdr.center_freq / 1e6:.2f} MHz")
        print(f"  Gain: {sdr.gain:.1f} dB (step {current_gain_index + 1}/{len(available_gains)})")

    except Exception as e:
        print(f"\nERROR: Could not initialize RTL-SDR: {e}")
        print("\nTroubleshooting:")
        print("  1. Check USB connection")
        print("  2. Windows: install WinUSB driver via Zadig")
        print("  3. Linux: install librtlsdr (apt install librtlsdr-dev)")
        print("  4. Try unplugging and replugging the dongle")
        print("  5. Check Device Manager / lsusb for the device")
        sys.exit(1)

    # ── Audio setup ─────────────────────────────────────────────
    print(f"\nAudio configuration:")
    print(f"  Carrier: {args.carrier:.1f} Hz")
    print(f"  AM depth: {args.mix:.2f}  (0=pure static, 1=full ring modulation)")
    print(f"  Journey: {args.loop_duration / 60:.0f}-min loop, "
          f"{args.freq_min:.1f} – {args.freq_max:.1f} Hz beat range")
    print(f"  Buffer: {args.buffer} samples")

    audio_start_time = time.time()

    # Shared state between main thread and audio callback
    audio_state = {
        "beat_freq": args.freq_max,
        "phase_left": 0.0,
        "phase_right": 0.0,
        "cosmic_samples": None,
    }

    def audio_callback(outdata, frames, time_info, status):
        if status:
            print(f"\nAudio status: {status}")

        try:
            elapsed = time.time() - audio_start_time
            target = calculate_journey_frequency(
                elapsed, args.loop_duration, args.freq_min, args.freq_max
            )

            # Add cosmic influence if we have RF samples
            if audio_state["cosmic_samples"] is not None:
                target += calculate_cosmic_influence(
                    audio_state["cosmic_samples"], COSMIC_VARIANCE
                )

            # Add micro-flutter for organic feel
            target += np.random.uniform(-MICRO_FLUTTER, MICRO_FLUTTER)

            # Smooth transition
            audio_state["beat_freq"] = audio_state["beat_freq"] * 0.99 + target * 0.01

            # AM modulators at the two carrier frequencies
            # These modulate the noise — they are never heard directly as tones
            t = np.arange(frames) / AUDIO_SAMPLE_RATE
            base_freq = args.carrier
            beat = audio_state["beat_freq"]

            am_left  = np.sin(2 * np.pi * base_freq * t + audio_state["phase_left"])
            am_right = np.sin(2 * np.pi * (base_freq + beat) * t + audio_state["phase_right"])

            # Update phases for continuity
            audio_state["phase_left"] = (
                audio_state["phase_left"]
                + 2 * np.pi * base_freq * frames / AUDIO_SAMPLE_RATE
            ) % (2 * np.pi)
            audio_state["phase_right"] = (
                audio_state["phase_right"]
                + 2 * np.pi * (base_freq + beat) * frames / AUDIO_SAMPLE_RATE
            ) % (2 * np.pi)

            # Ring-modulate RF static with carrier — binaural beat from noise, no pure tone
            if audio_state["cosmic_samples"] is not None:
                rf_samples = audio_state["cosmic_samples"]

                # Stride-based downsample from SDR rate to audio frames
                step = len(rf_samples) // frames
                if step > 0:
                    rf_real = np.real(rf_samples[::step][:frames])
                    rf_imag = np.imag(rf_samples[::step][:frames])

                    # Normalize
                    rf_real = rf_real / (np.max(np.abs(rf_real)) + 1e-10)
                    rf_imag = rf_imag / (np.max(np.abs(rf_imag)) + 1e-10)

                    # mix=0 → pure unmodulated static, mix=1 → full ring modulation
                    depth = args.mix
                    left  = rf_real * (1.0 - depth + depth * am_left)  * 0.4
                    right = rf_imag * (1.0 - depth + depth * am_right) * 0.4
                else:
                    left  = np.zeros(frames)
                    right = np.zeros(frames)
            else:
                # No RF data yet — silence
                left  = np.zeros(frames)
                right = np.zeros(frames)

            outdata[:, 0] = left
            outdata[:, 1] = right

        except Exception:
            outdata.fill(0)

    try:
        audio_stream = sd.OutputStream(
            samplerate=AUDIO_SAMPLE_RATE,
            channels=2,
            callback=audio_callback,
            blocksize=args.buffer,
        )
        audio_stream.start()
        print(f"  Audio stream started ({AUDIO_SAMPLE_RATE} Hz, {args.buffer} buffer)")
    except Exception as e:
        print(f"\nERROR: Could not start audio: {e}")
        print("  Check that an audio output device is available.")
        sdr.close()
        sys.exit(1)

    # ── Controls ────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("CONTROLS")
    print("=" * 60)
    print("  q .............. Quit")
    print("  +/- ............ Gain up/down (hardware steps)")
    print("  w/s ............ Frequency +/- 100 MHz")
    print("  a/d ............ Frequency +/- 10 MHz")
    print("  Up/Down ........ Frequency +/- 1 MHz")
    print("  Left/Right ..... Frequency +/- 100 kHz")
    print("=" * 60)
    print("\nListening... (put on headphones)\n")

    # ── Terminal setup ──────────────────────────────────────────
    restore_terminal = setup_terminal()

    # ── Main capture loop ───────────────────────────────────────
    # Read enough samples per loop iteration to feed the audio callback
    # ~0.05 sec worth at 2.4 MSPS = 120000 complex samples
    READ_SIZE = 120000
    current_freq = args.freq

    try:
        while True:
            # Capture RF samples
            try:
                samples = sdr.read_samples(READ_SIZE)
            except Exception as e:
                print(f"\nSDR read error: {e}")
                break

            # Feed samples to audio callback
            audio_state["cosmic_samples"] = samples

            # Status line
            elapsed = time.time() - audio_start_time
            journey_min = elapsed / 60.0
            loop_min = args.loop_duration / 60.0
            beat = audio_state["beat_freq"]
            sys.stdout.write(
                f"\rFreq: {current_freq / 1e6:.2f} MHz | "
                f"Gain: {sdr.gain:.1f} dB | "
                f"Beat: {beat:.1f} Hz | "
                f"Journey: {journey_min % loop_min:.1f}/{loop_min:.0f} min  "
            )
            sys.stdout.flush()

            # Handle keyboard input
            key = get_key_nonblocking()
            if key is None:
                continue

            if key in ("q", "Q"):
                print("\n")
                break

            elif key in ("+", "="):
                if current_gain_index < len(available_gains) - 1:
                    current_gain_index += 1
                    sdr.gain = available_gains[current_gain_index]
                    print(f"\nGain: {sdr.gain:.1f} dB "
                          f"(step {current_gain_index + 1}/{len(available_gains)})")

            elif key in ("-", "_"):
                if current_gain_index > 0:
                    current_gain_index -= 1
                    sdr.gain = available_gains[current_gain_index]
                    print(f"\nGain: {sdr.gain:.1f} dB "
                          f"(step {current_gain_index + 1}/{len(available_gains)})")

            elif key in ("w", "W"):
                current_freq = min(current_freq + 100e6, FREQ_MAX_SDR)
                sdr.center_freq = current_freq
                print(f"\nFrequency: {current_freq / 1e6:.2f} MHz (+100 MHz)")

            elif key in ("s", "S"):
                current_freq = max(current_freq - 100e6, FREQ_MIN_SDR)
                sdr.center_freq = current_freq
                print(f"\nFrequency: {current_freq / 1e6:.2f} MHz (-100 MHz)")

            elif key in ("d", "D"):
                current_freq = min(current_freq + 10e6, FREQ_MAX_SDR)
                sdr.center_freq = current_freq
                print(f"\nFrequency: {current_freq / 1e6:.2f} MHz (+10 MHz)")

            elif key in ("a", "A"):
                current_freq = max(current_freq - 10e6, FREQ_MIN_SDR)
                sdr.center_freq = current_freq
                print(f"\nFrequency: {current_freq / 1e6:.2f} MHz (-10 MHz)")

            elif key == KEY_UP:
                current_freq = min(current_freq + 1e6, FREQ_MAX_SDR)
                sdr.center_freq = current_freq
                print(f"\nFrequency: {current_freq / 1e6:.2f} MHz (+1 MHz)")

            elif key == KEY_DOWN:
                current_freq = max(current_freq - 1e6, FREQ_MIN_SDR)
                sdr.center_freq = current_freq
                print(f"\nFrequency: {current_freq / 1e6:.2f} MHz (-1 MHz)")

            elif key == KEY_RIGHT:
                current_freq = min(current_freq + 0.1e6, FREQ_MAX_SDR)
                sdr.center_freq = current_freq
                print(f"\nFrequency: {current_freq / 1e6:.2f} MHz (+100 kHz)")

            elif key == KEY_LEFT:
                current_freq = max(current_freq - 0.1e6, FREQ_MIN_SDR)
                sdr.center_freq = current_freq
                print(f"\nFrequency: {current_freq / 1e6:.2f} MHz (-100 kHz)")

    except KeyboardInterrupt:
        print("\n\nInterrupted by user")

    finally:
        # ── Cleanup ─────────────────────────────────────────────
        print("Shutting down...")
        restore_terminal()

        try:
            audio_stream.stop()
            audio_stream.close()
            print("  Audio stream stopped")
        except Exception:
            pass

        try:
            sdr.close()
            print("  RTL-SDR closed")
        except Exception:
            pass

        print("Done.")


if __name__ == "__main__":
    main()
