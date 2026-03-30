# Binaural Static — RTL-SDR Audio Demo

Audio-only extraction from the **"Is Anyone Home"** media art installation by Todd Holoubek. Captures RF static from a cheap RTL-SDR dongle and outputs binaural audio through headphones — no video, no TouchDesigner, no GPU required.

## What It Does

- Captures raw electromagnetic noise from an RTL-SDR receiver
- Blends that RF static with phase-continuous binaural carrier tones
- Runs a brainwave entrainment journey (Alpha → Theta → Alpha) over a configurable loop
- RF signal variance subtly modulates the beat frequency for an organic feel

## Prerequisites

### Hardware
- **RTL-SDR dongle** (RTL-SDR Blog V3/V4, NooElec, or any RTL2832U-based device)
- Headphones (required for binaural effect)

### Software
- Python 3.8+
- **Windows:** Install WinUSB driver via [Zadig](https://zadig.akeo.ie/)
  1. Plug in the RTL-SDR
  2. Run Zadig → Options → List All Devices
  3. Select "Bulk-In, Interface (Interface 0)"
  4. Install **WinUSB** driver
- **Linux:** `sudo apt install librtlsdr-dev` (or equivalent for your distro)
- **macOS:** `brew install librtlsdr`

## Install

```bash
cd binaural-static
pip install -r requirements.txt
```

## Usage

```bash
# Default settings (300 MHz, 432 Hz carrier, 20-minute journey)
python binaural_static.py

# Custom frequency and carrier
python binaural_static.py --freq 489e6 --carrier 200 --mix 0.3

# Shorter journey cycle, Schumann resonance range
python binaural_static.py --loop-duration 600 --freq-min 7.83 --freq-max 7.83

# Higher noise blend (more static, less tone)
python binaural_static.py --mix 0.02
```

## Options

| Flag | Default | Description |
|------|---------|-------------|
| `--freq` | `300e6` | SDR center frequency (Hz) |
| `--gain` | `49.6` | SDR gain (dB) — snaps to nearest hardware step |
| `--carrier` | `432.0` | Binaural carrier frequency (Hz) |
| `--mix` | `0.05` | Tone/noise blend (0 = pure static, 1 = pure tone) |
| `--loop-duration` | `1200` | Journey cycle length (seconds) |
| `--freq-min` | `5.0` | Lowest beat frequency — Theta (Hz) |
| `--freq-max` | `9.0` | Highest beat frequency — Alpha (Hz) |
| `--buffer` | `2048` | Audio buffer size (samples) |

## Keyboard Controls

| Key | Action |
|-----|--------|
| `q` | Quit |
| `+` / `-` | Gain up / down (hardware steps) |
| `w` / `s` | Frequency ± 100 MHz |
| `a` / `d` | Frequency ± 10 MHz |
| `↑` / `↓` | Frequency ± 1 MHz |
| `←` / `→` | Frequency ± 100 kHz |

## Audio Parameter Guide

See [AUDIO_PARAMETERS_GUIDE.md](AUDIO_PARAMETERS_GUIDE.md) for detailed tuning reference including the brainwave journey map.

## Architecture

Single script, three threads:
1. **Main thread** — RTL-SDR capture loop + keyboard input + status display
2. **Audio thread** — `sounddevice` callback generates phase-continuous binaural stereo at 44.1 kHz
3. Communication via shared `audio_state` dict

Dependencies: `pyrtlsdr`, `sounddevice`, `numpy` (no scipy needed).
