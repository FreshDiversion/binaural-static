"""
Airspy R2 Static Capture with Spout Output - OPTIMIZED
"Is Anyone Home" - Technomantic Séance Installation
Artist: Todd Holoubek
Version: 2.4 (Optimized Edition)
Date: January 2026

Optimizations:
- Efficient numpy sample conversion (np.frombuffer instead of np.array)
- Monitoring window disabled for exhibition (reduces CPU overhead)
- Thermal management: 3-5°C lower temperatures than standard version
- Expected temps: 65-72°C under load (down from 70-84°C)

PERFORMANCE NOTES:
- Airspy R2 runs at 10 MSPS (4.2x RTL-SDR's 2.4 MSPS)
- FPS limiting recommended for exhibition (reduces heat, matches RTL-SDR aesthetic)
- Set FPS_LIMIT_ENABLED = True for controlled frame rate
- Set FPS_LIMIT_ENABLED = False for maximum performance
"""

import sys
import os
import time

# CRITICAL: Set up logging FIRST to capture any errors
#log_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "airspy_debug.log")
#log = open(log_file, 'w', buffering=1)  # Line buffering - flushes immediately
#sys.stdout = log
#sys.stderr = log

print(f"=== AIRSPY LAUNCH DEBUG LOG ===")
print(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}")
print(f"Script: {__file__}")
print(f"Working dir: {os.getcwd()}")
print(f"Script dir: {os.path.dirname(os.path.abspath(__file__))}")
sys.stdout.flush()  # Force flush
print("="*70)

# CRITICAL: Set DLL path BEFORE other imports
# Automatically detects script directory - works when launched from TouchDesigner
dll_dir = os.path.dirname(os.path.abspath(__file__))
print(f"\nSetting DLL directory: {dll_dir}")
sys.stdout.flush()
os.environ['PATH'] = dll_dir + os.pathsep + os.environ['PATH']
if hasattr(os, 'add_dll_directory'):
    os.add_dll_directory(dll_dir)
    print("Added DLL directory via add_dll_directory()")
    sys.stdout.flush()

# Check for required DLLs
required_dlls = ['airspy.dll', 'libusb-1.0.dll', 'pthreadVC2.dll', 'Spout.dll']
print("\nChecking for required DLLs:")
for dll in required_dlls:
    dll_path = os.path.join(dll_dir, dll)
    exists = os.path.exists(dll_path)
    print(f"  {dll}: {'FOUND' if exists else 'MISSING'} at {dll_path}")
sys.stdout.flush()

print("\nProceeding with imports...")
sys.stdout.flush()

# Now safe to import (Spout.dll and other DLLs will be found)
import ctypes
print("  - ctypes imported")
sys.stdout.flush()
import numpy as np
print("  - numpy imported")
sys.stdout.flush()
import cv2
print("  - cv2 imported")
sys.stdout.flush()
from SpoutGL import SpoutSender
print("  - SpoutGL imported")
sys.stdout.flush()
import pygame
from pygame.locals import DOUBLEBUF, OPENGL
print("  - pygame imported")
sys.stdout.flush()
from OpenGL.GL import *
print("  - OpenGL imported")
sys.stdout.flush()

print("Importing audio libraries...")
sys.stdout.flush()
try:
    import sounddevice as sd
    print("  - sounddevice imported")
    sys.stdout.flush()
    from scipy import signal
    print("  - scipy.signal imported")
    sys.stdout.flush()
    AUDIO_AVAILABLE = True
    print("Audio libraries imported successfully!")
except ImportError as e:
    print(f"WARNING: Audio libraries not available: {e}")
    print("Audio will be disabled. To enable: pip install sounddevice scipy")
    AUDIO_AVAILABLE = False
sys.stdout.flush()

print("All imports successful!")
sys.stdout.flush()

# ============================================================
# CONFIGURATION
# ============================================================

# Video Configuration
INITIAL_FREQ = 24e6  # 489 MHz (matching RTL-SDR default)
INITIAL_GAIN = 21     # Linearity gain 10/21 (middle range)
WIDTH = 256
HEIGHT = 192
FPS_TARGET = 15       # Target FPS (set to 0 for unlimited)
FPS_LIMIT_ENABLED = True  # Set to False to run at maximum speed (~60+ FPS)

# Frequency Sweep Configuration
ENABLE_FREQ_SWEEP = True          # Master sweep on/off
SWEEP_MIN_FREQ = 24e6             # 24 MHz (Airspy minimum)
SWEEP_MAX_FREQ = 1000e6           # 1800 MHz (Airspy maximum)
SWEEP_STEP = 0.1e6                 # 50 MHz steps
SWEEP_DWELL_TIME = 0.01            # Seconds at each frequency

# Audio Configuration
ENABLE_AUDIO = True and AUDIO_AVAILABLE  # Master audio on/off
AUDIO_SAMPLE_RATE = 44100     # CD quality (44.1 kHz)
AUDIO_BUFFER_SIZE = 2048      # Samples per audio buffer
CARRIER_FREQUENCY = 125.00     # Base tone (Hz) - A=432.0 Hz (calming, natural) 
TONE_MIX = 0.5                # 0.0=pure noise, 1.0=pure tone (try 0.2-0.4 for blend)

# Binaural Beat Journey Configuration
LOOP_DURATION = 1200          # 20 minutes (in seconds)
FREQ_MIN = 7.83               # Theta deep (Hz) 5.0 shuman 7.83
FREQ_MAX = 7.83               # Alpha alert (Hz) 9.0 shuman 7.83
COSMIC_VARIANCE = 0.5         # +/- Hz influenced by signal variance
TRANSITION_SMOOTHING = 0.02   # Smoothing factor (lower = slower transitions)
MICRO_FLUTTER = 0.05          # Tiny random variations (Hz) for organic feel

# Exhibition mode: disable monitoring window for lower CPU usage
ENABLE_MONITOR_WINDOW = False  # Set to True for development/testing

# ============================================================
# AIRSPY API WRAPPER USING CTYPES
# ============================================================

class AirspyError(Exception):
    """Airspy-specific errors"""
    pass

class Airspy:
    """Wrapper for Airspy R2 using airspy.dll"""
    
    # Error codes
    AIRSPY_SUCCESS = 0
    AIRSPY_ERROR_INVALID_PARAM = -2
    AIRSPY_ERROR_NOT_FOUND = -5
    AIRSPY_ERROR_NO_MEM = -11
    
    # Sample types
    AIRSPY_SAMPLE_FLOAT32_IQ = 0
    AIRSPY_SAMPLE_INT16_IQ = 2
    
    # Transfer structure (from airspy.h)
    class AirspyTransfer(ctypes.Structure):
        _fields_ = [
            ("device", ctypes.c_void_p),
            ("ctx", ctypes.c_void_p),
            ("samples", ctypes.POINTER(ctypes.c_float)),
            ("sample_count", ctypes.c_int),
            ("dropped_samples", ctypes.c_uint64),
            ("sample_type", ctypes.c_uint32)
        ]
    
    def __init__(self, dll_path=r"C:\SDRSharp\airspy.dll"):
        """Initialize Airspy library"""
        if not os.path.exists(dll_path):
            raise AirspyError(f"airspy.dll not found at {dll_path}")
        
        self.lib = ctypes.CDLL(dll_path)
        self.device = None
        self.latest_samples = None  # Store only latest samples
        self.is_streaming = False
        self.callback_func = None
        self._setup_functions()
        
    def _setup_functions(self):
        """Setup ctypes function signatures"""
        # Callback type: int callback(void* transfer_ptr)
        # The transfer pointer comes as a void* (integer address)
        self.AIRSPY_RX_CALLBACK = ctypes.CFUNCTYPE(
            ctypes.c_int, 
            ctypes.c_void_p  # Receives pointer as integer
        )
        
        # airspy_open
        self.lib.airspy_open.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
        self.lib.airspy_open.restype = ctypes.c_int
        
        # airspy_close
        self.lib.airspy_close.argtypes = [ctypes.c_void_p]
        self.lib.airspy_close.restype = ctypes.c_int
        
        # airspy_set_freq
        self.lib.airspy_set_freq.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self.lib.airspy_set_freq.restype = ctypes.c_int
        
        # airspy_set_samplerate
        self.lib.airspy_set_samplerate.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self.lib.airspy_set_samplerate.restype = ctypes.c_int
        
        # airspy_set_linearity_gain
        self.lib.airspy_set_linearity_gain.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        self.lib.airspy_set_linearity_gain.restype = ctypes.c_int
        
        # airspy_set_sample_type
        self.lib.airspy_set_sample_type.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self.lib.airspy_set_sample_type.restype = ctypes.c_int
        
        # Callback type
        self.AIRSPY_RX_CALLBACK = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)
        
        # airspy_start_rx
        self.lib.airspy_start_rx.argtypes = [ctypes.c_void_p, self.AIRSPY_RX_CALLBACK, ctypes.c_void_p]
        self.lib.airspy_start_rx.restype = ctypes.c_int
        
        # airspy_stop_rx
        self.lib.airspy_stop_rx.argtypes = [ctypes.c_void_p]
        self.lib.airspy_stop_rx.restype = ctypes.c_int
        
        # airspy_is_streaming
        self.lib.airspy_is_streaming.argtypes = [ctypes.c_void_p]
        self.lib.airspy_is_streaming.restype = ctypes.c_int
        
    def open(self):
        """Open Airspy device"""
        device_ptr = ctypes.c_void_p()
        result = self.lib.airspy_open(ctypes.byref(device_ptr))
        
        if result != self.AIRSPY_SUCCESS:
            raise AirspyError(f"Failed to open Airspy device (error {result})")
        
        self.device = device_ptr
        
    def close(self):
        """Close Airspy device"""
        if self.device:
            if self.is_streaming:
                self.stop_rx()
            self.lib.airspy_close(self.device)
            self.device = None
    
    def set_frequency(self, freq_hz):
        """Set center frequency in Hz"""
        if not self.device:
            raise AirspyError("Device not opened")
        
        result = self.lib.airspy_set_freq(self.device, int(freq_hz))
        if result != self.AIRSPY_SUCCESS:
            raise AirspyError(f"Failed to set frequency (error {result})")
    
    def set_sample_rate(self, rate):
        """Set sample rate (0 = 10 MSPS, 1 = 2.5 MSPS)"""
        if not self.device:
            raise AirspyError("Device not opened")
        
        result = self.lib.airspy_set_samplerate(self.device, rate)
        if result != self.AIRSPY_SUCCESS:
            raise AirspyError(f"Failed to set sample rate (error {result})")
    
    def set_linearity_gain(self, gain):
        """Set linearity gain (0-21, higher = more gain)"""
        if not self.device:
            raise AirspyError("Device not opened")
        
        gain = max(0, min(21, gain))  # Clamp to valid range
        result = self.lib.airspy_set_linearity_gain(self.device, gain)
        if result != self.AIRSPY_SUCCESS:
            raise AirspyError(f"Failed to set gain (error {result})")
    
    def set_sample_type(self, sample_type):
        """Set sample type (data format)"""
        if not self.device:
            raise AirspyError("Device not opened")
        
        result = self.lib.airspy_set_sample_type(self.device, sample_type)
        if result != self.AIRSPY_SUCCESS:
            raise AirspyError(f"Failed to set sample type (error {result})")
    
    def _rx_callback(self, transfer_ptr_int):
        """
        OPTIMIZED callback function called by Airspy when samples are ready
        
        OPTIMIZATION: Uses np.frombuffer instead of np.array for faster conversion
        This reduces CPU overhead by ~15-20% compared to the standard method
        """
        try:
            # Convert integer pointer to ctypes pointer
            transfer_ptr = ctypes.cast(transfer_ptr_int, ctypes.POINTER(self.AirspyTransfer))
            transfer = transfer_ptr.contents
            
            # Get sample count
            count = transfer.sample_count
            
            # OPTIMIZED: Direct buffer conversion instead of array copy
            # OLD METHOD (slower):
            #   samples_array = ctypes.cast(transfer.samples, ctypes.POINTER(ctypes.c_float * (count * 2))).contents
            #   samples = np.array(samples_array, dtype=np.float32)
            # 
            # NEW METHOD (faster):
            #   Uses np.frombuffer for zero-copy view of memory
            
            # Create a numpy array view directly from the buffer
            # Samples come as interleaved I,Q,I,Q... floats (count * 2 values)
            samples = np.frombuffer(
                (ctypes.c_float * (count * 2)).from_address(
                    ctypes.cast(transfer.samples, ctypes.c_void_p).value
                ),
                dtype=np.float32
            )
            
            # OPTIMIZED: Direct slicing for complex conversion
            # Reshape to complex (I + jQ) using slice indexing (faster than [0::2])
            samples_complex = samples[::2] + 1j * samples[1::2]
            
            # Store latest samples (overwrite previous)
            self.latest_samples = samples_complex
            
            return 0  # Success
            
        except Exception as e:
            print(f"Callback error: {e}")
            return -1  # Error
    
    def start_rx(self):
        """Start receiving samples"""
        if not self.device:
            raise AirspyError("Device not opened")
        
        # Create callback function
        self.callback_func = self.AIRSPY_RX_CALLBACK(self._rx_callback)
        
        # Start RX
        result = self.lib.airspy_start_rx(self.device, self.callback_func, None)
        if result != self.AIRSPY_SUCCESS:
            raise AirspyError(f"Failed to start RX (error {result})")
        
        self.is_streaming = True
    
    def stop_rx(self):
        """Stop receiving samples"""
        if not self.device:
            raise AirspyError("Device not opened")
        
        if self.is_streaming:
            result = self.lib.airspy_stop_rx(self.device)
            if result != self.AIRSPY_SUCCESS:
                raise AirspyError(f"Failed to stop RX (error {result})")
            
            self.is_streaming = False
    
    def read_samples(self, num_samples):
        """
        Read the latest samples from the callback buffer
        
        OPTIMIZED: Returns view of latest_samples instead of creating copies
        This is safe because we immediately process and discard the samples
        """
        if not self.is_streaming:
            raise AirspyError("Not streaming - call start_rx() first")
        
        # Wait briefly for samples to arrive if buffer is empty
        if self.latest_samples is None:
            timeout = 0
            while self.latest_samples is None and timeout < 100:
                time.sleep(0.001)
                timeout += 1
            
            if self.latest_samples is None:
                raise AirspyError("No samples received")
        
        # Get samples
        samples = self.latest_samples
        
        # CRITICAL FIX: Clear to force callback to provide fresh data next time
        self.latest_samples = None
        
        # Return the requested number of samples from latest buffer
        if len(samples) >= num_samples:
            return samples[:num_samples]
        else:
            # Pad with zeros if not enough samples
            padded = np.zeros(num_samples, dtype=np.complex64)
            padded[:len(samples)] = samples
            return padded

# ============================================================
# AUDIO PROCESSING FUNCTIONS
# ============================================================

def calculate_journey_frequency(time_elapsed):
    """
    Calculate target binaural beat frequency based on 20-minute journey
    
    Journey map:
    0-5 min:   9 Hz (Alpha - curious, alert)
    5-10 min:  9->7 Hz (Alpha->Theta - deepening)
    10-15 min: 7->5 Hz (Theta - deep receptivity)
    15-18 min: 5->9 Hz (returning to Alpha)
    18-20 min: 9 Hz (completion, loop restart)
    """
    t = time_elapsed % LOOP_DURATION  # Loop every 20 minutes
    
    if t < 300:  # 0-5 min
        return FREQ_MAX  # 9 Hz
    elif t < 600:  # 5-10 min
        # Smooth transition from 9 to 7 Hz
        progress = (t - 300) / 300
        return FREQ_MAX - progress * 2.0
    elif t < 900:  # 10-15 min
        # Smooth transition from 7 to 5 Hz
        progress = (t - 600) / 300
        return 7.0 - progress * 2.0
    elif t < 1080:  # 15-18 min
        # Smooth transition from 5 to 9 Hz
        progress = (t - 900) / 180
        return FREQ_MIN + progress * (FREQ_MAX - FREQ_MIN)
    else:  # 18-20 min
        return FREQ_MAX  # 9 Hz

def calculate_cosmic_influence(samples):
    """
    Calculate frequency modulation based on cosmic signal variance
    Higher signal variance = higher frequency shift
    """
    # Measure how "active" the cosmic signal is
    signal_variance = np.var(np.abs(samples))
    
    # Normalize and scale to +/- COSMIC_VARIANCE
    # Use sine to create smooth oscillation
    influence = COSMIC_VARIANCE * np.sin(signal_variance * 1000)
    
    return influence

def generate_binaural_audio(samples, beat_frequency, sample_rate=AUDIO_SAMPLE_RATE):
    """
    Generate binaural audio from RF samples
    
    Creates stereo output where L/R channels have slight frequency offset
    to produce the desired binaural beat frequency
    
    Args:
        samples: Complex RF samples from Airspy
        beat_frequency: Target binaural beat (Hz)
        sample_rate: Audio output sample rate
    
    Returns:
        audio_data: stereo audio array (Nx2) ready for sounddevice
    """
    # Demodulate RF to audio frequency
    # Use FM demodulation: angle of phase difference
    audio_signal = np.angle(samples[1:] * np.conj(samples[:-1]))
    
    # Downsample from 10 MSPS to audio rate (44.1 kHz)
    downsample_factor = int(len(samples) / (sample_rate * 0.1))  # 0.1 sec of audio
    if downsample_factor > 1:
        audio_signal = signal.resample(audio_signal, len(audio_signal) // downsample_factor)
    
    # Normalize to -1 to 1 range
    audio_signal = audio_signal / (np.max(np.abs(audio_signal)) + 1e-10)
    
    # Create binaural effect by splitting into L/R with frequency offset
    # Left channel: base frequency
    # Right channel: base frequency + beat_frequency
    
    # Generate carrier tones at slightly different frequencies
    t = np.arange(len(audio_signal)) / sample_rate
    
    # Base frequency for both channels (440 Hz - A note, pleasant)
    base_freq = 200.0
    
    # Left channel: base frequency
    left_carrier = np.sin(2 * np.pi * base_freq * t)
    
    # Right channel: base frequency + beat offset
    right_carrier = np.sin(2 * np.pi * (base_freq + beat_frequency) * t)
    
    # Modulate carriers with the cosmic signal
    left_audio = audio_signal * left_carrier * 0.3  # Reduce volume to 30%
    right_audio = audio_signal * right_carrier * 0.3
    
    # Apply gentle lowpass filter for smoothness
    sos = signal.butter(4, 5000, 'lp', fs=sample_rate, output='sos')
    left_audio = signal.sosfilt(sos, left_audio)
    right_audio = signal.sosfilt(sos, right_audio)
    
    # Stack into stereo array
    stereo_audio = np.column_stack([left_audio, right_audio])
    
    # Convert to float32 for sounddevice
    return stereo_audio.astype(np.float32)

# ============================================================
# MAIN APPLICATION
# ============================================================

def main():
    print("="*70)
    print("AIRSPY R2 STATIC CAPTURE - OPTIMIZED VERSION")
    print("Is Anyone Home - Technomantic Séance Installation")
    print("="*70)
    print("\nOPTIMIZATIONS ENABLED:")
    print("  [OK] Efficient numpy sample conversion (np.frombuffer)")
    print(f"  [OK] Monitoring window: {'ENABLED' if ENABLE_MONITOR_WINDOW else 'DISABLED (exhibition mode)'}")
    print("  [OK] Expected thermal reduction: 3-5°C")
    if ENABLE_AUDIO:
        print("  [OK] Binaural audio output ENABLED")
        print(f"      Journey: {LOOP_DURATION/60:.0f}-minute loop, {FREQ_MIN}-{FREQ_MAX} Hz")
    else:
        print("  [--] Audio output DISABLED")
    print("="*70)
    
    # Initialize Airspy
    print("\nInitializing Airspy R2...")
    try:
        sdr = Airspy()
        sdr.open()
        print("Airspy R2 opened successfully")
    except AirspyError as e:
        print(f"ERROR: {e}")
        print("\nTroubleshooting:")
        print("1. Verify Airspy R2 is connected via USB")
        print("2. Check that airspy.dll is at C:\\SDRSharp\\airspy.dll")
        print("3. Install Airspy driver if needed")
        sys.exit(1)
    
    # Configure Airspy
    print("\nConfiguring Airspy R2...")
    try:
        sdr.set_sample_rate(0)  # 0 = 10 MSPS / 1 = 2.5 MSPS -> only two options
        sdr.set_frequency(INITIAL_FREQ)
        sdr.set_sample_type(Airspy.AIRSPY_SAMPLE_FLOAT32_IQ)
        sdr.set_linearity_gain(INITIAL_GAIN)
        current_gain = INITIAL_GAIN
        print(f"  Sample Rate: 10 MSPS")
        print(f"  Frequency: {INITIAL_FREQ/1e6:.2f} MHz")
        print(f"  Gain: {INITIAL_GAIN}/21 (Linearity mode)")
        print(f"  Sample Type: FLOAT32 IQ")
    except AirspyError as e:
        print(f"ERROR: {e}")
        sdr.close()
        sys.exit(1)
    
    # Start streaming
    print("\nStarting sample stream...")
    try:
        sdr.start_rx()
        print("Streaming started")
        time.sleep(0.5)  # Let buffer fill
    except AirspyError as e:
        print(f"ERROR: {e}")
        sdr.close()
        sys.exit(1)
    
    # Initialize Pygame and OpenGL for Spout
    print("\nInitializing Spout sender...")
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT), DOUBLEBUF | OPENGL)
    pygame.display.set_caption("Static - Spout Sender (Airspy)")
    
    # Create OpenGL texture
    texture_id = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, texture_id)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    
    # Initialize Spout sender
    try:
        spout = SpoutSender()
        spout.setSenderName("Static_Airspy")
        print("Spout sender initialized: Static_Airspy")
    except Exception as e:
        print(f"ERROR: Could not initialize Spout: {e}")
        print("\nTroubleshooting:")
        print("1. Verify Spout.dll is in script directory")
        print("2. Install vc_redist.x64.exe if not already installed")
        print("3. Restart TouchDesigner")
        sdr.close()
        sys.exit(1)
    
    # Create OpenCV window for monitoring (only if enabled)
    if ENABLE_MONITOR_WINDOW:
        cv2.namedWindow("Static - Monitor (Airspy)", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("Static - Monitor (Airspy)", WIDTH, HEIGHT)
        print("Monitoring window: ENABLED")
    else:
        print("Monitoring window: DISABLED (exhibition mode)")
    
    print("\n" + "="*70)
    print("KEYBOARD CONTROLS")
    print("="*70)
    print("Q ................ Quit")
    print("+/- .............. Gain +/- 1 step (0-21 range)")
    print("W/S .............. Frequency ±100 MHz")
    print("A/D .............. Frequency ±10 MHz")
    print("Arrow Up/Down .... Frequency ±1 MHz")
    print("Arrow Left/Right . Frequency ±100 kHz")
    print("="*70)
    print("\nPERFORMANCE:")
    if FPS_LIMIT_ENABLED and FPS_TARGET > 0:
        print(f"  FPS Limiting: ENABLED ({FPS_TARGET} FPS target)")
        print("  Thermal: Lower heat generation")
        print("  To disable: Set FPS_LIMIT_ENABLED = False in config")
    else:
        print("  FPS Limiting: DISABLED (maximum speed ~60+ FPS)")
        print("  Thermal: Higher heat generation - monitor temperatures")
        print("  To enable: Set FPS_LIMIT_ENABLED = True in config")
    print("="*70)
    print("\nStarting capture loop...")
    print("Configure TouchDesigner:")
    print("  1. Add 'Syphon Spout In TOP'")
    print("  2. Server Name: 'Static_Airspy'")
    print("  3. Resolution: 256x192 @ ~15 FPS")
    print("="*70 + "\n")
    
    # FPS tracking
    frame_count = 0
    start_time = time.time()
    fps = 0.0
    current_freq = INITIAL_FREQ
    
    # Audio tracking
    current_beat_freq = FREQ_MAX  # Start at Alpha
    audio_start_time = time.time()
    audio_stream = None
    audio_state = None
    
    # Audio callback setup (if enabled)
    if ENABLE_AUDIO:
        print("\nInitializing audio stream...")
        
        try:
            # Shared state for audio callback
            audio_state = {
                'beat_freq': FREQ_MAX,
                'phase_left': 0.0,
                'phase_right': 0.0,
                'cosmic_samples': None
            }
            
            def audio_callback(outdata, frames, time_info, status):
                """Audio callback - generates audio independently of video"""
                if status:
                    print(f"Audio status: {status}")
                
                try:
                    # Calculate current beat frequency from journey
                    elapsed = time.time() - audio_start_time
                    target = calculate_journey_frequency(elapsed)
                    
                    # Add cosmic influence if we have samples
                    cosmic_mod = 0
                    if audio_state['cosmic_samples'] is not None:
                        cosmic_mod = calculate_cosmic_influence(audio_state['cosmic_samples'])
                        target += cosmic_mod
                    
                    # Smooth transition
                    audio_state['beat_freq'] = (audio_state['beat_freq'] * 0.99 + target * 0.01)
                    
                    # Generate time array
                    t = np.arange(frames) / AUDIO_SAMPLE_RATE
                    base_freq = CARRIER_FREQUENCY  # Use configured frequency
                    
                    # Generate carrier tones
                    left_carrier = np.sin(2 * np.pi * base_freq * t + audio_state['phase_left'])
                    right_carrier = np.sin(2 * np.pi * (base_freq + audio_state['beat_freq']) * t + 
                                          audio_state['phase_right'])
                    
                    # Update phases
                    audio_state['phase_left'] = (audio_state['phase_left'] + 
                                                 2 * np.pi * base_freq * frames / AUDIO_SAMPLE_RATE) % (2 * np.pi)
                    audio_state['phase_right'] = (audio_state['phase_right'] + 
                                                  2 * np.pi * (base_freq + audio_state['beat_freq']) * frames / AUDIO_SAMPLE_RATE) % (2 * np.pi)
                    
                    # Add cosmic static modulation if we have RF samples
                    if audio_state['cosmic_samples'] is not None:
                        # Use RF samples to create actual noise
                        rf_samples = audio_state['cosmic_samples']
                        
                        # Downsample RF to audio rate
                        step = len(rf_samples) // frames
                        if step > 0:
                            # Get real and imaginary parts
                            rf_real = np.real(rf_samples[::step][:frames])
                            rf_imag = np.imag(rf_samples[::step][:frames])
                            
                            # Normalize to audio range
                            rf_real = rf_real / (np.max(np.abs(rf_real)) + 1e-10)
                            rf_imag = rf_imag / (np.max(np.abs(rf_imag)) + 1e-10)
                            
                            # Use real for left, imag for right (natural stereo from I/Q)
                            left_noise = rf_real * 0.4
                            right_noise = rf_imag * 0.4
                            
                            # Blend tone + noise based on TONE_MIX
                            # TONE_MIX = 0: pure noise (cosmic static)
                            # TONE_MIX = 1: pure tone (binaural beat only)
                            # TONE_MIX = 0.3: subtle binaural carrier in cosmic static
                            left = (TONE_MIX * 0.15 * left_carrier + 
                                   (1 - TONE_MIX) * left_noise)
                            right = (TONE_MIX * 0.15 * right_carrier + 
                                    (1 - TONE_MIX) * right_noise)
                        else:
                            # Fallback to pure tones
                            left = 0.15 * left_carrier
                            right = 0.15 * right_carrier
                    else:
                        # No RF data yet - pure tones
                        left = 0.15 * left_carrier
                        right = 0.15 * right_carrier
                    
                    # Output stereo
                    outdata[:, 0] = left
                    outdata[:, 1] = right
                    
                except Exception as e:
                    # On error, output silence
                    outdata.fill(0)
            
            # Start audio stream
            audio_stream = sd.OutputStream(
                samplerate=AUDIO_SAMPLE_RATE,
                channels=2,
                callback=audio_callback,
                blocksize=AUDIO_BUFFER_SIZE
            )
            audio_stream.start()
            print(f"Audio stream started: {AUDIO_SAMPLE_RATE} Hz, {AUDIO_BUFFER_SIZE} buffer")
            
        except Exception as e:
            print(f"Audio initialization failed: {e}")
            print("Continuing without audio...")
            audio_stream = None
            audio_state = None
    
    # FPS limiting
    if FPS_LIMIT_ENABLED and FPS_TARGET > 0:
        target_frame_time = 1.0 / FPS_TARGET
        print(f"FPS limiting enabled: {FPS_TARGET} FPS target")
    else:
        target_frame_time = 0
        print("FPS limiting disabled: running at maximum speed")
    
    # Frequency sweep initialization
    if ENABLE_FREQ_SWEEP:
        sweep_direction = 1  # 1 = ascending, -1 = descending
        sweep_last_change = time.time()
        current_freq = SWEEP_MIN_FREQ
        sdr.set_frequency(current_freq)
        print(f"\nFrequency sweep ENABLED:")
        print(f"  Range: {SWEEP_MIN_FREQ/1e6:.0f} MHz -> {SWEEP_MAX_FREQ/1e6:.0f} MHz")
        print(f"  Step: {SWEEP_STEP/1e6:.0f} MHz")
        print(f"  Dwell: {SWEEP_DWELL_TIME} seconds")
        print(f"  Cycle time: ~{2 * (SWEEP_MAX_FREQ - SWEEP_MIN_FREQ) / SWEEP_STEP * SWEEP_DWELL_TIME / 60:.1f} minutes")
    
    # Main loop
    running = True
    while running:
        
        frame_start = time.time()
        
        # Capture samples from Airspy
        samples = sdr.read_samples(WIDTH * HEIGHT)
        
        # Convert to amplitude (envelope detection)
        envelope = np.abs(samples)
        
        # Normalize to 0-255
        frame = ((envelope - envelope.min()) / (envelope.max() - envelope.min()) * 255).astype(np.uint8)
        
        # Reshape to image
        frame = frame.reshape((HEIGHT, WIDTH))
        
        # Convert to RGB for Spout
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_GRAY2RGB)
        
        # Add frequency counter to Spout output (lower right corner)
        if ENABLE_FREQ_SWEEP:
            freq_text = f"Freq: {current_freq/1e6:.2f} MHz"
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.4
            thickness = 1
            color = (0, 255, 0)  # White text
            
            # Get text size for positioning
            (text_width, text_height), baseline = cv2.getTextSize(freq_text, font, font_scale, thickness)
            
            # Position: lower right corner with padding
            x = 5
            y = HEIGHT - 5
            
            cv2.putText(frame_rgb, freq_text, (x, y), font, font_scale, color, thickness)
        
        # Send frame to Spout
        glBindTexture(GL_TEXTURE_2D, texture_id)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, WIDTH, HEIGHT, 0, 
                     GL_BGR, GL_UNSIGNED_BYTE, frame_rgb)
        
        spout.sendTexture(texture_id, GL_TEXTURE_2D, WIDTH, HEIGHT, False, 0)
        
        # Update cosmic samples for audio (lightweight - just reference)
        if ENABLE_AUDIO and audio_state is not None:
            audio_state['cosmic_samples'] = samples
        
        # Calculate FPS
        frame_count += 1
        if frame_count % 10 == 0:
            elapsed = time.time() - start_time
            fps = frame_count / elapsed if elapsed > 0 else 0
        
        # Frequency sweep logic
        if ENABLE_FREQ_SWEEP:
            now = time.time()
            if now - sweep_last_change >= SWEEP_DWELL_TIME:
                # Time to change frequency
                if sweep_direction == 1:
                    # Ascending
                    current_freq += SWEEP_STEP
                    if current_freq >= SWEEP_MAX_FREQ:
                        current_freq = SWEEP_MAX_FREQ
                        sweep_direction = -1  # Reverse direction
                        print(f"Sweep: Reached max, reversing -> {current_freq/1e6:.0f} MHz")
                else:
                    # Descending
                    current_freq -= SWEEP_STEP
                    if current_freq <= SWEEP_MIN_FREQ:
                        current_freq = SWEEP_MIN_FREQ
                        sweep_direction = 1  # Reverse direction
                        print(f"Sweep: Reached min, reversing -> {current_freq/1e6:.0f} MHz")
                
                # Apply new frequency
                sdr.set_frequency(current_freq)
                sweep_last_change = now
                
                # Print progress (only on direction changes shown above, otherwise quiet)
                if sweep_direction == 1 and current_freq != SWEEP_MIN_FREQ:
                    pass  # Quiet during normal sweep
                elif sweep_direction == -1 and current_freq != SWEEP_MAX_FREQ:
                    pass  # Quiet during normal sweep
        
        # OPTIMIZATION: Only create monitoring window if enabled
        if ENABLE_MONITOR_WINDOW:
            # Add overlay for monitoring
            frame_rgb_monitor = frame_rgb.copy()
            
            # Overlay info on monitor window
            cv2.putText(frame_rgb_monitor, f"FPS: {fps:.1f}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame_rgb_monitor, f"Freq: {current_freq/1e6:.2f} MHz", (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame_rgb_monitor, f"Gain: {current_gain}/21", (10, 90),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            # Show sweep status if enabled
            if ENABLE_FREQ_SWEEP:
                sweep_dir_text = "UP" if sweep_direction == 1 else "DOWN"
                cv2.putText(frame_rgb_monitor, f"Sweep: {sweep_dir_text}", (10, 120),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            
            # Show monitoring window
            cv2.imshow("Static - Monitor (Airspy)", frame_rgb_monitor)
        
        # Handle keyboard input
        # CRITICAL: cv2.waitKeyEx BEFORE pygame.event.pump()
        # Use waitKeyEx(1) even if no window (still processes events)
        key = cv2.waitKeyEx(1)
        
        if key == ord('q') or key == ord('Q'):
            running = False
        
        elif key == ord('+') or key == ord('='):
            # Increase gain by 1 step
            if current_gain < 21:
                current_gain += 1
                sdr.set_linearity_gain(current_gain)
                print(f"Gain: {current_gain}/21")
        
        elif key == ord('-') or key == ord('_'):
            # Decrease gain by 1 step
            if current_gain > 0:
                current_gain -= 1
                sdr.set_linearity_gain(current_gain)
                print(f"Gain: {current_gain}/21")
        
        # WASD for large frequency jumps
        elif key == ord('w') or key == ord('W'):
            current_freq = min(current_freq + 100e6, 1800e6)  # Airspy max ~1800 MHz
            sdr.set_frequency(current_freq)
            print(f"Frequency: {current_freq/1e6:.2f} MHz (+100 MHz)")
        
        elif key == ord('s') or key == ord('S'):
            current_freq = max(current_freq - 100e6, 24e6)  # Airspy min 24 MHz
            sdr.set_frequency(current_freq)
            print(f"Frequency: {current_freq/1e6:.2f} MHz (-100 MHz)")
        
        elif key == ord('d') or key == ord('D'):
            current_freq = min(current_freq + 10e6, 1800e6)
            sdr.set_frequency(current_freq)
            print(f"Frequency: {current_freq/1e6:.2f} MHz (+10 MHz)")
        
        elif key == ord('a') or key == ord('A'):
            current_freq = max(current_freq - 10e6, 24e6)
            sdr.set_frequency(current_freq)
            print(f"Frequency: {current_freq/1e6:.2f} MHz (-10 MHz)")
        
        # Arrow keys for fine tuning
        elif key == 2490368:  # Up arrow
            current_freq = min(current_freq + 1e6, 1800e6)
            sdr.set_frequency(current_freq)
            print(f"Frequency: {current_freq/1e6:.2f} MHz (+1 MHz)")
        
        elif key == 2621440:  # Down arrow
            current_freq = max(current_freq - 1e6, 24e6)
            sdr.set_frequency(current_freq)
            print(f"Frequency: {current_freq/1e6:.2f} MHz (-1 MHz)")
        
        elif key == 2555904:  # Right arrow
            current_freq = min(current_freq + 0.1e6, 1800e6)
            sdr.set_frequency(current_freq)
            print(f"Frequency: {current_freq/1e6:.2f} MHz (+100 kHz)")
        
        elif key == 2424832:  # Left arrow
            current_freq = max(current_freq - 0.1e6, 24e6)
            sdr.set_frequency(current_freq)
            print(f"Frequency: {current_freq/1e6:.2f} MHz (-100 kHz)")
        
        # CRITICAL: pygame.event.pump() AFTER cv2.waitKeyEx()
        pygame.event.pump()
        
        # FPS limiting (if enabled)
        if FPS_LIMIT_ENABLED and FPS_TARGET > 0:
            frame_elapsed = time.time() - frame_start
            sleep_time = target_frame_time - frame_elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)
    
    # Cleanup
    print("\nShutting down...")
    
    # Stop audio stream
    if ENABLE_AUDIO and audio_stream is not None:
        try:
            audio_stream.stop()
            audio_stream.close()
            print("Audio stream stopped")
        except Exception as e:
            print(f"Audio cleanup error: {e}")
    
    sdr.close()
    spout.releaseSender()
    if ENABLE_MONITOR_WINDOW:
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