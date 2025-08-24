import tkinter as tk
from tkinter import ttk, messagebox
import time
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

class GUIControls:
    def __init__(self, app):
        self.app = app
        self.root = app.root
        self.create_enhanced_gui()

    def create_enhanced_gui(self):
        """Create enhanced GUI with additional controls"""
        # Main frame for controls
        main_frame = ttk.Frame(self.root)
        main_frame.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        
        # Pulse configuration frame
        pulse_frame = ttk.LabelFrame(main_frame, text="Pulse Configuration")
        pulse_frame.grid(row=0, column=0, columnspan=2, padx=5, pady=5, sticky="ew")
        
        # Alternating mode control
        ttk.Label(pulse_frame, text="Pulse Mode:").grid(row=0, column=0, padx=5, pady=5)
        self.alternating_var = tk.BooleanVar(value=self.app.alternating_mode)
        alternating_check = ttk.Checkbutton(pulse_frame, text="Alternating Short/Long", 
                                          variable=self.alternating_var,
                                          command=self.toggle_alternating_mode)
        alternating_check.grid(row=0, column=1, padx=5, pady=5)
        
        # Current pulse type (for manual mode)
        ttk.Label(pulse_frame, text="Current Type:").grid(row=1, column=0, padx=5, pady=5)
        self.pulse_type_var = tk.StringVar(value=self.app.current_pulse_type)
        pulse_menu = ttk.Combobox(pulse_frame, textvariable=self.pulse_type_var, 
                                values=["Short", "Long"], state="readonly")
        pulse_menu.grid(row=1, column=1, padx=5, pady=5)
        pulse_menu.bind("<<ComboboxSelected>>", self.manual_pulse_change)
        
        # Short pulse configuration
        ttk.Label(pulse_frame, text="Short Pulse Width (µs):").grid(row=2, column=0, padx=5, pady=5)
        self.short_pulse_width_entry = ttk.Entry(pulse_frame, width=10)
        self.short_pulse_width_entry.insert(0, str(self.app.pulse_configs["Short"]["chirp_duration"] * 1e6))
        self.short_pulse_width_entry.grid(row=2, column=1, padx=5, pady=5)
        
        ttk.Label(pulse_frame, text="Short Pulse Period (µs):").grid(row=3, column=0, padx=5, pady=5)
        self.short_pulse_period_entry = ttk.Entry(pulse_frame, width=10)
        self.short_pulse_period_entry.insert(0, str(self.app.pulse_configs["Short"]["pri"] * 1e6))
        self.short_pulse_period_entry.grid(row=3, column=1, padx=5, pady=5)
        
        # Long pulse configuration
        ttk.Label(pulse_frame, text="Long Pulse Width (µs):").grid(row=2, column=2, padx=5, pady=5)
        self.long_pulse_width_entry = ttk.Entry(pulse_frame, width=10)
        self.long_pulse_width_entry.insert(0, str(self.app.pulse_configs["Long"]["chirp_duration"] * 1e6))
        self.long_pulse_width_entry.grid(row=2, column=3, padx=5, pady=5)
        
        ttk.Label(pulse_frame, text="Long Pulse Period (µs):").grid(row=3, column=2, padx=5, pady=5)
        self.long_pulse_period_entry = ttk.Entry(pulse_frame, width=10)
        self.long_pulse_period_entry.insert(0, str(self.app.pulse_configs["Long"]["pri"] * 1e6))
        self.long_pulse_period_entry.grid(row=3, column=3, padx=5, pady=5)
        
        # RF Configuration frame
        rf_frame = ttk.LabelFrame(main_frame, text="RF Configuration")
        rf_frame.grid(row=1, column=0, columnspan=2, padx=5, pady=5, sticky="ew")

        ttk.Label(rf_frame, text="Sample Rate (MHz):").grid(row=0, column=0, padx=5, pady=5)
        self.sample_rate_entry = ttk.Entry(rf_frame)
        self.sample_rate_entry.insert(0, str(self.app.sample_rate / 1e6))
        self.sample_rate_entry.grid(row=0, column=1, padx=5, pady=5)

        ttk.Label(rf_frame, text="Bandwidth (MHz):").grid(row=1, column=0, padx=5, pady=5)
        self.bandwidth_entry = ttk.Entry(rf_frame)
        self.bandwidth_entry.insert(0, str(self.app.bandwidth / 1e6))
        self.bandwidth_entry.grid(row=1, column=1, padx=5, pady=5)

        ttk.Label(rf_frame, text="Center Frequency (GHz):").grid(row=2, column=0, padx=5, pady=5)
        self.center_freq_entry = ttk.Entry(rf_frame)
        self.center_freq_entry.insert(0, str(self.app.center_freq / 1e9))
        self.center_freq_entry.grid(row=2, column=1, padx=5, pady=5)

        # Mode Configuration frame
        mode_frame = ttk.LabelFrame(main_frame, text="Operating Mode Configuration")
        mode_frame.grid(row=2, column=0, columnspan=2, padx=5, pady=5, sticky="ew")
        
        # TDD/FDD mode control
        ttk.Label(mode_frame, text="Operating Mode:").grid(row=0, column=0, padx=5, pady=5)
        self.tdd_mode_var = tk.BooleanVar(value=getattr(self.app, 'tdd_enabled', False))
        tdd_mode_check = ttk.Checkbutton(mode_frame, text="TDD Mode (Time Division Duplex)", 
                                       variable=self.tdd_mode_var,
                                       command=self.toggle_tdd_mode)
        tdd_mode_check.grid(row=0, column=1, padx=5, pady=5)
        
        # Mode status display
        self.mode_status_label = ttk.Label(mode_frame, text="Current: FDD Mode", foreground="blue")
        self.mode_status_label.grid(row=0, column=2, padx=5, pady=5)
        
        # TDD configuration options (when TDD is enabled)
        self.tdd_config_frame = ttk.Frame(mode_frame)
        self.tdd_config_frame.grid(row=1, column=0, columnspan=3, padx=5, pady=5, sticky="ew")
        
        ttk.Label(self.tdd_config_frame, text="TDD Frame Length (ms):").grid(row=0, column=0, padx=5, pady=2)
        self.tdd_frame_length_entry = ttk.Entry(self.tdd_config_frame, width=10)
        self.tdd_frame_length_entry.insert(0, "0.057")  # Default 57 µs
        self.tdd_frame_length_entry.grid(row=0, column=1, padx=5, pady=2)
        
        ttk.Label(self.tdd_config_frame, text="TX/RX Switch Point (ms):").grid(row=0, column=2, padx=5, pady=2)
        self.tdd_switch_point_entry = ttk.Entry(self.tdd_config_frame, width=10)
        self.tdd_switch_point_entry.insert(0, "0.0285")  # Half of 57 µs
        self.tdd_switch_point_entry.grid(row=0, column=3, padx=5, pady=2)
        
        # Initially hide TDD config if not in TDD mode
        if not getattr(self.app, 'tdd_enabled', False):
            self.tdd_config_frame.grid_remove()

        # Gain Configuration frame
        gain_frame = ttk.LabelFrame(main_frame, text="Gain Configuration")
        gain_frame.grid(row=3, column=0, columnspan=2, padx=5, pady=5, sticky="ew")

        ttk.Label(gain_frame, text="TX Gain (dB):").grid(row=0, column=0, padx=5, pady=5)
        self.tx_gain_entry = ttk.Entry(gain_frame)
        self.tx_gain_entry.insert(0, str(self.app.tx_gain))
        self.tx_gain_entry.grid(row=0, column=1, padx=5, pady=5)

        ttk.Label(gain_frame, text="RX Gain (dB):").grid(row=1, column=0, padx=5, pady=5)
        self.rx_gain_entry = ttk.Entry(gain_frame)
        self.rx_gain_entry.insert(0, str(self.app.rx_gain))
        self.rx_gain_entry.grid(row=1, column=1, padx=5, pady=5)

        # Window function selection
        ttk.Label(gain_frame, text="Window Function:").grid(row=2, column=0, padx=5, pady=5)
        self.window_var = tk.StringVar(value=self.app.window_function)
        window_menu = ttk.Combobox(gain_frame, textvariable=self.window_var,
                                 values=["hanning", "hamming", "blackman", "chebyshev", "rectangular"],
                                 state="readonly")
        window_menu.grid(row=2, column=1, padx=5, pady=5)
        
        # Chebyshev window attenuation control
        ttk.Label(gain_frame, text="Chebyshev Atten (dB):").grid(row=3, column=0, padx=5, pady=5)
        self.chebyshev_atten_entry = ttk.Entry(gain_frame, width=10)
        self.chebyshev_atten_entry.insert(0, str(self.app.chebyshev_attenuation))
        self.chebyshev_atten_entry.grid(row=3, column=1, padx=5, pady=5)

        # Control buttons frame
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=4, column=0, columnspan=2, padx=5, pady=10, sticky="ew")

        # Transmit control
        self.transmit_var = tk.BooleanVar(value=self.app.transmit_enabled)
        transmit_check = ttk.Checkbutton(button_frame, text="Enable Transmit", 
                                       variable=self.transmit_var,
                                       command=self.toggle_transmit)
        transmit_check.grid(row=0, column=0, padx=5, pady=5)
        
        # Loopback control
        self.loopback_var = tk.BooleanVar(value=self.app.loopback_enabled)
        loopback_check = ttk.Checkbutton(button_frame, text="Enable Loopback", 
                                       variable=self.loopback_var,
                                       command=self.toggle_loopback)
        loopback_check.grid(row=0, column=1, padx=5, pady=5)
        
        # Debug mode control
        self.debug_var = tk.BooleanVar(value=self.app.debug_mode)
        debug_check = ttk.Checkbutton(button_frame, text="Debug Mode", 
                                    variable=self.debug_var,
                                    command=self.toggle_debug_mode)
        debug_check.grid(row=0, column=2, padx=5, pady=5)
        
        # Threading performance control
        self.threading_var = tk.BooleanVar(value=False)  # Start with threading disabled for GUI compatibility
        threading_check = ttk.Checkbutton(button_frame, text="Enable Threading", 
                                        variable=self.threading_var,
                                        command=self.toggle_threading)
        threading_check.grid(row=1, column=2, padx=5, pady=5)

        ttk.Button(button_frame, text="Apply Changes", 
                  command=self.apply_enhanced_changes).grid(row=0, column=3, padx=5, pady=5)
        ttk.Button(button_frame, text="Reset to Defaults", 
                  command=self.reset_to_defaults).grid(row=0, column=4, padx=5, pady=5)
        ttk.Button(button_frame, text="Test Loopback", 
                  command=self.test_loopback_modes).grid(row=0, column=5, padx=5, pady=5)
        ttk.Button(button_frame, text="START TX", 
                  command=self.trigger_transmission).grid(row=0, column=6, padx=5, pady=5)

        ttk.Button(button_frame, text="Check RX Isolation", 
                  command=self.check_rx_isolation).grid(row=1, column=0, padx=5, pady=5)
        ttk.Button(button_frame, text="Diagnose RX", 
                  command=self.diagnose_rx_path).grid(row=1, column=1, padx=5, pady=5)
        ttk.Button(button_frame, text="Read Attributes", 
                  command=self.read_device_attributes).grid(row=1, column=2, padx=5, pady=5)
        ttk.Button(button_frame, text="Dump All Attributes", 
                  command=self.dump_all_attributes_to_file).grid(row=1, column=3, padx=5, pady=5)
        ttk.Button(button_frame, text="Check Scan Elements", 
                  command=self.check_and_enable_scan_elements).grid(row=1, column=4, padx=5, pady=5)
        ttk.Button(button_frame, text="SSH Inspection", 
                  command=self.ssh_device_inspection).grid(row=1, column=5, padx=5, pady=5)
        ttk.Button(button_frame, text="Save RX Data", 
                  command=self.save_rx_data).grid(row=1, column=6, padx=5, pady=5)
        
        # Data capture buttons (new row)
        self.start_capture_btn = ttk.Button(button_frame, text="Start Capture", 
                                          command=self.start_capture)
        self.start_capture_btn.grid(row=2, column=2, padx=5, pady=5)
        
        self.stop_capture_btn = ttk.Button(button_frame, text="Stop Capture", 
                                         command=self.stop_capture, state="disabled")
        self.stop_capture_btn.grid(row=2, column=3, padx=5, pady=5)
        
        # Frame synchronizer controls (new row)
        sync_frame = ttk.LabelFrame(main_frame, text="Frame Synchronizer")
        sync_frame.grid(row=5, column=0, columnspan=2, padx=5, pady=5, sticky="ew")
        
        ttk.Button(sync_frame, text="Initialize Sync", 
                  command=self.init_frame_sync).grid(row=0, column=0, padx=5, pady=5)
        ttk.Button(sync_frame, text="Recalibrate", 
                  command=self.recalibrate_sync).grid(row=0, column=1, padx=5, pady=5)
        ttk.Button(sync_frame, text="Show Sync Status", 
                  command=self.show_sync_status).grid(row=0, column=2, padx=5, pady=5)
        
        # Sync status display
        self.sync_status_label = ttk.Label(sync_frame, text="Sync Status: Not Initialized", 
                                         foreground="orange")
        self.sync_status_label.grid(row=1, column=0, columnspan=3, padx=5, pady=5)
        
        ttk.Button(button_frame, text="Save Configuration", 
                  command=self.save_configuration).grid(row=2, column=4, padx=5, pady=5)
        ttk.Button(button_frame, text="Stop", 
                  command=self.enhanced_stop).grid(row=2, column=5, padx=5, pady=5)

        # Status frame
        status_frame = ttk.LabelFrame(main_frame, text="Status")
        status_frame.grid(row=5, column=0, columnspan=2, padx=5, pady=5, sticky="ew")
        
        self.status_label = ttk.Label(status_frame, text="Initializing...")
        self.status_label.grid(row=0, column=0, padx=5, pady=5)
        
        # Expose status label to app
        self.app.status_label = self.status_label
        
        # Update initial mode status
        if getattr(self.app, 'tdd_enabled', False):
            self.mode_status_label.config(text="Current: TDD Mode", foreground="green")
            self.tdd_config_frame.grid()
        else:
            self.mode_status_label.config(text="Current: FDD Mode", foreground="blue")
            self.tdd_config_frame.grid_remove()
            
        # Set up plots
        self.setup_plots()

    def setup_plots(self):
        """Set up enhanced plotting with four subplots focused on RX data visualization and range display"""
        self.fig, ((self.ax1, self.ax2), (self.ax_rx, self.ax_spectrum)) = plt.subplots(2, 2, figsize=(15, 10))
        self.fig.suptitle('Enhanced LFM Radar - Real-time RX Analysis with 10km Range Display')

        # Initialize plot data storage
        self.update_plot_data = {
            'rx_samples': np.zeros(1000, dtype=np.complex64),
            'detected_freq': None,
            'pulse_type': self.app.current_pulse_type,
            'alternating_enabled': self.app.alternating_mode
        }

        # TX time-domain plot (TX only)
        self.ax1.set_title("TX Signal")
        self.ax1.set_xlabel("Time (µs)")
        self.ax1.set_ylabel("Amplitude")
        self.line_tx_real, = self.ax1.plot([], [], 'b-', label="TX Real", linewidth=1.5)
        self.line_tx_imag, = self.ax1.plot([], [], 'r-', label="TX Imag", linewidth=1.5)

        # Add range markers
        self.range_markers = []
        for range_km in [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]:
            range_samples = self.calculate_samples_from_range(range_km * 1000)
            range_time_us = range_samples / self.app.sample_rate * 1e6
            line = self.ax1.axvline(x=range_time_us, color='gray', linestyle=':', alpha=0.5, label=f'{range_km}km' if range_km == 1 else "")
            self.range_markers.append(line)
        
        self.ax1.legend()
        self.ax1.grid(True, alpha=0.3)

        # RX Range Display (main radar display)
        self.ax2.set_title("RX Signal vs Range (Radar Display)")
        self.ax2.set_xlabel("Range (km)")
        self.ax2.set_ylabel("Amplitude")
        self.line_rx_range_mag, = self.ax2.plot([], [], 'g-', label="RX Magnitude", linewidth=1.2)
        self.line_rx_range_fft, = self.ax2.plot([], [], 'b-', label="RX FFT (dB)", linewidth=1.0, alpha=0.8)
        self.ax2.set_xlim(0, 10)  # 0 to 10 km
        self.ax2.legend()
        self.ax2.grid(True, alpha=0.3)

        # RX I/Q plot (time domain with range axis)
        self.ax_rx.set_title("RX I/Q Data - Time/Range Domain")
        self.ax_rx.set_xlabel("Range (m)")
        self.ax_rx.set_ylabel("Amplitude")
        self.line_rx_real, = self.ax_rx.plot([], [], 'b-', label="I (Real)", linewidth=1.2)
        self.line_rx_imag, = self.ax_rx.plot([], [], 'r-', label="Q (Imaginary)", linewidth=1.2)
        self.line_rx_envelope, = self.ax_rx.plot([], [], 'k--', label="Envelope", linewidth=1.0, alpha=0.7)
        self.ax_rx.set_xlim(0, 10000)  # 0 to 10000 meters
        self.ax_rx.legend()
        self.ax_rx.grid(True, alpha=0.3)

        # Enhanced spectrum plot
        self.ax_spectrum.set_title("RX Signal Spectrum Analysis")
        self.ax_spectrum.set_xlabel("Frequency (MHz)")
        self.ax_spectrum.set_ylabel("Power (dB)")
        self.line_spectrum, = self.ax_spectrum.plot([], [], 'g-', linewidth=1.0, label="RX Spectrum")
        self.line_peak_marker, = self.ax_spectrum.plot([], [], 'ro', markersize=8, label="Peak")
        self.ax_spectrum.legend()
        self.ax_spectrum.grid(True, alpha=0.3)

        # Enhanced frequency detection and RX stats text
        self.freq_text = self.ax_spectrum.text(0.02, 0.98, "Detected Freq: N/A MHz", 
                                             transform=self.ax_spectrum.transAxes,
                                             verticalalignment='top', 
                                             bbox=dict(facecolor='white', alpha=0.8))
        
        self.rx_stats_text = self.ax_spectrum.text(0.02, 0.85, "RX Stats: Initializing...", 
                                                 transform=self.ax_spectrum.transAxes,
                                                 verticalalignment='top', 
                                                 bbox=dict(facecolor='lightgreen', alpha=0.8))

        # Status text
        self.status_text = self.fig.text(0.02, 0.02, "Status: Initializing...", 
                                       bbox=dict(facecolor='lightblue', alpha=0.8))

        # Create plot window
        self.plot_window = tk.Toplevel(self.root)
        self.plot_window.title("LFM Radar - Real-time Plots")
        self.plot_window.geometry("1200x800")
        
        # Embed matplotlib figure in tkinter
        self.canvas = FigureCanvasTkAgg(self.fig, self.plot_window)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=1)
        
        # Expose plot components to app
        self.app.fig = self.fig
        self.app.canvas = self.canvas
        self.app.update_plot_data = self.update_plot_data
        self.app.ax1 = self.ax1
        self.app.ax2 = self.ax2
        self.app.ax_rx = self.ax_rx
        self.app.ax_spectrum = self.ax_spectrum
        self.app.line_tx_real = self.line_tx_real
        self.app.line_tx_imag = self.line_tx_imag
        self.app.line_rx_range_mag = self.line_rx_range_mag
        self.app.line_rx_range_fft = self.line_rx_range_fft
        self.app.line_rx_real = self.line_rx_real
        self.app.line_rx_imag = self.line_rx_imag
        self.app.line_rx_envelope = self.line_rx_envelope
        self.app.line_spectrum = self.line_spectrum
        self.app.line_peak_marker = self.line_peak_marker
        self.app.freq_text = self.freq_text
        self.app.rx_stats_text = self.rx_stats_text
        self.app.status_text = self.status_text
        self.app.range_markers = self.range_markers

    def calculate_samples_from_range(self, range_meters):
        """Calculate the number of samples corresponding to a given range"""
        # Two-way travel time for radar
        travel_time = 2 * range_meters / 3e8  # c = 3e8 m/s
        samples = travel_time * self.app.sample_rate
        return int(samples)

    def toggle_alternating_mode(self):
        """Toggle alternating pulse mode"""
        self.app.alternating_mode = self.alternating_var.get()
        print(f"Alternating mode: {'Enabled' if self.app.alternating_mode else 'Disabled'}")

    def manual_pulse_change(self, event=None):
        """Handle manual pulse type change"""
        if not self.app.alternating_mode:
            self.app.current_pulse_type = self.pulse_type_var.get()
            self.app.update_signal_parameters()
            print(f"Pulse type changed to: {self.app.current_pulse_type}")

    def toggle_tdd_mode(self):
        """Toggle TDD/FDD mode"""
        tdd_enabled = self.tdd_mode_var.get()
        
        if tdd_enabled:
            # Configure TDD mode
            self.app.tdd_enabled = True
            self.mode_status_label.config(text="Current: TDD Mode", foreground="green")
            self.tdd_config_frame.grid()
            print("TDD mode enabled - reconfiguring SDR...")
            
            # Reconfigure SDR for TDD mode
            if hasattr(self.app, 'plutosdr_controller') and self.app.plutosdr_controller:
                try:
                    self.app.plutosdr_controller.configure_tdd_timing()
                    print("✓ TDD mode configured successfully")
                except Exception as e:
                    print(f"❌ TDD configuration failed: {e}")
                    # Revert GUI state on failure
                    self.app.tdd_enabled = False
                    self.tdd_mode_var.set(False)
                    self.mode_status_label.config(text="Current: FDD Mode", foreground="blue")
                    self.tdd_config_frame.grid_remove()
        else:
            # Configure FDD mode
            self.app.tdd_enabled = False
            self.mode_status_label.config(text="Current: FDD Mode", foreground="blue")
            self.tdd_config_frame.grid_remove()
            print("FDD mode enabled")
            
            # Disable TDD controller if it exists
            if hasattr(self.app, 'tdd_controller') and self.app.tdd_controller:
                try:
                    self.app.tdd_controller.enable = False
                    self.app.tdd_controller = None
                    print("✓ TDD controller disabled")
                except Exception as e:
                    print(f"⚠ TDD controller disable warning: {e}")

    def toggle_transmit(self):
        """Toggle transmit enable/disable"""
        self.app.transmit_enabled = self.transmit_var.get()
        
        if self.app.transmit_enabled:
            print(f"Transmit: Enabled")
            # Re-enable TX channels if disabled
            if hasattr(self.app, 'sdr') and self.app.sdr is not None:
                try:
                    self.app.sdr.tx_enabled_channels = [0]
                    print("✓ TX channels re-enabled")
                except Exception as e:
                    print(f"⚠ Warning: Could not re-enable TX channels: {e}")
        else:
            print(f"Transmit: Disabled")
            # Actually stop TX transmission
            if hasattr(self.app, 'sdr') and self.app.sdr is not None:
                try:
                    # Method 1: Destroy TX buffer to stop transmission
                    if hasattr(self.app.sdr, 'tx_destroy_buffer'):
                        self.app.sdr.tx_destroy_buffer()
                        print("✓ TX buffer destroyed")
                    
                    # Method 2: Disable TX channels 
                    self.app.sdr.tx_enabled_channels = []
                    print("✓ TX channels disabled")
                    
                    # Reset cyclic TX initialization flag
                    if hasattr(self.app, '_cyclic_tx_initialized'):
                        self.app._cyclic_tx_initialized = False
                        print("✓ TX initialization reset")
                        
                except Exception as e:
                    print(f"⚠ Warning: Could not fully disable TX: {e}")
            
            print("📡 TX transmission should now be stopped")

    def toggle_loopback(self):
        """Toggle loopback mode"""
        self.app.loopback_enabled = self.loopback_var.get()
        print(f"Loopback: {'Enabled' if self.app.loopback_enabled else 'Disabled'}")

    def toggle_debug_mode(self):
        """Toggle debug mode"""
        self.app.debug_mode = self.debug_var.get()
        print(f"Debug mode: {'Enabled' if self.app.debug_mode else 'Disabled'}")
        
    def toggle_threading(self):
        """Toggle signal processing threading for performance"""
        if hasattr(self.app, 'signal_processor') and self.app.signal_processor:
            old_threading = self.app.signal_processor.enable_threading
            self.app.signal_processor.enable_threading = self.threading_var.get()
            
            # If switching from disabled to enabled, start background threads
            if not old_threading and self.app.signal_processor.enable_threading:
                try:
                    self.app.signal_processor._start_background_threads()
                    print("🔄 Threading enabled - background threads started")
                except Exception as e:
                    print(f"⚠ Failed to start threading: {e}")
                    self.app.signal_processor.enable_threading = False
                    self.threading_var.set(False)
            # If switching from enabled to disabled, shutdown threads
            elif old_threading and not self.app.signal_processor.enable_threading:
                try:
                    self.app.signal_processor.shutdown_threading()
                    # Restart with threading disabled
                    self.app.signal_processor._initialize_threading_components()
                    print("🔄 Threading disabled - switched to synchronous processing")
                except Exception as e:
                    print(f"⚠ Threading shutdown warning: {e}")
            
            print(f"Signal processing threading: {'Enabled' if self.app.signal_processor.enable_threading else 'Disabled'}")
        else:
            print("⚠ Signal processor not available for threading control")

    def apply_enhanced_changes(self):
        """Apply configuration changes from GUI"""
        try:
            # Update pulse configurations
            self.app.pulse_configs["Short"]["chirp_duration"] = float(self.short_pulse_width_entry.get()) * 1e-6
            self.app.pulse_configs["Short"]["pri"] = float(self.short_pulse_period_entry.get()) * 1e-6
            self.app.pulse_configs["Long"]["chirp_duration"] = float(self.long_pulse_width_entry.get()) * 1e-6
            self.app.pulse_configs["Long"]["pri"] = float(self.long_pulse_period_entry.get()) * 1e-6
            
            # Recalculate samples
            for pulse_type in self.app.pulse_configs:
                config = self.app.pulse_configs[pulse_type]
                config["samples_pulse"] = int(self.app.sample_rate * config["chirp_duration"])
                config["samples_pri"] = int(self.app.sample_rate * config["pri"])
            
            # Update RF parameters
            self.app.sample_rate = float(self.sample_rate_entry.get()) * 1e6
            self.app.bandwidth = float(self.bandwidth_entry.get()) * 1e6
            self.app.center_freq = float(self.center_freq_entry.get()) * 1e9
            
            # Update gains
            self.app.tx_gain = int(self.tx_gain_entry.get())
            self.app.rx_gain = int(self.rx_gain_entry.get())
            
            # Update window function
            self.app.window_function = self.window_var.get()
            self.app.chebyshev_attenuation = float(self.chebyshev_atten_entry.get())
            
            # Apply to SDR
            if hasattr(self.app, 'sdr') and self.app.sdr:
                self.app.sdr.sample_rate = int(self.app.sample_rate)
                self.app.sdr.tx_lo = int(self.app.center_freq)
                self.app.sdr.rx_lo = int(self.app.center_freq)
                self.app.sdr.tx_hardwaregain_chan0 = self.app.tx_gain
                self.app.sdr.rx_hardwaregain_chan0 = self.app.rx_gain
            
            # Update signal parameters
            self.app.update_signal_parameters()
            
            # Regenerate waveform
            self.app.signal_processor.generate_alternating_waveform()
            
            messagebox.showinfo("Success", "Configuration applied successfully")
            print("✓ Configuration changes applied")
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to apply changes: {str(e)}")
            print(f"❌ Failed to apply changes: {e}")

    def reset_to_defaults(self):
        """Reset all parameters to default values"""
        # Reset to original values
        self.short_pulse_width_entry.delete(0, tk.END)
        self.short_pulse_width_entry.insert(0, "0.3")
        
        self.short_pulse_period_entry.delete(0, tk.END)
        self.short_pulse_period_entry.insert(0, "6.0")
        
        self.long_pulse_width_entry.delete(0, tk.END)
        self.long_pulse_width_entry.insert(0, "2.0")
        
        self.long_pulse_period_entry.delete(0, tk.END)
        self.long_pulse_period_entry.insert(0, "51.0")
        
        self.sample_rate_entry.delete(0, tk.END)
        self.sample_rate_entry.insert(0, "40.0")
        
        self.bandwidth_entry.delete(0, tk.END)
        self.bandwidth_entry.insert(0, "15.0")
        
        self.center_freq_entry.delete(0, tk.END)
        self.center_freq_entry.insert(0, "5.6")
        
        self.tx_gain_entry.delete(0, tk.END)
        self.tx_gain_entry.insert(0, "-10")
        
        self.rx_gain_entry.delete(0, tk.END)
        self.rx_gain_entry.insert(0, "50")
        
        self.window_var.set("hanning")
        
        self.chebyshev_atten_entry.delete(0, tk.END)
        self.chebyshev_atten_entry.insert(0, "60")
        
        print("✓ Reset to default values")

    def save_configuration(self):
        """Save current configuration to file"""
        try:
            import configparser
            config = configparser.ConfigParser()
            
            config['Pulse'] = {
                'short_width_us': self.short_pulse_width_entry.get(),
                'short_period_us': self.short_pulse_period_entry.get(),
                'long_width_us': self.long_pulse_width_entry.get(),
                'long_period_us': self.long_pulse_period_entry.get(),
                'alternating_mode': str(self.app.alternating_mode),
                'current_type': self.app.current_pulse_type
            }
            
            config['RF'] = {
                'sample_rate_mhz': self.sample_rate_entry.get(),
                'bandwidth_mhz': self.bandwidth_entry.get(),
                'center_freq_ghz': self.center_freq_entry.get(),
                'tx_gain_db': self.tx_gain_entry.get(),
                'rx_gain_db': self.rx_gain_entry.get()
            }
            
            config['Signal'] = {
                'window_function': self.window_var.get(),
                'chebyshev_attenuation_db': self.chebyshev_atten_entry.get()
            }
            
            config['Mode'] = {
                'tdd_enabled': str(self.app.tdd_enabled),
                'transmit_enabled': str(self.app.transmit_enabled),
                'loopback_enabled': str(self.app.loopback_enabled)
            }
            
            config['Debug'] = {
                'debug_logging': str(self.app.debug_mode)
            }
            
            with open('radar_config.ini', 'w') as configfile:
                config.write(configfile)
            
            messagebox.showinfo("Success", "Configuration saved to radar_config.ini")
            print("✓ Configuration saved to radar_config.ini")
            
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save configuration: {str(e)}")
            print(f"❌ Failed to save configuration: {e}")

    def enhanced_stop(self):
        """Stop the application"""
        self.app.running = False
        self.root.quit()

    # Delegate methods to app modules
    def test_loopback_modes(self):
        """Test loopback modes"""
        if hasattr(self.app, 'test_loopback_modes'):
            self.app.test_loopback_modes()

    def trigger_transmission(self):
        """Trigger transmission"""
        if hasattr(self.app, 'trigger_transmission'):
            self.app.trigger_transmission()

    def check_rx_isolation(self):
        """Check RX isolation"""
        if hasattr(self.app, 'check_rx_isolation'):
            self.app.check_rx_isolation()

    def diagnose_rx_path(self):
        """Diagnose RX path"""
        if hasattr(self.app, 'diagnose_rx_path'):
            self.app.diagnose_rx_path()

    def read_device_attributes(self):
        """Read device attributes"""
        if hasattr(self.app, 'read_device_attributes'):
            self.app.read_device_attributes()

    def dump_all_attributes_to_file(self):
        """Dump all attributes to file"""
        if hasattr(self.app, 'dump_all_attributes_to_file'):
            self.app.dump_all_attributes_to_file()

    def check_and_enable_scan_elements(self):
        """Check and enable scan elements"""
        if hasattr(self.app, 'check_and_enable_scan_elements'):
            self.app.check_and_enable_scan_elements()

    def ssh_device_inspection(self):
        """SSH device inspection"""
        if hasattr(self.app, 'ssh_device_inspection'):
            self.app.ssh_device_inspection()

    def save_rx_data(self):
        """Save RX data"""
        if hasattr(self.app, 'data_manager'):
            self.app.data_manager.save_rx_data()

    def start_capture(self):
        """Start data capture"""
        if hasattr(self.app, 'data_manager'):
            self.app.data_manager.start_capture()

    def stop_capture(self):
        """Stop data capture"""
        if hasattr(self.app, 'data_manager'):
            self.app.data_manager.stop_capture()

    def test_loopback_modes(self):
        """Test loopback modes comprehensively"""
        print("\n" + "="*50)
        print("COMPREHENSIVE LOOPBACK MODE TEST")
        print("="*50)
        
        # Store original transmit state
        original_transmit_state = self.app.transmit_enabled
        print(f"Original transmit state: {'Enabled' if original_transmit_state else 'Disabled'}")
        
        try:
            # Enable transmit for loopback test
            self.app.transmit_enabled = True
            if hasattr(self.app, 'plutosdr_controller'):
                self.app.plutosdr_controller.configure_sdr()
            
            # Wait for system to stabilize
            import time
            time.sleep(0.5)
            
            print("\n📊 Testing loopback detection...")
            
            # Get RX data for analysis
            rx_samples = self.app.sdr.rx()
            rx_power = np.mean(np.abs(rx_samples)**2)
            
            print(f"📈 RX Power: {rx_power:.8f}")
            
            # Check for correlation with TX signal
            if hasattr(self.app, 'signal_processor') and hasattr(self.app.signal_processor, 'tx_waveform'):
                tx_waveform = self.app.signal_processor.tx_waveform
                if len(rx_samples) >= len(tx_waveform):
                    correlation = np.correlate(rx_samples[:len(tx_waveform)], tx_waveform, mode='valid')
                    max_correlation = np.max(np.abs(correlation))
                    print(f"📈 Max correlation: {max_correlation:.6f}")
                    
                    if max_correlation > 0.1:
                        print("✅ Strong correlation detected - Loopback is working!")
                        self.app.status_label.config(text="Loopback test: Strong correlation detected")
                    else:
                        print("⚠ Weak correlation - Check connections")
                        self.app.status_label.config(text="Loopback test: Weak correlation")
                else:
                    print("⚠ Insufficient samples for correlation test")
                    self.app.status_label.config(text="Loopback test: Insufficient samples")
            else:
                print("⚠ No TX waveform available for comparison")
                self.app.status_label.config(text="Loopback test: No TX reference")
            
        except Exception as e:
            print(f"❌ Loopback test failed: {e}")
            self.app.status_label.config(text=f"Loopback test failed: {e}")
        
        finally:
            # Restore original transmit state
            self.app.transmit_enabled = original_transmit_state
            if hasattr(self, 'transmit_var'):
                self.transmit_var.set(self.app.transmit_enabled)
            print(f"✓ Restored transmit state: {'Enabled' if self.app.transmit_enabled else 'Disabled'}")
        
        print("="*50)

    def trigger_transmission(self):
        """Trigger active transmission"""
        print("\n" + "="*50)
        print("TRIGGERING ACTIVE TRANSMISSION")
        print("="*50)
        
        try:
            # Check if transmit is enabled in software
            if not self.app.transmit_enabled:
                print("❌ Software TX is disabled - enable transmit first")
                self.app.status_label.config(text="Enable TX first before triggering")
                return
            
            # Enable transmission through PlutoSDR controller
            if hasattr(self.app, 'plutosdr_controller'):
                success = self.app.plutosdr_controller.trigger_transmission()
                if success:
                    print("✅ Transmission triggered successfully!")
                    self.app.status_label.config(text="✅ TX actively transmitting!")
                else:
                    print("⚠ Transmission trigger uncertain")
                    self.app.status_label.config(text="⚠ TX trigger uncertain")
            else:
                print("❌ PlutoSDR controller not available")
                self.app.status_label.config(text="❌ PlutoSDR controller missing")
            
        except Exception as e:
            print(f"❌ Transmission trigger failed: {e}")
            self.app.status_label.config(text=f"TX trigger failed: {e}")
        
        print("="*50)

    def check_rx_isolation(self):
        """Check RX isolation by testing with TX on/off"""
        print("\n" + "="*50)
        print("RX Isolation Check")
        print("="*50)
        
        # Store original TX state
        original_tx_state = self.app.transmit_enabled
        
        try:
            # Step 1: Measure RX with TX enabled
            print("📊 Step 1: Measuring RX with TX enabled...")
            rx_with_tx = self.app.sdr.rx()
            rx_with_tx_power = np.mean(np.abs(rx_with_tx)**2)
            print(f"  RX power with TX: {rx_with_tx_power:.8f}")
            
            # Step 2: Temporarily disable TX
            print("\n📊 Step 2: Temporarily disabling TX...")
            self.app.transmit_enabled = False
            import time
            time.sleep(0.3)  # Allow TX to stop
            
            # Measure RX noise floor
            print("📊 Step 3: Measuring RX noise floor...")
            rx_noise_floor = self.app.sdr.rx()
            rx_noise_power = np.mean(np.abs(rx_noise_floor)**2)
            print(f"  RX noise floor power: {rx_noise_power:.8f}")
            
            # Analyze results
            print(f"\n📈 Analysis Results:")
            power_ratio = rx_with_tx_power / (rx_noise_power + 1e-12)
            power_difference_db = 10 * np.log10(power_ratio)
            
            print(f"  Power ratio: {power_ratio:.2f}")
            print(f"  Difference: {power_difference_db:.1f} dB")
            
            # Determine isolation status
            if power_difference_db > 20:
                print("  ⚠ HIGH RX POWER WITH TX - Strong loopback suspected!")
                isolation_status = "Poor isolation - likely loopback"
            elif power_difference_db > 10:
                print("  ⚠ MODERATE RX POWER WITH TX - Some coupling present")
                isolation_status = "Moderate isolation"
            elif power_difference_db > 3:
                print("  ✓ LOW RX POWER WITH TX - Good isolation")
                isolation_status = "Good isolation"
            else:
                print("  ✓ MINIMAL RX POWER WITH TX - Excellent isolation")
                isolation_status = "Excellent isolation"
            
            self.app.status_label.config(text=f"Isolation check: {isolation_status}")
            
        except Exception as e:
            print(f"❌ Isolation check failed: {e}")
            self.app.status_label.config(text=f"Isolation check failed: {e}")
        
        finally:
            # Restore TX state
            self.app.transmit_enabled = original_tx_state
            if hasattr(self, 'transmit_var'):
                self.transmit_var.set(self.app.transmit_enabled)
        
        print("="*50)

    def diagnose_rx_path(self):
        """Comprehensive RX path diagnostics"""
        print("\n" + "="*50)
        print("ANTSDR E200 RX Path Diagnostics")
        print("="*50)
        
        try:
            # Check basic RX configuration
            print(f"📋 Basic RX Configuration:")
            print(f"  RX buffer size: {self.app.sdr.rx_buffer_size}")
            print(f"  RX enabled channels: {self.app.sdr.rx_enabled_channels}")
            print(f"  RX gain: {self.app.sdr.rx_hardwaregain_chan0} dB")
            print(f"  RX LO frequency: {self.app.sdr.rx_lo / 1e9:.3f} GHz")
            print(f"  Sample rate: {self.app.sdr.sample_rate / 1e6:.1f} MHz")
            print(f"  RX RF bandwidth: {self.app.sdr.rx_rf_bandwidth / 1e6:.1f} MHz")
            print(f"  Gain control mode: {self.app.sdr.gain_control_mode_chan0}")
            
            # Test single RX capture
            print(f"\n🔍 Testing Single RX Capture:")
            test_attempts = 0
            max_attempts = 5
            
            while test_attempts < max_attempts:
                test_attempts += 1
                try:
                    print(f"  Attempt {test_attempts}: Calling sdr.rx()...")
                    rx_test = self.app.sdr.rx()
                    
                    if rx_test is None:
                        print(f"    ❌ Received None")
                        continue
                    elif len(rx_test) == 0:
                        print(f"    ❌ Received empty array")
                        continue
                    else:
                        print(f"    ✓ Success: {len(rx_test)} samples received")
                        print(f"    Data type: {rx_test.dtype}")
                        print(f"    Shape: {rx_test.shape}")
                        print(f"    Power: {np.mean(np.abs(rx_test)**2):.8f}")
                        print(f"    Max amplitude: {np.max(np.abs(rx_test)):.6f}")
                        
                        # Check for common issues
                        if np.all(rx_test == 0):
                            print(f"    ⚠ All samples are zero - RX path inactive")
                        elif np.all(np.real(rx_test) == np.real(rx_test)[0]) and np.all(np.imag(rx_test) == np.imag(rx_test)[0]):
                            print(f"    ⚠ All samples identical - possible DC offset only")
                        else:
                            print(f"    ✓ Data appears to have variation")
                        
                        break
                        
                except Exception as e:
                    print(f"    ❌ Exception: {e}")
                    if test_attempts >= max_attempts:
                        print(f"    ❌ Failed after {max_attempts} attempts")
                
                import time
                time.sleep(0.1)
            
            self.app.status_label.config(text="RX diagnostics completed")
            
        except Exception as e:
            print(f"❌ RX diagnostics failed: {e}")
            self.app.status_label.config(text=f"RX diagnostics failed: {e}")
            
        print("="*50)

    def read_device_attributes(self):
        """Read and display all available device attributes"""
        print("\n" + "="*50)
        print("ANTSDR E200 Device Attributes")
        print("="*50)
        
        try:
            # Check device information
            print(f"Device: {self.app.sdr._ctx.name}")
            print(f"Device description: {self.app.sdr._ctx.description}")
            
            # Read key operational parameters
            print(f"\n🔍 KEY OPERATIONAL PARAMETERS:")
            print("="*30)
            
            # Find AD9361 device for main RF parameters
            ad9361_device = None
            for device in self.app.sdr._ctx.devices:
                if 'ad9361' in device.name.lower():
                    ad9361_device = device
                    break
            
            if ad9361_device:
                print(f"📡 AD9361 RF Transceiver Status:")
                
                # Read ENSM mode (Enable State Machine Mode)
                try:
                    ensm_mode = ad9361_device.attrs['ensm_mode'].value
                    print(f"  ENSM Mode: {ensm_mode} (fdd=Full Duplex, tdd=Time Division)")
                except:
                    print(f"  ENSM Mode: <unreadable>")
                
                # Read LO frequencies from channels
                for channel in ad9361_device.channels:
                    if hasattr(channel, 'id'):
                        try:
                            if channel.id == 'altvoltage0':  # RX_LO
                                rx_lo_freq = int(channel.attrs['frequency'].value)
                                print(f"  RX LO Frequency: {rx_lo_freq/1e9:.6f} GHz")
                                setup_freq = self.app.center_freq / 1e9
                                diff_mhz = (rx_lo_freq - self.app.center_freq) / 1e6
                                status = "✓ MATCH" if abs(diff_mhz) < 1 else f"⚠ DIFF: {diff_mhz:+.1f} MHz"
                                print(f"    Setup: {setup_freq:.6f} GHz → {status}")
                                
                            elif channel.id == 'altvoltage1':  # TX_LO
                                tx_lo_freq = int(channel.attrs['frequency'].value)
                                print(f"  TX LO Frequency: {tx_lo_freq/1e9:.6f} GHz")
                                setup_freq = self.app.center_freq / 1e9
                                diff_mhz = (tx_lo_freq - self.app.center_freq) / 1e6
                                status = "✓ MATCH" if abs(diff_mhz) < 1 else f"⚠ DIFF: {diff_mhz:+.1f} MHz"
                                print(f"    Setup: {setup_freq:.6f} GHz → {status}")
                        except Exception as e:
                            print(f"    Error reading {channel.id}: {e}")
            
            self.app.status_label.config(text="Device attributes read successfully")
            
        except Exception as e:
            print(f"❌ Failed to read device attributes: {e}")
            self.app.status_label.config(text=f"Attribute read failed: {e}")
            
        print("="*50)

    def dump_all_attributes_to_file(self):
        """Dump all device attributes to file"""
        import datetime
        
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"antsdr_attributes_{timestamp}.txt"
        
        print(f"\n📋 Dumping device attributes to {filename}...")
        
        try:
            with open(filename, 'w') as f:
                f.write("="*80 + "\n")
                f.write("ANTSDR E200 - Device Attributes\n")
                f.write(f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("="*80 + "\n\n")
                
                # Device information
                f.write(f"Device: {self.app.sdr._ctx.name}\n")
                f.write(f"Description: {self.app.sdr._ctx.description}\n\n")
                
                # Basic configuration
                f.write("CURRENT CONFIGURATION:\n")
                f.write("-" * 40 + "\n")
                try:
                    f.write(f"Sample Rate: {self.app.sdr.sample_rate} Hz\n")
                    f.write(f"TX LO: {self.app.sdr.tx_lo} Hz\n")
                    f.write(f"RX LO: {self.app.sdr.rx_lo} Hz\n")
                    f.write(f"TX Gain: {self.app.sdr.tx_hardwaregain_chan0} dB\n")
                    f.write(f"RX Gain: {self.app.sdr.rx_hardwaregain_chan0} dB\n")
                    f.write(f"TX RF BW: {self.app.sdr.tx_rf_bandwidth} Hz\n")
                    f.write(f"RX RF BW: {self.app.sdr.rx_rf_bandwidth} Hz\n")
                    f.write(f"TX Enabled Channels: {self.app.sdr.tx_enabled_channels}\n")
                    f.write(f"RX Enabled Channels: {self.app.sdr.rx_enabled_channels}\n")
                except Exception as e:
                    f.write(f"Configuration read error: {e}\n")
            
            print(f"✅ Device attributes saved to {filename}")
            self.app.status_label.config(text=f"Attributes saved to {filename}")
            
        except Exception as e:
            print(f"❌ Failed to dump attributes: {e}")
            self.app.status_label.config(text=f"Attribute dump failed: {e}")

    def check_and_enable_scan_elements(self):
        """Check and enable scan elements for transmission"""
        print("\n" + "="*50)
        print("CHECKING AND ENABLING SCAN ELEMENTS")
        print("="*50)
        
        if hasattr(self.app, 'plutosdr_controller'):
            success = self.app.plutosdr_controller.check_and_enable_scan_elements()
            if success:
                self.app.status_label.config(text="✅ Scan elements enabled - TX active")
            else:
                self.app.status_label.config(text="⚠ Scan element setup incomplete")
        else:
            print("❌ PlutoSDR controller not available")
            self.app.status_label.config(text="❌ PlutoSDR controller missing")
        
        print("="*50)

    def ssh_device_inspection(self):
        """SSH device inspection"""
        print("\n" + "="*50)
        print("ANTSDR E200 SSH Device Inspection")
        print("="*50)
        
        if hasattr(self.app, 'plutosdr_controller'):
            self.app.plutosdr_controller.ssh_device_inspection()
        else:
            print("❌ PlutoSDR controller not available")
            self.app.status_label.config(text="❌ PlutoSDR controller missing")
        
        print("="*50)

    def init_frame_sync(self):
        """Initialize frame synchronizer"""
        try:
            if hasattr(self.app, 'init_frame_synchronizer'):
                print("🎯 Initializing frame synchronizer...")
                self.app.init_frame_synchronizer()
                self.sync_status_label.config(text="Sync Status: Initializing...", foreground="blue")
                self.app.status_label.config(text="Frame synchronizer initializing...")
            else:
                print("❌ Frame synchronizer not available")
                self.sync_status_label.config(text="Sync Status: Not Available", foreground="red")
                self.app.status_label.config(text="Frame synchronizer not available")
        except Exception as e:
            print(f"❌ Frame sync init error: {e}")
            self.sync_status_label.config(text=f"Sync Status: Error - {e}", foreground="red")
            self.app.status_label.config(text=f"Frame sync error: {e}")

    def recalibrate_sync(self):
        """Recalibrate frame synchronizer"""
        try:
            if hasattr(self.app, 'recalibrate_synchronizer'):
                print("🔄 Recalibrating frame synchronizer...")
                success = self.app.recalibrate_synchronizer()
                if success:
                    self.sync_status_label.config(text="Sync Status: Recalibrated", foreground="green")
                    self.app.status_label.config(text="Frame synchronizer recalibrated")
                else:
                    self.sync_status_label.config(text="Sync Status: Recalibration Failed", foreground="red")
                    self.app.status_label.config(text="Frame sync recalibration failed")
            else:
                print("❌ Frame synchronizer not available")
                self.sync_status_label.config(text="Sync Status: Not Available", foreground="red")
                self.app.status_label.config(text="Frame synchronizer not available")
        except Exception as e:
            print(f"❌ Frame sync recalibration error: {e}")
            self.sync_status_label.config(text=f"Sync Status: Error - {e}", foreground="red")
            self.app.status_label.config(text=f"Frame sync error: {e}")

    def show_sync_status(self):
        """Show detailed frame synchronizer status"""
        try:
            if hasattr(self.app, 'get_sync_status'):
                status = self.app.get_sync_status()
                if status:
                    print("🎯 Frame Synchronizer Status:")
                    print(f"   Quality: {status['quality']}")
                    print(f"   Correlation: {status['correlation_strength']:.4f}")
                    print(f"   Sync Delay: {status['sync_delay_samples']:.1f} samples")
                    print(f"   Calibrated: {status['calibrated']}")
                    
                    # Update GUI status
                    quality_color = "green" if status['quality'] == "Good" else "orange" if status['quality'] == "Fair" else "red"
                    self.sync_status_label.config(
                        text=f"Sync: {status['quality']} | Corr: {status['correlation_strength']:.3f} | Delay: {status['sync_delay_samples']:.1f}",
                        foreground=quality_color
                    )
                    self.app.status_label.config(text=f"Sync quality: {status['quality']}")
                else:
                    print("❌ No sync status available")
                    self.sync_status_label.config(text="Sync Status: No Data", foreground="red")
                    self.app.status_label.config(text="No sync status available")
            else:
                print("❌ Frame synchronizer not available")
                self.sync_status_label.config(text="Sync Status: Not Available", foreground="red")
                self.app.status_label.config(text="Frame synchronizer not available")
        except Exception as e:
            print(f"❌ Sync status error: {e}")
            self.sync_status_label.config(text=f"Sync Status: Error - {e}", foreground="red")
            self.app.status_label.config(text=f"Sync status error: {e}")

    def update_sync_status_display(self, status=None):
        """Update sync status display with current status"""
        try:
            if status is None and hasattr(self.app, 'get_sync_status'):
                status = self.app.get_sync_status()
            
            if status and hasattr(self, 'sync_status_label'):
                quality_color = "green" if status['quality'] == "Good" else "orange" if status['quality'] == "Fair" else "red"
                self.sync_status_label.config(
                    text=f"Sync: {status['quality']} | Corr: {status['correlation_strength']:.3f} | Delay: {status['sync_delay_samples']:.1f}",
                    foreground=quality_color
                )
            elif hasattr(self, 'sync_status_label'):
                self.sync_status_label.config(text="Sync Status: Not Available", foreground="red")
        except Exception as e:
            if hasattr(self, 'sync_status_label'):
                self.sync_status_label.config(text=f"Sync Status: Error", foreground="red")
