import numpy as np
import tkinter as tk
from tkinter import ttk, messagebox
import time
import threading
import configparser
import os
import datetime
from collections import deque

# Import our modular components
from signal_processing import SignalProcessor
from plutosdr_control import PlutoSDRController
from data_management import DataManager
from gui_controls import GUIControls
from frame_synchronizer import FrameSynchronizer


class LFMApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Enhanced Pulsed LFM Signal Generator with PlutoSDR")

        # Load configuration
        self.load_config()

        # Enhanced parameters based on radar specifications
        self.sample_rate = 40e6  # 40 MHz
        self.center_freq = 5.6e9  # 5.6 GHz (as specified)
        self.bandwidth = 15e6  # 15 MHz bandwidth
        
        # Radar timing and range parameters
        self.c = 3e8  # Speed of light (m/s)
        self.max_range = 10000  # Maximum range in meters (10 km)
        self.range_resolution = self.c / (2 * self.bandwidth)  # Range resolution
        self.max_delay = 2 * self.max_range / self.c  # Maximum delay for 10 km
        self.pulse_start_delay = 50e-6  # 50 us delay before pulse transmission for timing alignment
        
        print(f"Radar Parameters:")
        print(f"  Max range: {self.max_range/1000:.1f} km")
        print(f"  Range resolution: {self.range_resolution:.2f} m")
        print(f"  Max delay: {self.max_delay*1e6:.1f} µs")
        
        # Alternating pulse configuration (matching your VHDL specs)
        self.pulse_configs = {
            "Short": {
                "chirp_duration": 0.3e-6,  # 0.3 µs
                "pri": 6e-6,  # 6 µs PRI
                "samples_pulse": None,
                "samples_pri": None
            },
            "Long": {
                "chirp_duration": 2e-6,  # 2 µs  
                "pri": 51e-6,  # 51 µs PRI
                "samples_pulse": None,
                "samples_pri": None
            }
        }
        
        # Calculate samples for each pulse type
        for pulse_type in self.pulse_configs:
            config = self.pulse_configs[pulse_type]
            config["samples_pulse"] = int(self.sample_rate * config["chirp_duration"])
            config["samples_pri"] = int(self.sample_rate * config["pri"])
        
        # Current pulse settings
        self.current_pulse_type = "Long"  # Start with long pulse
        self.alternating_mode = False  # Disable alternating pulse mode - use only long pulses
        self.pulse_count = 0  # Counter for alternating
        
        # Signal parameters
        self.f_start = -self.bandwidth / 2  # Start at -7.5 MHz
        self.f_end = self.bandwidth / 2     # End at +7.5 MHz
        self.tx_gain = -10  # Better starting gain
        self.rx_gain = 50   # Higher RX gain for better sensitivity
        
        # Window function for pulse shaping
        self.window_function = "hanning"
        self.max_amplitude = 0.5
        
        # Pulse timing parameters
        self.pulse_start_delay = 50e-6  # 50 µs delay before pulse start
        self.c = 299792458  # Speed of light
        
        # Chebyshev window parameters for enhanced sidelobe control
        self.chebyshev_attenuation = 60  # dB, sidelobe attenuation level
        
        # Data storage for analysis
        self.rx_data_buffer = deque(maxlen=1000)
        self.pulse_timing_buffer = deque(maxlen=100)
        
        # Data capture functionality
        self.capture_enabled = False
        self.capture_frames = 0
        self.max_capture_frames = 1000  # Default max frames
        self.capture_filename = None
        self.capture_file_handle = None
        self.capture_metadata = {}
        
        # Performance monitoring
        self.tx_frame_count = 0
        self.rx_frame_count = 0
        self.start_time = time.time()
        
        # Plot update control (30 FPS)
        self.target_fps = 30
        self.plot_update_interval = 1000 // self.target_fps  # milliseconds (33.33 ms for 30 FPS)
        self.last_plot_update = 0
        
        # Transmit control (initialize early)
        self.transmit_enabled = True
        self._cyclic_tx_initialized = False  # Flag for cyclic TX buffer state
        
        # Initialize modules (threading disabled by default for GUI compatibility)
        self.signal_processor = SignalProcessor(self, enable_threading=False)
        self.plutosdr_controller = PlutoSDRController(self)
        self.data_manager = DataManager(self)
        self.frame_synchronizer = FrameSynchronizer(self)
        
        # Calculate initial signal parameters and generate waveform
        self.update_signal_parameters()
        
        # Generate initial TX waveform
        try:
            result = self.signal_processor.generate_alternating_waveform()
            if result is not None and self.signal_processor.tx_waveform is not None:
                print("[SUCCESS] Initial TX waveform generated")
            else:
                print("[WARNING] Initial TX waveform generation returned None")
        except Exception as e:
            print(f"[WARNING] Failed to generate initial TX waveform: {e}")
            import traceback
            print(f"[TRACEBACK] {traceback.format_exc()}")

        # Initialize PlutoSDR/ANTSDR
        try:
            self.sdr = self.plutosdr_controller.initialize()
            
            # Verify SDR was successfully initialized
            if self.sdr is None:
                raise Exception("SDR initialization returned None")
            
            # Initialize loopback state (disabled by default)
            self.loopback_enabled = False
            
            print("📡 ANTSDR E200 initialized - loopback verification completed")
            print("  Use 'Enable Loopback' button to activate loopback for testing")
                
        except Exception as e:
            print(f"❌ SDR initialization failed: {e}")
            messagebox.showerror("Error", f"Failed to initialize SDR: {str(e)}")
            self.sdr = None
            # Don't quit immediately, allow GUI to load but with limited functionality
            print("⚠ Continuing without SDR - limited functionality available")

        # Generate initial alternating waveform
        self.signal_processor.generate_alternating_waveform()
        if (hasattr(self.signal_processor, 'tx_waveform') and 
            self.signal_processor.tx_waveform is not None and 
            len(self.signal_processor.tx_waveform) > 0 and 
            self.sdr is not None):
            try:
                self.sdr.tx(self.signal_processor.tx_waveform)
                self._tx_started = True  # Track that TX buffer is active
                print("✓ TX waveform loaded successfully")
            except Exception as tx_error:
                print(f"⚠ Failed to load TX waveform: {tx_error}")
                self._tx_started = False
        else:
            if self.sdr is None:
                print("⚠ No SDR available - TX not started")
            else:
                print("⚠ No TX waveform generated - TX not started")
            self._tx_started = False

        # GUI elements
        self.gui_controls = GUIControls(self)

        # Threading for SDR receiving
        self.running = True
        self.stream_thread = threading.Thread(target=self.data_manager.enhanced_stream_sdr)
        self.stream_thread.daemon = True
        self.stream_thread.start()

        # Schedule plot updates
        self.data_manager.schedule_plot_update()
        
        # Initialize frame synchronizer after everything is set up
        self.init_frame_synchronizer()

    def load_config(self):
        """Load configuration from file if available"""
        self.config = configparser.ConfigParser()
        config_file = 'radar_config.ini'
        
        if os.path.exists(config_file):
            try:
                self.config.read(config_file)
                print(f"✓ Configuration loaded from {config_file}")
                
                # Load debug mode setting
                self.debug_mode = self.config.getboolean('Debug', 'debug_logging', fallback=True)  # Enable debug temporarily
                print(f"  Debug mode: {'Enabled' if self.debug_mode else 'Disabled'}")
                
            except Exception as e:
                print(f"Warning: Could not read config file: {e}")
                self.debug_mode = True  # Enable debug for testing if config fails
        else:
            print("No config file found, using defaults")
            self.debug_mode = True  # Enable debug for testing

    def update_signal_parameters(self):
        """Update signal parameters based on current pulse type"""
        config = self.pulse_configs[self.current_pulse_type]
        self.chirp_duration = config["chirp_duration"]
        self.pri = config["pri"]
        self.num_samples_chirp = config["samples_pulse"]
        self.num_samples_pri = config["samples_pri"]
        self.t = np.arange(self.num_samples_pri) / self.sample_rate
        
        # Generate TX waveform if signal processor is available
        if hasattr(self, 'signal_processor') and self.signal_processor:
            try:
                result = self.signal_processor.generate_alternating_waveform()
                if result is not None and self.signal_processor.tx_waveform is not None:
                    pass  # Waveform generated successfully
                else:
                    print("TX waveform generation returned None")
            except Exception as e:
                print("Failed to generate TX waveform:", str(e))
                import traceback
                print("Traceback:", traceback.format_exc())

    def update_display_signal(self):
        """Update display signal - delegated to signal processor"""
        self.signal_processor.update_display_signal()
    
    def init_frame_synchronizer(self):
        """Initialize frame synchronizer after startup"""
        if not hasattr(self, 'sdr') or self.sdr is None:
            print("⚠ Skipping frame synchronizer init - no SDR available")
            return
        
        print("\n🎯 Initializing Frame Synchronizer...")
        
        # Start a background thread to auto-calibrate after a delay
        def delayed_calibration():
            time.sleep(5.0)  # Wait longer for system to stabilize and RX data to accumulate
            if self.running and hasattr(self, 'frame_synchronizer'):
                print("🔧 Starting automatic synchronizer calibration...")
                success = self.frame_synchronizer.auto_calibrate()
                if success:
                    print("✅ Frame synchronizer calibrated and active")
                    self.frame_synchronizer.print_status()
                else:
                    print("❌ Frame synchronizer calibration failed")
        
        calibration_thread = threading.Thread(target=delayed_calibration, daemon=True)
        calibration_thread.start()
    
    def get_synchronized_frames(self):
        """Get synchronized frames from the frame synchronizer"""
        if not hasattr(self, 'frame_synchronizer'):
            return None
        return self.frame_synchronizer.get_latest_aligned_frames()
    
    def recalibrate_synchronizer(self):
        """Manually recalibrate the frame synchronizer"""
        if not hasattr(self, 'frame_synchronizer'):
            print("❌ Frame synchronizer not available")
            return False
        
        print("🔄 Manually recalibrating frame synchronizer...")
        self.frame_synchronizer.reset_synchronization()
        success = self.frame_synchronizer.auto_calibrate()
        
        if success:
            print("✅ Manual recalibration successful")
            self.frame_synchronizer.print_status()
        else:
            print("❌ Manual recalibration failed")
        
        return success
    
    def get_sync_status(self):
        """Get current synchronization status"""
        if not hasattr(self, 'frame_synchronizer'):
            return {'active': False, 'available': False}
        return self.frame_synchronizer.get_sync_status()

    def on_closing(self):
        """Handle application closing with proper threading cleanup"""
        print("Shutting down LFM Radar application...")
        self.running = False
        
        # Shutdown signal processor threading first
        if hasattr(self, 'signal_processor'):
            try:
                self.signal_processor.shutdown_threading()
            except Exception as e:
                print(f"⚠ Signal processor shutdown error: {e}")
        
        # Stop frame synchronizer
        if hasattr(self, 'frame_synchronizer'):
            try:
                self.frame_synchronizer.sync_active = False
            except Exception as e:
                print(f"⚠ Frame synchronizer shutdown error: {e}")
        
        # Stop data manager and streaming thread
        if hasattr(self, 'data_manager'):
            try:
                # Give streaming thread time to stop gracefully
                if hasattr(self, 'stream_thread') and self.stream_thread.is_alive():
                    self.stream_thread.join(timeout=2.0)
            except Exception as e:
                print(f"⚠ Data manager shutdown error: {e}")
        
        # Stop SDR
        if hasattr(self, 'plutosdr_controller') and hasattr(self, 'sdr') and self.sdr:
            self.plutosdr_controller.cleanup()
        
        # Close window
        self.root.destroy()
        
        print("✓ Shutdown complete")


if __name__ == "__main__":
    root = tk.Tk()
    app = LFMApp(root)
    
    # Handle window closing
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    
    # Start the GUI
    root.mainloop()
