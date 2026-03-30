"""
RTL-SDR Cosmic Static Capture with Spout Output
"Is Anyone Home" - Technomantic Séance Installation
Artist: Todd Holoubek
Version: 2.2
Date: December 2025

Captures electromagnetic static from RTL-SDR and outputs to TouchDesigner via Spout.
Clean feed sent to Spout (no overlay), monitoring overlay shown in OpenCV window.
Compatible with RTL-SDR Blog V4 and SpoutGL 0.1.1
"""

import sys
import os
import time

# CRITICAL: Set DLL path BEFORE importing rtlsdr
# Automatically detects user directory - works on any Windows machine
dll_dir = os.path.dirname(os.path.abspath(__file__))
os.environ['PATH'] = dll_dir + os.pathsep + os.environ['PATH']
if hasattr(os, 'add_dll_directory'):
    os.add_dll_directory(dll_dir)

# Now safe to import
from rtlsdr import RtlSdr
import numpy as np
import cv2
from SpoutGL import SpoutSender
import pygame
from pygame.locals import DOUBLEBUF, OPENGL
from OpenGL.GL import *

# Configuration
SAMPLE_RATE = 2.4e6  # 2.4 MHz
#INITIAL_FREQ = 300e6  # 300 MHz (good starting point for Korea)
INITIAL_FREQ = 489e6  # 300 MHz
#INITIAL_GAIN = 20.0   # 20 dB
INITIAL_GAIN = 49.6   # highest dB
#WIDTH = 512
#HEIGHT = 384
WIDTH = 480
HEIGHT = 320
FPS_TARGET = 12

def main():
    """Main capture loop"""
    
    # Initialize RTL-SDR
    print("Initializing RTL-SDR...")
    try:
        sdr = RtlSdr()
        sdr.sample_rate = SAMPLE_RATE
        sdr.center_freq = INITIAL_FREQ
        sdr.gain = INITIAL_GAIN
        
        # Get available gain values (returns tenths of dB)
        available_gains_tenths = sdr.get_gains()
        # Convert to actual dB
        available_gains = [g / 10.0 for g in available_gains_tenths]
        
        print(f"Available hardware gains: {len(available_gains)} steps")
        print(f"Range: {available_gains[0]:.1f} dB to {available_gains[-1]:.1f} dB")
        
        # Find closest hardware gain to initial setting
        current_gain_index = min(range(len(available_gains)), 
                                 key=lambda i: abs(available_gains[i] - INITIAL_GAIN))
        sdr.gain = available_gains[current_gain_index]
        
        # Try to get device name, but don't fail if not available (RtlSdrAio doesn't have this)
        try:
            device_name = sdr.get_device_name()
            print(f"RTL-SDR initialized: {device_name}")
        except AttributeError:
            print("RTL-SDR initialized (Blog V4 detected)")
        
        print(f"Sample rate: {sdr.sample_rate / 1e6} MHz")
        print(f"Center frequency: {sdr.center_freq / 1e6} MHz")
        print(f"Gain: {sdr.gain:.1f} dB (step {current_gain_index + 1}/{len(available_gains)})")
    except Exception as e:
        print(f"ERROR: Could not initialize RTL-SDR: {e}")
        print("\nTroubleshooting:")
        print("1. Check USB connection")
        print("2. Verify Zadig installed WinUSB driver")
        print("3. Try unplugging and replugging dongle")
        print("4. Check Device Manager for RTL-SDR device")
        sys.exit(1)
    
    # Initialize Pygame and OpenGL for Spout
    print("\nInitializing Spout sender...")
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT), DOUBLEBUF | OPENGL)
    pygame.display.set_caption("Cosmic Static - Spout Sender")
    
    # Create OpenGL texture
    texture_id = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, texture_id)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    
    # Initialize Spout sender
    try:
        spout = SpoutSender()
        spout.setSenderName("CosmicStatic")
        print("Spout sender initialized: CosmicStatic")
    except Exception as e:
        print(f"ERROR: Could not initialize Spout: {e}")
        print("\nTroubleshooting:")
        print("1. Verify SpoutInstaller ran successfully")
        print("2. Install vc_redist.x64.exe if not already installed")
        print("3. Restart TouchDesigner")
        print("4. Try Screen Grab TOP as fallback")
        sdr.close()
        sys.exit(1)
    
    # Create OpenCV window for monitoring
    cv2.namedWindow("Cosmic Static - Monitor", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Cosmic Static - Monitor", WIDTH, HEIGHT)
    
    print("\n" + "="*70)
    print("KEYBOARD CONTROLS (focus OpenCV window, not pygame)")
    print("="*70)
    print("Q ................ Quit")
    print("+/- .............. Next/Previous hardware gain step (29 steps total)")
    print("W/S .............. Frequency ±100 MHz")
    print("A/D .............. Frequency ±10 MHz")
    print("Arrow Up/Down .... Frequency ±1 MHz")
    print("Arrow Left/Right . Frequency ±100 kHz")
    print("="*70)
    print("\nStarting capture loop...")
    print("Configure TouchDesigner:")
    print("  1. Add 'Syphon Spout In TOP'")
    print("  2. Server Name: 'CosmicStatic'")
    print("  3. Resolution: 512x384 @ ~12 FPS")
    print("="*70 + "\n")
    
    # FPS tracking
    frame_count = 0
    start_time = time.time()
    fps = 0.0
    
    # Main loop
    running = True
    while running:
        
        # Capture samples from RTL-SDR
        samples = sdr.read_samples(WIDTH * HEIGHT)
        
        # Convert to amplitude (envelope detection)
        envelope = np.abs(samples)
        
        # Normalize to 0-255
        frame = ((envelope - envelope.min()) / (envelope.max() - envelope.min()) * 255).astype(np.uint8)
        
        # Reshape to image
        frame = frame.reshape((HEIGHT, WIDTH))
        
        # Convert to RGB for Spout (CLEAN - no overlay)
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_GRAY2RGB)
        
        # Send CLEAN frame to Spout
        glBindTexture(GL_TEXTURE_2D, texture_id)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, WIDTH, HEIGHT, 0, 
                     GL_BGR, GL_UNSIGNED_BYTE, frame_rgb)
        
        spout.sendTexture(texture_id, GL_TEXTURE_2D, WIDTH, HEIGHT, False, 0)
        
        # Add overlay AFTER Spout (for monitoring only)
        frame_rgb_monitor = frame_rgb.copy()
        
        # Calculate FPS
        frame_count += 1
        if frame_count % 10 == 0:
            elapsed = time.time() - start_time
            fps = frame_count / elapsed if elapsed > 0 else 0
        
        # Overlay info on monitor window
        cv2.putText(frame_rgb_monitor, f"FPS: {fps:.1f}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.putText(frame_rgb_monitor, f"Freq: {sdr.center_freq/1e6:.2f} MHz", (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.putText(frame_rgb_monitor, f"Gain: {sdr.gain:.1f} dB", (10, 90),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        
        # Show monitoring window
        cv2.imshow("Cosmic Static - Monitor", frame_rgb_monitor)
        
        # Handle keyboard input
        # CRITICAL: cv2.waitKeyEx BEFORE pygame.event.pump()
        key = cv2.waitKeyEx(1)
        
        if key == ord('q') or key == ord('Q'):
            running = False
        
        elif key == ord('+') or key == ord('='):
            # Cycle to next higher hardware gain
            if current_gain_index < len(available_gains) - 1:
                current_gain_index += 1
                sdr.gain = available_gains[current_gain_index]
                print(f"Gain: {sdr.gain:.1f} dB (step {current_gain_index + 1}/{len(available_gains)})")
        
        elif key == ord('-') or key == ord('_'):
            # Cycle to next lower hardware gain
            if current_gain_index > 0:
                current_gain_index -= 1
                sdr.gain = available_gains[current_gain_index]
                print(f"Gain: {sdr.gain:.1f} dB (step {current_gain_index + 1}/{len(available_gains)})")
        
        # WASD for large frequency jumps
        elif key == ord('w') or key == ord('W'):
            sdr.center_freq = min(sdr.center_freq + 100e6, 1766e6)
            print(f"Frequency: {sdr.center_freq/1e6:.2f} MHz (+100 MHz)")
        
        elif key == ord('s') or key == ord('S'):
            sdr.center_freq = max(sdr.center_freq - 100e6, 24e6)
            print(f"Frequency: {sdr.center_freq/1e6:.2f} MHz (-100 MHz)")
        
        elif key == ord('d') or key == ord('D'):
            sdr.center_freq = min(sdr.center_freq + 10e6, 1766e6)
            print(f"Frequency: {sdr.center_freq/1e6:.2f} MHz (+10 MHz)")
        
        elif key == ord('a') or key == ord('A'):
            sdr.center_freq = max(sdr.center_freq - 10e6, 24e6)
            print(f"Frequency: {sdr.center_freq/1e6:.2f} MHz (-10 MHz)")
        
        # Arrow keys for fine tuning
        elif key == 2490368:  # Up arrow
            sdr.center_freq = min(sdr.center_freq + 1e6, 1766e6)
            print(f"Frequency: {sdr.center_freq/1e6:.2f} MHz (+1 MHz)")
        
        elif key == 2621440:  # Down arrow
            sdr.center_freq = max(sdr.center_freq - 1e6, 24e6)
            print(f"Frequency: {sdr.center_freq/1e6:.2f} MHz (-1 MHz)")
        
        elif key == 2555904:  # Right arrow
            sdr.center_freq = min(sdr.center_freq + 0.1e6, 1766e6)
            print(f"Frequency: {sdr.center_freq/1e6:.2f} MHz (+100 kHz)")
        
        elif key == 2424832:  # Left arrow
            sdr.center_freq = max(sdr.center_freq - 0.1e6, 24e6)
            print(f"Frequency: {sdr.center_freq/1e6:.2f} MHz (-100 kHz)")
        
        # CRITICAL: pygame.event.pump() AFTER cv2.waitKeyEx()
        pygame.event.pump()
    
    # Cleanup
    print("\nShutting down...")
    sdr.close()
    spout.releaseSender()
    cv2.destroyAllWindows()
    pygame.quit()
    print("Cleanup complete")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
    except Exception as e:
        print(f"\n\nERROR: {e}")
        import traceback
        traceback.print_exc()
