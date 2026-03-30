# BINAURAL AUDIO PARAMETERS GUIDE
## "Is Anyone Home" - Technomantic Séance Installation

**File:** `airspy_static_gen.py`  
**Version:** 2.5.0  
**Date:** 2026-01-09

---

## Quick Adjustment Reference

All parameters are at the top of `airspy_static_gen.py` in the configuration section (around line 93).

### Primary Parameters

| Parameter | Current | Range | Effect |
|-----------|---------|-------|--------|
| **TONE_MIX** | 0.05 | 0.0-1.0 | Balance between cosmic static and binaural tone |
| **CARRIER_FREQUENCY** | 432.0 | 100-1000 Hz | Base frequency of binaural carrier |
| **LOOP_DURATION** | 1200 | 300-3600 sec | Length of brainwave journey cycle |
| **FREQ_MIN** | 5.0 | 1-10 Hz | Deepest brainwave state (Theta) |
| **FREQ_MAX** | 9.0 | 5-15 Hz | Highest brainwave state (Alpha/Beta) |

---

## Parameter Details

### TONE_MIX (Cosmic Static vs Binaural Tone Balance)

**What it controls:** How much pure binaural carrier tone vs cosmic RF noise

| Value | Character | When to Use |
|-------|-----------|-------------|
| **0.0** | Pure cosmic static, no tone | Maximum "radio static" aesthetic |
| **0.05** | Subtle undertone (CURRENT) | Balanced - static with gentle influence |
| **0.1** | Noticeable tone | More obvious binaural effect |
| **0.3** | Obvious tone | Strong binaural beats, less static |
| **0.5** | Half/half | Equal mix |
| **1.0** | Pure tone | Clean binaural beats, no static |

**Current Setting:** 0.05 - chosen for subtle, non-obvious binaural influence in cosmic texture

---

### CARRIER_FREQUENCY (Base Tone Frequency)

**What it controls:** The pitch of the binaural carrier tone

| Frequency | Note | Character | When to Use |
|-----------|------|-----------|-------------|
| **100-150 Hz** | - | Deep rumble, "train" sound | Very grounding, almost subsonic |
| **200 Hz** | G3 | Low hum | Warm, bass-heavy |
| **256 Hz** | C4 | Scientific C | Neutral, less rumbly |
| **432 Hz** | A4 | Natural A (CURRENT) | Calming, "healing frequency" |
| **440 Hz** | A4 | Concert A | Standard tuning |
| **528 Hz** | C5 | "Miracle frequency" | Bright, clear |
| **639 Hz** | D#5 | Higher | Obvious tone, less ambient |

**Current Setting:** 432 Hz - chosen for calming properties and less obvious presence

**Note:** Lower frequencies (100-200 Hz) sound more like rumbling/train. Higher frequencies (500+ Hz) sound more like tones/beeps.

---

### LOOP_DURATION (Journey Cycle Length)

**What it controls:** How long the complete brainwave journey takes

| Duration | Minutes | When to Use |
|----------|---------|-------------|
| **300 sec** | 5 min | Quick cycles, shorter viewing times |
| **600 sec** | 10 min | Moderate engagement |
| **1200 sec** | 20 min (CURRENT) | Long engagement, discourage quick exits |
| **1800 sec** | 30 min | Very long, meditative |
| **3600 sec** | 60 min | Full hour cycle |

**Current Setting:** 1200 sec (20 minutes) - designed to encourage extended viewing without being so long viewers can't complete a cycle

---

### FREQ_MIN / FREQ_MAX (Brainwave State Range)

**What it controls:** The range of binaural beat frequencies (brainwave entrainment)

#### Brainwave States Reference

| State | Hz Range | Mental State | Exhibition Use |
|-------|----------|--------------|----------------|
| **Delta** | 0.5-4 Hz | Deep sleep | Too sleepy - not recommended |
| **Theta** | 4-7 Hz | Deep meditation, dreams | Deep receptivity, liminal |
| **Alpha** | 7-13 Hz | Relaxed awareness, calm | Meditative, curious |
| **Beta** | 13-30 Hz | Alert, active thinking | Too alert - breaks trance |
| **Gamma** | 30+ Hz | Peak focus | Too intense |

#### Recommended Ranges

| Target State | FREQ_MIN | FREQ_MAX | Effect |
|--------------|----------|----------|--------|
| **Deep Meditation** | 4.0 | 7.0 | Very deep, potentially sleepy |
| **Relaxed Awareness (CURRENT)** | 5.0 | 9.0 | Calm + joy, meditative but alert |
| **Active Meditation** | 7.0 | 12.0 | More alert, less trance-like |
| **Wide Range** | 4.0 | 13.0 | Journey through multiple states |

**Current Setting:** 5.0-9.0 Hz (Theta→Alpha border) - chosen for "relaxation + joy" without inducing sleep

---

## Journey Structure

The 20-minute journey is programmed in the `calculate_journey_frequency()` function.

### Current Journey Map

```
Time        State       Hz      Mental State
────────────────────────────────────────────────
0-5 min     Alpha       9       Curious, alert, orienting
5-10 min    Alpha→Theta 9→7     Deepening, settling in
10-15 min   Theta       7→5     Deep receptivity, liminal
15-18 min   Theta→Alpha 5→9     Gentle return, integration
18-20 min   Alpha       9       Completion, loop restart
```

### Modifying the Journey

To change the journey structure, edit the `calculate_journey_frequency()` function (around line 400).

**Example:** Make it start deeper and stay in Theta longer:

```python
def calculate_journey_frequency(time_elapsed):
    t = time_elapsed % LOOP_DURATION
    
    if t < 180:  # 0-3 min
        return 7.0  # Start in mid-Theta
    elif t < 600:  # 3-10 min
        progress = (t - 180) / 420
        return 7.0 - progress * 2.0  # 7→5 Hz
    elif t < 1020:  # 10-17 min
        return 5.0  # Stay in deep Theta
    else:  # 17-20 min
        progress = (t - 1020) / 180
        return 5.0 + progress * 2.0  # 5→7 Hz return
```

---

## Other Adjustable Parameters

### COSMIC_VARIANCE
**Current:** 0.5 Hz  
**Range:** 0.0-2.0 Hz  
**Effect:** How much the RF signal variance influences the beat frequency  
- 0.0 = No cosmic influence, pure programmed journey
- 0.5 = Subtle cosmic modulation (current)
- 1.0+ = Strong cosmic influence, more unpredictable

### TRANSITION_SMOOTHING
**Current:** 0.02  
**Range:** 0.001-0.1  
**Effect:** How quickly beat frequency changes  
- 0.001 = Very slow (10+ seconds per Hz)
- 0.02 = Moderate (~3 seconds per Hz) - imperceptible (current)
- 0.1 = Fast (~1 second per Hz) - noticeable steps

### MICRO_FLUTTER
**Current:** 0.05 Hz  
**Range:** 0.0-0.2 Hz  
**Effect:** Tiny random variations for organic feel  
- 0.0 = No flutter, perfectly smooth
- 0.05 = Subtle organic variation (current)
- 0.1+ = More obvious randomness

---

## Common Adjustments

### "The tone is too obvious"
→ Lower `TONE_MIX` (try 0.02 or 0.01)

### "I don't hear any binaural effect"
→ Raise `TONE_MIX` (try 0.1 or 0.2)  
→ Or increase `CARRIER_FREQUENCY` (try 528 Hz)

### "It sounds like a train"
→ Raise `CARRIER_FREQUENCY` (432 Hz → 528 Hz or higher)  
→ Lower `TONE_MIX` (0.05 → 0.02)

### "The journey feels too fast"
→ Increase `LOOP_DURATION` (1200 → 1800 or 2400 seconds)

### "Not meditative enough"
→ Lower `FREQ_MIN` and `FREQ_MAX` (5-9 Hz → 4-7 Hz for deeper Theta)

### "Too sleepy/trance-like"
→ Raise `FREQ_MIN` and `FREQ_MAX` (5-9 Hz → 7-11 Hz for more Alpha/Beta)

### "Feels too mechanical/predictable"
→ Increase `COSMIC_VARIANCE` (0.5 → 1.0 Hz)  
→ Increase `MICRO_FLUTTER` (0.05 → 0.1 Hz)

---

## Testing Changes

1. **Edit the configuration section** at the top of `airspy_static_gen.py`
2. **Save the file**
3. **Stop the running script** (Q key or TD button)
4. **Restart** from CMD or TD button
5. **Listen for 5-10 minutes** to evaluate the change
6. **Adjust and repeat** until satisfied

**Tip:** Make one change at a time to understand each parameter's effect.

---

## Backup Original Settings

**Original v2.5.0 Configuration:**
```python
CARRIER_FREQUENCY = 432.0
TONE_MIX = 0.05
LOOP_DURATION = 1200
FREQ_MIN = 5.0
FREQ_MAX = 9.0
COSMIC_VARIANCE = 0.5
TRANSITION_SMOOTHING = 0.02
MICRO_FLUTTER = 0.05
```

These settings were chosen for:
- Subtle, non-obvious binaural influence
- Maximum viewer engagement duration
- Relaxed + joyful state (Alpha-Theta border)
- Natural, organic feel from cosmic variance
