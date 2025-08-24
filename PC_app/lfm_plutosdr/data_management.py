import numpy as np
import time
import datetime
import os
import tkinter as tk
from tkinter import ttk, messagebox
from collections import deque

class DataManager:
    def __init__(self, app):
        self.app = app
        self.rx_data_buffer = deque(maxlen=1000)
        self.pulse_timing_buffer = deque(maxlen=100)
        self.capture_enabled = False
        self.capture_frames = 0
        self.max_capture_frames = 1000
        self.capture_filename = None
        self.capture_file_handle = None
        self.capture_metadata = {}
        self.captured_frames_data = []

    def enhanced_stream_sdr(self):
        """Enhanced SDR streaming with synchronized 30 FPS TX/RX cycles"""
        if self.app.debug_mode:
            print("Starting synchronized 30 FPS TX/RX streaming...")
        
        # Check if SDR is available
        if not hasattr(self.app, 'sdr') or self.app.sdr is None:
            print("❌ SDR not available - cannot start streaming")
            return
        
        # Initialize timing variables for synchronized operation
        rx_buffer_check_count = 0
        last_cycle_time = time.time()
        cycle_interval = 1.0 / 30.0  # 33.33 ms for 30 FPS
        
        while self.app.running:
            try:
                # Check SDR availability at each iteration
                if not hasattr(self.app, 'sdr') or self.app.sdr is None:
                    print("❌ SDR lost during streaming - stopping")
                    break
                
                # Precise 30 FPS timing control
                current_time = time.time()
                elapsed = current_time - last_cycle_time
                if elapsed < cycle_interval:
                    time.sleep(cycle_interval - elapsed)
                
                last_cycle_time = time.time()
                
                # Step 1: Cyclic TX transmission at original PRF (if enabled)
                if self.app.transmit_enabled and self.app.sdr is not None:
                    try:
                        # For cyclic mode testing, only initialize TX buffer once per session
                        if not hasattr(self.app, '_cyclic_tx_initialized') or not self.app._cyclic_tx_initialized:
                            try:
                                # Clear any existing TX buffer first
                                if hasattr(self.app.sdr, 'tx_destroy_buffer'):
                                    self.app.sdr.tx_destroy_buffer()
                            except:
                                pass  # Ignore if no buffer exists
                            
                            # Set cyclic mode BEFORE creating buffer for continuous transmission
                            if hasattr(self.app.sdr, 'tx_cyclic_buffer'):
                                self.app.sdr.tx_cyclic_buffer = True  # Cyclic mode for original PRF testing
                            
                            # TDD-aware transmission setup (if available)
                            if hasattr(self.app, 'tdd_enabled') and self.app.tdd_enabled and hasattr(self.app, 'tdd_controller') and self.app.tdd_controller:
                                try:
                                    # Configure TDD for cyclic operation
                                    if hasattr(self.app.tdd_controller, 'sync_soft'):
                                        self.app.tdd_controller.sync_soft = True
                                        time.sleep(0.0001)  # 100µs delay for sync pulse
                                        self.app.tdd_controller.sync_soft = False
                                        
                                    # Brief setup delay for TDD
                                    time.sleep(0.001)  # 1ms for TDD frame setup
                                    
                                except Exception as tdd_sync_error:
                                    print(f"⚠ TDD cyclic setup warning: {tdd_sync_error}")
                            
                            # Initialize cyclic TX buffer with original waveform
                            if (hasattr(self.app, 'signal_processor') and 
                                hasattr(self.app.signal_processor, 'tx_waveform') and 
                                self.app.signal_processor.tx_waveform is not None):
                                self.app.sdr.tx(self.app.signal_processor.tx_waveform)
                                self.app._cyclic_tx_initialized = True
                                if not hasattr(self.app, 'tx_frame_count'):
                                    self.app.tx_frame_count = 0
                                self.app.tx_frame_count += 1
                                
                                if self.app.debug_mode:  # Only print in debug mode
                                    print(f"📡 Cyclic TX initialized: {len(self.app.signal_processor.tx_waveform)} samples at original PRF")
                                    print(f"    Cyclic mode: {getattr(self.app.sdr, 'tx_cyclic_buffer', 'unknown')}")
                            else:
                                # Try to regenerate the waveform if missing
                                if hasattr(self.app, 'signal_processor'):
                                    try:
                                        self.app.signal_processor.generate_alternating_waveform()
                                        if self.app.signal_processor.tx_waveform is not None:
                                            print("✓ TX waveform regenerated successfully")
                                        else:
                                            print("⚠ TX waveform regeneration failed - still None")
                                    except Exception as gen_error:
                                        print(f"⚠ Failed to regenerate TX waveform: {gen_error}")
                                else:
                                    print("⚠ No signal processor available")
                                print("⚠ No TX waveform available for transmission")
                            
                        else:
                            # TX is running cyclically, just count frames for synchronization tracking
                            if not hasattr(self.app, 'tx_frame_count'):
                                self.app.tx_frame_count = 0
                            self.app.tx_frame_count += 1
                        
                        # Debug TX every second (much less frequent for cyclic mode, debug mode only)
                        if self.app.debug_mode and hasattr(self.app, 'tx_frame_count') and self.app.tx_frame_count % 30 == 1:  # Only in debug mode
                            tdd_status = "TDD" if hasattr(self.app, 'tdd_enabled') and self.app.tdd_enabled else "Standard"
                            print(f"📡 Cyclic TX Frame {self.app.tx_frame_count}: Running continuously ({tdd_status} mode)")
                        
                    except Exception as tx_error:
                        tx_frame_count = getattr(self.app, 'tx_frame_count', 0)
                        print(f"❌ Cyclic TX Error on frame {tx_frame_count}: {tx_error}")
                        # Reset cyclic initialization flag to retry
                        self.app._cyclic_tx_initialized = False
                
                # Step 2: Buffer configuration check (periodic, debug mode only)
                rx_buffer_check_count += 1
                if self.app.debug_mode and rx_buffer_check_count % 100 == 1 and self.app.sdr is not None:  # Check every 100 iterations, only in debug mode
                    rx_frame_count = getattr(self.app, 'rx_frame_count', 0)
                    print(f"\n🔍 RX Buffer Configuration Check (Frame {rx_frame_count}):")
                    try:
                        print(f"  RX buffer size: {self.app.sdr.rx_buffer_size}")
                        print(f"  RX enabled channels: {self.app.sdr.rx_enabled_channels}")
                        print(f"  RX gain: {self.app.sdr.rx_hardwaregain_chan0} dB")
                        print(f"  RX LO frequency: {self.app.sdr.rx_lo / 1e9:.3f} GHz")
                        print(f"  Sample rate: {self.app.sdr.sample_rate / 1e6:.1f} MHz")
                        print(f"  RX RF bandwidth: {self.app.sdr.rx_rf_bandwidth / 1e6:.1f} MHz")
                    except Exception as e:
                        print(f"  ⚠ Could not read RX config: {e}")
                
                # Step 3: Synchronized RX reception with buffer clearing and error recovery
                rx_samples = self._receive_rx_data()
                
                # Initialize detected_freq to avoid UnboundLocalError
                detected_freq = 0.0
                
                if rx_samples is not None:
                    # Store data with timestamp
                    timestamp = time.time()
                    self.rx_data_buffer.append({
                        'timestamp': timestamp,
                        'data': rx_samples.copy(),
                        'samples': len(rx_samples),
                        'pulse_type': self.app.current_pulse_type
                    })
                    
                    # Capture frame if capture is enabled
                    if self.capture_enabled:
                        self.capture_rx_frame(rx_samples, timestamp, self.app.current_pulse_type)
                    
                    # Analyze signal
                    magnitude = np.abs(rx_samples)
                    
                    # Simple frequency detection with bounds checking (threaded)
                    if len(rx_samples) > 0:
                        fft_size = min(256, len(rx_samples))
                        if fft_size > 0:
                            # Try to queue FFT processing in background
                            fft_data = rx_samples[:fft_size]
                            
                            def fft_callback(result):
                                """Callback for FFT processing result"""
                                try:
                                    power = result['fft_magnitude'] ** 2
                                    freqs = result['fft_freqs']
                                    
                                    if len(power) > 0:
                                        peak_idx = np.argmax(power)
                                        if peak_idx < len(freqs):
                                            detected_freq = freqs[peak_idx] / 1e6  # Convert to MHz
                                        else:
                                            detected_freq = 0.0
                                    else:
                                        detected_freq = 0.0
                                    
                                    # Store result for later use
                                    if hasattr(self.app, 'latest_detected_freq'):
                                        self.app.latest_detected_freq = detected_freq
                                    
                                except Exception as e:
                                    if self.app.debug_mode:
                                        print(f"⚠ FFT callback error: {e}")
                            
                            # Queue FFT processing if signal processor supports threading
                            if hasattr(self.app, 'signal_processor') and hasattr(self.app.signal_processor, 'queue_fft_processing'):
                                if not self.app.signal_processor.queue_fft_processing(fft_data, fft_callback, f"rx_frame_{self.app.rx_frame_count}"):
                                    # Fallback to synchronous processing if queue is full
                                    fft = np.fft.fftshift(np.fft.fft(fft_data))
                                    freqs = np.fft.fftshift(np.fft.fftfreq(fft_size, 1 / self.app.sample_rate))
                                    power = np.abs(fft) ** 2
                                    
                                    if len(power) > 0:
                                        peak_idx = np.argmax(power)
                                        if peak_idx < len(freqs):
                                            detected_freq = freqs[peak_idx] / 1e6
                                        else:
                                            detected_freq = 0.0
                                    else:
                                        detected_freq = 0.0
                            else:
                                # Fallback to synchronous processing
                                fft = np.fft.fftshift(np.fft.fft(fft_data))
                                freqs = np.fft.fftshift(np.fft.fftfreq(fft_size, 1 / self.app.sample_rate))
                                power = np.abs(fft) ** 2
                                
                                if len(power) > 0:
                                    peak_idx = np.argmax(power)
                                    if peak_idx < len(freqs):
                                        detected_freq = freqs[peak_idx] / 1e6
                                    else:
                                        detected_freq = 0.0
                                else:
                                    detected_freq = 0.0
                        else:
                            detected_freq = 0.0
                    else:
                        detected_freq = 0.0
                    
                    # Update plot data with threading optimization
                    if hasattr(self.app, 'update_plot_data'):
                        # Queue plot data preparation in background if available
                        if hasattr(self.app, 'signal_processor') and hasattr(self.app.signal_processor, 'queue_plot_processing'):
                            def plot_callback(plot_data):
                                """Callback for plot data processing"""
                                try:
                                    self.app.update_plot_data.update({
                                        'rx_samples': rx_samples,
                                        'detected_freq': getattr(self.app, 'latest_detected_freq', detected_freq),
                                        'pulse_type': self.app.current_pulse_type,
                                        'alternating_enabled': self.app.alternating_mode,
                                        'plot_data_time_domain': plot_data
                                    })
                                except Exception as e:
                                    if self.app.debug_mode:
                                        print(f"⚠ Plot callback error: {e}")
                            
                            # Queue time domain plot preparation
                            self.app.signal_processor.queue_plot_processing("time_domain", rx_samples, plot_callback)
                        
                        # Always update basic data immediately for real-time display
                        self.app.update_plot_data.update({
                            'rx_samples': rx_samples,
                            'detected_freq': getattr(self.app, 'latest_detected_freq', detected_freq),
                            'pulse_type': self.app.current_pulse_type,
                            'alternating_enabled': self.app.alternating_mode
                        })
                    
                    # Handle alternating pulse mode
                    if self.app.alternating_mode:
                        self.app.pulse_count += 1
                        if self.app.pulse_count % 2 == 0:
                            self.app.current_pulse_type = "Long"
                        else:
                            self.app.current_pulse_type = "Short"
                        
                        # Update signal parameters
                        self.app.update_signal_parameters()
                    else:
                        # Debug: confirm alternating mode is disabled
                        if self.app.debug_mode and hasattr(self.app, 'rx_frame_count') and self.app.rx_frame_count % 100 == 0:
                            print(f"✅ Alternating mode DISABLED - keeping pulse type: {self.app.current_pulse_type}")
                
            except Exception as e:
                if self.app.running:
                    print(f"Reception error: {e}")
                    print(f"Error type: {type(e)}")
                    # Try to diagnose the error
                    try:
                        print(f"SDR status check:")
                        print(f"  RX enabled: {hasattr(self.app.sdr, 'rx_enabled_channels') and len(self.app.sdr.rx_enabled_channels) > 0}")
                        print(f"  Context available: {self.app.sdr._ctx is not None}")
                    except:
                        print("  Could not check SDR status")
                time.sleep(0.1)
                
        print("Enhanced SDR streaming stopped")

    def _receive_rx_data(self):
        """Receive RX data with error handling, retries, and frame synchronization"""
        try:
            # Check if SDR is available
            if not hasattr(self.app, 'sdr') or self.app.sdr is None:
                print(f"❌ SDR not available for RX Frame {getattr(self.app, 'rx_frame_count', 0)}")
                return None
            
            # Clear RX buffer just to be safe (flush any old data)
            for i in range(0, 3):  # Clear 3 times for safety
                try:
                    raw_data = self.app.sdr.rx()
                except:
                    break  # If no data available, break
            
            # Receive fresh samples after buffer clear with timeout protection
            rx_start_time = time.time()
            rx_timeout = 1.0  # 1 second timeout for RX operation
            
            rx_samples = None
            while time.time() - rx_start_time < rx_timeout:
                try:
                    # Double-check SDR availability before each attempt
                    if self.app.sdr is None:
                        print(f"❌ SDR became None during RX operation")
                        return None
                    
                    rx_samples = self.app.sdr.rx()
                    break  # Success, exit retry loop
                except OSError as os_error:
                    if "host unreachable" in str(os_error).lower() or "timeout" in str(os_error).lower():
                        rx_frame_count = getattr(self.app, 'rx_frame_count', 0)
                        print(f"⚠ Network timeout on frame {rx_frame_count}, retrying...")
                        time.sleep(0.1)  # Brief delay before retry
                        continue
                    else:
                        raise  # Re-raise other OS errors
                except Exception as rx_retry_error:
                    print(f"⚠ RX retry error: {rx_retry_error}")
                    time.sleep(0.05)  # Brief delay before retry
                    continue
            
            # Check if we got data within timeout
            if rx_samples is None:
                rx_frame_count = getattr(self.app, 'rx_frame_count', 0)
                print(f"❌ RX Frame {rx_frame_count}: Timeout after {rx_timeout}s")
                
                # Try to recover the connection
                if rx_frame_count % 10 == 0:  # Every 10 failed frames
                    print("🔄 Attempting connection recovery...")
                    try:
                        # Force re-initialization of RX path
                        if self.app.sdr is not None:
                            self.app.sdr.rx_enabled_channels = [0]
                            time.sleep(0.2)
                        else:
                            print("   Cannot recover - SDR is None")
                    except Exception as recovery_error:
                        print(f"   Recovery attempt failed: {recovery_error}")
                return None
            
            # Initialize frame count if not exists
            if not hasattr(self.app, 'rx_frame_count'):
                self.app.rx_frame_count = 0
            self.app.rx_frame_count += 1
            
            # Immediate data validation
            if rx_samples is None:
                print(f"❌ RX Frame {self.app.rx_frame_count}: Received None data")
                return None
            elif len(rx_samples) == 0:
                print(f"❌ RX Frame {self.app.rx_frame_count}: Received empty array")
                return None
            elif not isinstance(rx_samples, np.ndarray):
                print(f"❌ RX Frame {self.app.rx_frame_count}: Unexpected data type: {type(rx_samples)}")
                return None
            
            # Apply frame synchronization if available
            if hasattr(self.app, 'frame_synchronizer') and self.app.frame_synchronizer is not None:
                try:
                    # Sync RX data with TX reference
                    synchronized_rx = self.app.frame_synchronizer.sync_rx_data(rx_samples)
                    
                    # Monitor synchronization quality using the original data
                    sync_status = self.app.frame_synchronizer.monitor_sync_quality(rx_samples)
                    
                    if synchronized_rx is not None:
                        # Validate synchronized data shape and dimensions
                        if synchronized_rx.ndim > 1:
                            # If we get a 2D array (frames), flatten it for processing
                            synchronized_rx = synchronized_rx.flatten()
                        
                        # Ensure we have valid data
                        if len(synchronized_rx) > 0:
                            rx_samples = synchronized_rx
                        else:
                            print(f"⚠ Frame sync returned empty data on frame {self.app.rx_frame_count}")
                        
                        # Debug: Print sync status periodically
                        if self.app.debug_mode and self.app.rx_frame_count % 30 == 1 and sync_status:
                            print(f"🎯 Frame Sync Status {self.app.rx_frame_count}:")
                            print(f"    Sync Quality: {sync_status['correlation_strength']:.4f}")
                            print(f"    Sync Delay: {sync_status['sync_delay_samples']:.1f} samples")
                            print(f"    Quality: {sync_status['quality']}")
                    
                except Exception as sync_error:
                    print(f"⚠ Frame sync error on frame {self.app.rx_frame_count}: {sync_error}")
                    # Continue with unsynchronized data if sync fails
            
            # Debug: Print synchronized TX/RX status every second (debug mode only)
            if self.app.debug_mode and self.app.rx_frame_count % 30 == 1:  # Every 30 frames (1 second at 30 FPS), only in debug mode
                print(f"📊 Synchronized Frame {self.app.rx_frame_count}:")
                print(f"    RX Samples: {len(rx_samples)}")
                print(f"    RX Power: {np.mean(np.abs(rx_samples)**2):.8f}")
                print(f"    RX Max: {np.max(np.abs(rx_samples)):.6f}")
                print(f"    TX/RX Sync: TX={self.app.tx_frame_count}, RX={self.app.rx_frame_count}")
                print(f"    Alignment: {'SYNCHRONIZED' if self.app.tx_frame_count == self.app.rx_frame_count else 'DRIFT DETECTED'}")
            
            return rx_samples
            
        except Exception as rx_error:
            print(f"❌ RX Exception on frame {self.app.rx_frame_count}: {rx_error}")
            print(f"   Error type: {type(rx_error)}")
            
            # Enhanced error handling for specific error types
            if "host unreachable" in str(rx_error).lower():
                print("   🔄 Network connectivity issue detected")
                # Implement exponential backoff for network errors
                backoff_time = min(0.5, 0.01 * (self.app.rx_frame_count % 50))  # Up to 500ms backoff
                time.sleep(backoff_time)
            elif "timeout" in str(rx_error).lower():
                print("   ⏱ Timeout issue detected")
                time.sleep(0.1)  # Brief delay for timeout recovery
            else:
                print("   ⚠ Unknown error, brief delay")
                time.sleep(0.05)
            return None

    def analyze_received_data(self):
        """Analyze the most recent received data using threading optimization"""
        if not self.rx_data_buffer:
            return None, None, None
            
        # Get most recent data
        latest_data = self.rx_data_buffer[-1]['data']
        
        # Use threaded signal processor if available
        if hasattr(self.app, 'signal_processor') and hasattr(self.app.signal_processor, 'processing_thread_pool'):
            try:
                # Submit analysis tasks to thread pool
                future_magnitude = self.app.signal_processor.processing_thread_pool.submit(
                    self._calculate_magnitude_threaded, latest_data
                )
                future_phase = self.app.signal_processor.processing_thread_pool.submit(
                    self._calculate_phase_threaded, latest_data
                )
                future_peaks = self.app.signal_processor.processing_thread_pool.submit(
                    self._detect_peaks_threaded, latest_data
                )
                
                # Get results with timeout
                magnitude = future_magnitude.result(timeout=1.0)
                phase = future_phase.result(timeout=1.0)
                peaks = future_peaks.result(timeout=1.0)
                
                return magnitude, phase, peaks
                
            except Exception as e:
                if self.app.debug_mode:
                    print(f"⚠ Threaded analysis failed, using fallback: {e}")
        
        # Fallback to synchronous processing
        magnitude = np.abs(latest_data)
        phase = np.angle(latest_data)
        
        # Simple peak detection for pulse analysis
        threshold = np.mean(magnitude) + 3 * np.std(magnitude)
        peaks = magnitude > threshold
        
        return magnitude, phase, peaks
    
    def _calculate_magnitude_threaded(self, data):
        """Calculate magnitude in separate thread"""
        return np.abs(data)
    
    def _calculate_phase_threaded(self, data):
        """Calculate phase in separate thread"""
        return np.angle(data)
    
    def _detect_peaks_threaded(self, data):
        """Detect peaks in separate thread"""
        magnitude = np.abs(data)
        threshold = np.mean(magnitude) + 3 * np.std(magnitude)
        return magnitude > threshold

    def save_rx_data(self):
        """Save current RX data to file for analysis"""
        try:
            if not self.rx_data_buffer or len(self.rx_data_buffer) == 0:
                messagebox.showwarning("No Data", "No RX data available to save")
                return
                
            # Get the most recent data
            latest_data = self.rx_data_buffer[-1]
            rx_samples = latest_data['data']
            timestamp = latest_data['timestamp']
            
            # Create filename with timestamp
            dt = datetime.datetime.fromtimestamp(timestamp)
            filename = f"rx_data_{dt.strftime('%Y%m%d_%H%M%S')}.npz"
            
            # Save data with metadata
            np.savez(filename,
                    rx_samples=rx_samples,
                    timestamp=timestamp,
                    sample_rate=self.app.sample_rate,
                    center_freq=self.app.center_freq,
                    rx_gain=self.app.rx_gain,
                    pulse_type=latest_data['pulse_type'],
                    samples_count=len(rx_samples))
            
            # Also save as CSV for easy analysis
            csv_filename = f"rx_data_{dt.strftime('%Y%m%d_%H%M%S')}.csv"
            rx_data_export = np.column_stack([
                np.arange(len(rx_samples)),
                np.real(rx_samples),
                np.imag(rx_samples),
                np.abs(rx_samples),
                np.angle(rx_samples)
            ])
            
            np.savetxt(csv_filename, rx_data_export, 
                      delimiter=',',
                      header='Sample_Index,Real,Imaginary,Magnitude,Phase',
                      comments='')
            
            message = f"RX data saved:\n- {filename} (NumPy format)\n- {csv_filename} (CSV format)\n\nSamples: {len(rx_samples)}"
            messagebox.showinfo("Data Saved", message)
            if hasattr(self.app, 'status_label'):
                self.app.status_label.config(text=f"RX data saved: {len(rx_samples)} samples")
            print(f"✓ RX data saved: {len(rx_samples)} samples to {filename}")
            
        except Exception as e:
            messagebox.showerror("Save Error", f"Failed to save RX data: {str(e)}")
            print(f"❌ Failed to save RX data: {e}")

    def start_capture(self):
        """Start capturing RX data to file frame by frame"""
        try:
            if self.capture_enabled:
                messagebox.showwarning("Capture Active", "Data capture is already running")
                return
            
            # Get capture parameters from user
            capture_dialog = tk.Toplevel(self.app.root)
            capture_dialog.title("Configure Data Capture")
            capture_dialog.geometry("400x300")
            capture_dialog.transient(self.app.root)
            capture_dialog.grab_set()
            
            # Center the dialog
            capture_dialog.update_idletasks()
            x = (capture_dialog.winfo_screenwidth() // 2) - (400 // 2)
            y = (capture_dialog.winfo_screenheight() // 2) - (300 // 2)
            capture_dialog.geometry(f"400x300+{x}+{y}")
            
            # Implementation continues with dialog creation...
            self._create_capture_dialog(capture_dialog)
            
        except Exception as e:
            messagebox.showerror("Dialog Error", f"Failed to create capture dialog: {str(e)}")
            print(f"❌ Failed to create capture dialog: {e}")

    def _create_capture_dialog(self, capture_dialog):
        """Create the capture configuration dialog"""
        # Capture configuration frame
        config_frame = ttk.LabelFrame(capture_dialog, text="Capture Configuration")
        config_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Max frames input
        ttk.Label(config_frame, text="Max Frames to Capture:").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        frames_var = tk.StringVar(value=str(self.max_capture_frames))
        frames_entry = ttk.Entry(config_frame, textvariable=frames_var, width=15)
        frames_entry.grid(row=0, column=1, padx=5, pady=5, sticky="w")
        
        # Filename prefix input
        ttk.Label(config_frame, text="Filename Prefix:").grid(row=1, column=0, sticky="w", padx=5, pady=5)
        prefix_var = tk.StringVar(value="radar_capture")
        prefix_entry = ttk.Entry(config_frame, textvariable=prefix_var, width=20)
        prefix_entry.grid(row=1, column=1, padx=5, pady=5, sticky="w")
        
        # File format selection
        ttk.Label(config_frame, text="File Format:").grid(row=2, column=0, sticky="w", padx=5, pady=5)
        format_var = tk.StringVar(value="NPZ")
        format_combo = ttk.Combobox(config_frame, textvariable=format_var, 
                                  values=["NPZ", "CSV", "Both"], state="readonly", width=15)
        format_combo.grid(row=2, column=1, padx=5, pady=5, sticky="w")
        
        # Include metadata checkbox
        metadata_var = tk.BooleanVar(value=True)
        metadata_check = ttk.Checkbutton(config_frame, text="Include metadata in files", 
                                       variable=metadata_var)
        metadata_check.grid(row=3, column=0, columnspan=2, sticky="w", padx=5, pady=5)
        
        # Status label
        status_label = ttk.Label(config_frame, text="Ready to start capture", foreground="blue")
        status_label.grid(row=4, column=0, columnspan=2, padx=5, pady=10)
        
        # Button frame
        button_frame = ttk.Frame(config_frame)
        button_frame.grid(row=5, column=0, columnspan=2, pady=10)
        
        def start_capture_action():
            self._start_capture_action(frames_var, prefix_var, format_var, metadata_var, status_label, capture_dialog)
        
        def cancel_action():
            capture_dialog.destroy()
        
        # Buttons
        ttk.Button(button_frame, text="Start Capture", command=start_capture_action).pack(side="left", padx=5)
        ttk.Button(button_frame, text="Cancel", command=cancel_action).pack(side="left", padx=5)

    def _start_capture_action(self, frames_var, prefix_var, format_var, metadata_var, status_label, capture_dialog):
        """Handle the start capture action"""
        try:
            max_frames = int(frames_var.get())
            if max_frames <= 0:
                messagebox.showerror("Invalid Input", "Max frames must be positive")
                return
            
            self.max_capture_frames = max_frames
            self.capture_frames = 0
            
            # Generate filename with timestamp
            timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
            base_filename = f"{prefix_var.get()}_{timestamp}"
            
            # Set capture parameters
            self.capture_filename = base_filename
            self.capture_format = format_var.get()
            self.capture_include_metadata = metadata_var.get()
            
            # Create metadata
            self.capture_metadata = {
                'sample_rate': self.app.sample_rate,
                'center_freq': self.app.center_freq,
                'bandwidth': self.app.bandwidth,
                'tx_gain': self.app.tx_gain,
                'rx_gain': self.app.rx_gain,
                'start_time': time.time(),
                'pulse_configs': self.app.pulse_configs,
                'max_range': self.app.max_range,
                'range_resolution': self.app.range_resolution,
                'alternating_mode': self.app.alternating_mode,
                'current_pulse_type': self.app.current_pulse_type
            }
            
            # Initialize capture files if needed
            if self.capture_format in ["NPZ", "Both"]:
                # For NPZ, we'll collect all frames and save at the end
                self.captured_frames_data = []
            
            if self.capture_format in ["CSV", "Both"]:
                # For CSV, we'll write frame by frame
                csv_filename = f"{base_filename}.csv"
                self.capture_file_handle = open(csv_filename, 'w')
                # Write header
                self.capture_file_handle.write("Frame,Sample_Index,Real,Imaginary,Magnitude,Phase,Timestamp,Pulse_Type\n")
            
            # Enable capture
            self.capture_enabled = True
            
            # Update UI
            status_label.config(text=f"Capture started: 0/{max_frames} frames", foreground="green")
            if hasattr(self.app, 'status_label'):
                self.app.status_label.config(text=f"Data capture started: 0/{max_frames} frames")
            
            # Update button states in main window
            if hasattr(self.app, 'start_capture_btn'):
                self.app.start_capture_btn.config(state="disabled")
            if hasattr(self.app, 'stop_capture_btn'):
                self.app.stop_capture_btn.config(state="normal")
            
            messagebox.showinfo("Capture Started", 
                              f"Data capture started!\nCapturing up to {max_frames} frames\nBase filename: {base_filename}")
            capture_dialog.destroy()
            
            print(f"📡 Data capture started:")
            print(f"  Max frames: {max_frames}")
            print(f"  Filename: {base_filename}")
            print(f"  Format: {format_var.get()}")
            print(f"  Include metadata: {metadata_var.get()}")
            
        except Exception as e:
            messagebox.showerror("Capture Error", f"Failed to start capture: {str(e)}")
            print(f"❌ Failed to start capture: {e}")

    def stop_capture(self):
        """Stop capturing RX data and save files"""
        try:
            if not self.capture_enabled:
                messagebox.showwarning("No Capture", "No data capture is currently running")
                return
            
            self.capture_enabled = False
            
            # Close CSV file if open
            if self.capture_file_handle:
                self.capture_file_handle.close()
                self.capture_file_handle = None
            
            # Save NPZ file if we have collected data
            if hasattr(self, 'captured_frames_data') and self.captured_frames_data:
                if self.capture_format in ["NPZ", "Both"]:
                    npz_filename = f"{self.capture_filename}.npz"
                    
                    # Prepare data for saving
                    frames_data = []
                    frames_timestamps = []
                    frames_pulse_types = []
                    
                    for frame_info in self.captured_frames_data:
                        frames_data.append(frame_info['data'])
                        frames_timestamps.append(frame_info['timestamp'])
                        frames_pulse_types.append(frame_info['pulse_type'])
                    
                    # Save as NPZ with all metadata
                    save_dict = {
                        'frames_data': np.array(frames_data, dtype=object),
                        'frames_timestamps': np.array(frames_timestamps),
                        'frames_pulse_types': np.array(frames_pulse_types),
                        'total_frames': len(frames_data),
                        **self.capture_metadata
                    }
                    
                    np.savez_compressed(npz_filename, **save_dict)
                    print(f"✓ NPZ file saved: {npz_filename}")
            
            # Update UI
            if hasattr(self.app, 'status_label'):
                self.app.status_label.config(text=f"Data capture completed: {self.capture_frames} frames")
            
            if hasattr(self.app, 'start_capture_btn'):
                self.app.start_capture_btn.config(state="normal")
            if hasattr(self.app, 'stop_capture_btn'):
                self.app.stop_capture_btn.config(state="disabled")
            
            # Show completion message
            message = f"Data capture completed!\n\nCaptured frames: {self.capture_frames}\nBase filename: {self.capture_filename}"
            if self.capture_format in ["NPZ", "Both"]:
                message += f"\n- NPZ file: {self.capture_filename}.npz"
            if self.capture_format in ["CSV", "Both"]:
                message += f"\n- CSV file: {self.capture_filename}.csv"
            
            messagebox.showinfo("Capture Completed", message)
            
            print(f"📡 Data capture completed:")
            print(f"  Total frames captured: {self.capture_frames}")
            print(f"  Base filename: {self.capture_filename}")
            
        except Exception as e:
            messagebox.showerror("Stop Capture Error", f"Failed to stop capture: {str(e)}")
            print(f"❌ Failed to stop capture: {e}")
    
    def capture_rx_frame(self, rx_samples, frame_timestamp, pulse_type):
        """Capture a single RX frame to file(s) - called from streaming thread"""
        try:
            if not self.capture_enabled:
                return
            
            # Check if we've reached the maximum frames
            if self.capture_frames >= self.max_capture_frames:
                print(f"📡 Maximum capture frames ({self.max_capture_frames}) reached, stopping capture")
                # Schedule stop capture in main thread
                self.app.root.after(0, self.stop_capture)
                return
            
            self.capture_frames += 1
            
            # Save to CSV if enabled
            if self.capture_format in ["CSV", "Both"] and self.capture_file_handle:
                for i, sample in enumerate(rx_samples):
                    real_part = np.real(sample)
                    imag_part = np.imag(sample)
                    magnitude = np.abs(sample)
                    phase = np.angle(sample)
                    
                    self.capture_file_handle.write(
                        f"{self.capture_frames},{i},{real_part},{imag_part},{magnitude},{phase},{frame_timestamp},{pulse_type}\n"
                    )
                self.capture_file_handle.flush()  # Ensure data is written
            
            # Collect data for NPZ if enabled
            if self.capture_format in ["NPZ", "Both"]:
                frame_info = {
                    'data': rx_samples.copy(),
                    'timestamp': frame_timestamp,
                    'pulse_type': pulse_type,
                    'frame_number': self.capture_frames
                }
                self.captured_frames_data.append(frame_info)
            
            # Update status periodically (every 10 frames)
            if self.capture_frames % 10 == 0:
                status_text = f"Capturing: {self.capture_frames}/{self.max_capture_frames} frames"
                if hasattr(self.app, 'status_label'):
                    self.app.root.after(0, lambda: self.app.status_label.config(text=status_text))
                    
                if self.app.debug_mode:  # Only print in debug mode
                    print(f"📡 Captured frame {self.capture_frames}/{self.max_capture_frames}")
            
        except Exception as e:
            print(f"❌ Error capturing frame {self.capture_frames}: {e}")
            # Don't stop capture for individual frame errors, but log them

    def calculate_range_from_samples(self, sample_indices):
        """Calculate range in meters from sample indices"""
        # Two-way travel time for radar
        travel_time = sample_indices / self.app.sample_rate
        range_meters = travel_time * 3e8 / 2  # c = 3e8 m/s, divide by 2 for one-way
        return range_meters

    def update_plots(self):
        """Enhanced plot update focusing on RX data visualization with range alignment"""
        if not self.app.running or not hasattr(self.app, 'canvas'):
            return

        try:
            # Get current RX data
            rx_samples = getattr(self.app, 'update_plot_data', {}).get('rx_samples', np.zeros(100, dtype=complex))
            
            if len(rx_samples) == 0:
                return
                
            # Calculate key RX metrics
            rx_magnitude = np.abs(rx_samples)
            rx_power_linear = rx_magnitude ** 2
            rx_power_db = 10 * np.log10(rx_power_linear + 1e-10)  # Avoid log(0)
            rx_envelope = rx_magnitude
            rx_mean_power = np.mean(rx_power_linear)
            rx_peak_power = np.max(rx_power_linear)
            rx_snr_estimate = 10 * np.log10(rx_peak_power / (rx_mean_power + 1e-10))
            
            # Limit display samples for better performance with bounds checking
            display_samples = min(8000, len(rx_samples)) if len(rx_samples) > 0 else 0
            
            if display_samples > 0:
                rx_display = rx_samples[:display_samples]
            else:
                rx_display = np.array([])  # Empty array if no valid samples
            
            # Calculate time and range arrays
            sample_indices = np.arange(display_samples)
            t_rx_us = sample_indices / self.app.sample_rate * 1e6  # microseconds
            range_meters = self.calculate_range_from_samples(sample_indices)
            range_km = range_meters / 1000.0
            
            # Filter data for 10km max range
            valid_range_mask = range_meters <= 10000
            range_meters_valid = range_meters[valid_range_mask]
            range_km_valid = range_km[valid_range_mask]
            rx_display_valid = rx_display[valid_range_mask]
            t_rx_us_valid = t_rx_us[valid_range_mask]
            
            # Update Plot 1: TX Signal
            self.update_tx_plot(display_samples)
            
            # Update Plot 2: RX Range Display
            self.update_rx_range_plot(range_km_valid, rx_display_valid)
            
            # Update Plot 3: RX I/Q Data
            self.update_rx_iq_plot(range_meters_valid, rx_display_valid)
            
            # Update Plot 4: Spectrum Analysis
            self.update_spectrum_plot(rx_display, rx_mean_power, rx_peak_power, rx_snr_estimate)
            
            # Update status
            if hasattr(self.app, 'status_text'):
                status_msg = f"RX: {len(rx_samples)} samples, Power: {rx_mean_power:.2e}, SNR: {rx_snr_estimate:.1f} dB"
                self.app.status_text.set_text(status_msg)
            
            # Draw the plots
            if hasattr(self.app, 'canvas'):
                self.app.canvas.draw_idle()
                
        except Exception as e:
            if self.app.debug_mode:
                print(f"❌ Plot update error: {e}")

    def update_tx_plot(self, display_samples):
        """Update TX signal plot"""
        try:
            if hasattr(self.app, 'signal_processor') and self.app.signal_processor and hasattr(self.app.signal_processor, 'tx_waveform'):
                current_tx_signal = self.app.signal_processor.tx_waveform
                if current_tx_signal is not None and len(current_tx_signal) > 0:
                    current_t = np.arange(len(current_tx_signal)) / self.app.sample_rate
                    
                    # Ensure TX signal and time arrays are the same length
                    plot_length = min(len(current_tx_signal), len(current_t), display_samples)
                    
                    # Create properly sized arrays for plotting
                    tx_signal_plot = current_tx_signal[:plot_length]
                    t_tx_plot = current_t[:plot_length]
                    
                    # Convert time to microseconds for proper x-axis scaling
                    t_tx_us = t_tx_plot * 1e6  # Convert to microseconds
                    
                    # Handle alternating mode differently
                    if self.app.alternating_mode:
                        # In alternating mode, show both pulse types
                        # The waveform structure is [Short, Long, Short, Long, ...]
                        short_config = self.app.pulse_configs["Short"]
                        long_config = self.app.pulse_configs["Long"]
                        
                        short_samples = short_config["samples_pri"]
                        long_samples = long_config["samples_pri"]
                        pattern_length = short_samples + long_samples
                        
                        # Show one complete pattern (Short + Long)
                        if len(tx_signal_plot) >= pattern_length:
                            plot_end_samples = pattern_length
                            plot_mask = np.arange(len(t_tx_us)) < plot_end_samples
                            
                            # Calculate time range for one complete pattern
                            plot_end_us = pattern_length / self.app.sample_rate * 1e6
                            
                            # Annotate the pattern
                            plot_title = f"TX Alternating Pattern - Short ({short_config['chirp_duration']*1e6:.1f}µs) + Long ({long_config['chirp_duration']*1e6:.1f}µs)"
                        else:
                            # Show available data
                            plot_mask = np.ones(len(t_tx_us), dtype=bool)
                            plot_end_us = np.max(t_tx_us)
                            plot_title = f"TX Alternating Signal - Current: {self.app.current_pulse_type}"
                    else:
                        # Single pulse mode - use original logic
                        current_config = self.app.pulse_configs[self.app.current_pulse_type]
                        actual_pulse_width_us = current_config["chirp_duration"] * 1e6
                        pulse_samples = current_config["samples_pulse"]
                        
                        # Account for pulse delay
                        pulse_delay_us = getattr(self.app, 'pulse_start_delay', 50e-6) * 1e6
                        pulse_start_us = pulse_delay_us
                        pulse_end_us = pulse_start_us + actual_pulse_width_us
                        
                        # Calculate plot range based on pulse type
                        if self.app.current_pulse_type == "Long":
                            # For long pulses (2 µs), show more context
                            min_plot_width_us = max(actual_pulse_width_us * 2.0, 10.0)  # At least 10 µs view
                            plot_start_us = max(0, pulse_start_us - actual_pulse_width_us * 0.2)
                            plot_end_us = pulse_end_us + actual_pulse_width_us * 0.2
                        else:
                            # Original logic for short pulses
                            min_plot_width_us = actual_pulse_width_us * 3.0
                            plot_start_us = max(0, pulse_start_us - actual_pulse_width_us * 0.5)
                            plot_end_us = pulse_end_us + actual_pulse_width_us * 0.5
                        
                        plot_width_us = plot_end_us - plot_start_us
                        
                        # Ensure minimum plot width for visibility
                        if plot_width_us < min_plot_width_us:
                            plot_center_us = (plot_start_us + plot_end_us) / 2
                            plot_start_us = plot_center_us - min_plot_width_us / 2
                            plot_end_us = plot_center_us + min_plot_width_us / 2
                        
                        # Find samples within the plot range
                        plot_mask = (t_tx_us >= plot_start_us) & (t_tx_us <= plot_end_us)
                        plot_title = f"TX Pulse - {self.app.current_pulse_type} (Pulse: {actual_pulse_width_us:.2f} µs @ {pulse_start_us:.1f} µs, {pulse_samples} samples)"
                    
                    # Apply the plot mask and update the plots
                    if np.any(plot_mask) and np.sum(plot_mask) > 5:
                        # Plot the pulse portion with enhanced visibility
                        t_tx_pulse = t_tx_us[plot_mask]
                        tx_signal_pulse = tx_signal_plot[plot_mask]
                        
                        # Update TX plots with pulse-focused data
                        if hasattr(self.app, 'line_tx_real'):
                            self.app.line_tx_real.set_data(t_tx_pulse, np.real(tx_signal_pulse))
                        if hasattr(self.app, 'line_tx_imag'):
                            self.app.line_tx_imag.set_data(t_tx_pulse, np.imag(tx_signal_pulse))
                        
                        # Set x-axis limits to focus on pulse area
                        if hasattr(self.app, 'ax1'):
                            self.app.ax1.set_xlim(plot_start_us, plot_end_us)
                            
                            # Enhanced y-axis scaling for better visibility
                            if len(tx_signal_pulse) > 0:
                                max_amplitude = np.max(np.abs(tx_signal_pulse))
                                if max_amplitude > 0:
                                    y_margin = max_amplitude * 0.1
                                    self.app.ax1.set_ylim(-max_amplitude - y_margin, max_amplitude + y_margin)
                            
                            plot_title = f"TX Pulse - {self.app.current_pulse_type} (Pulse: {actual_pulse_width_us:.2f} µs @ {pulse_start_us:.1f} µs, {pulse_samples} samples)"
                            self.app.ax1.set_title(plot_title)
                            
                            # Hide range markers for pulse view
                            if hasattr(self.app, 'range_markers'):
                                for marker in self.app.range_markers:
                                    marker.set_visible(False)
                    else:
                        # Fallback: show broader time range if pulse detection fails
                        if self.app.current_pulse_type == "Long":
                            fallback_time_us = 60.0  # Show first 60 µs for long pulses
                        else:
                            fallback_time_us = 10.0  # Show first 10 µs for short pulses
                            
                        fallback_mask = t_tx_us <= fallback_time_us
                        
                        if np.any(fallback_mask):
                            t_tx_fallback = t_tx_us[fallback_mask]
                            tx_signal_fallback = tx_signal_plot[fallback_mask]
                            
                            if hasattr(self.app, 'line_tx_real'):
                                self.app.line_tx_real.set_data(t_tx_fallback, np.real(tx_signal_fallback))
                            if hasattr(self.app, 'line_tx_imag'):
                                self.app.line_tx_imag.set_data(t_tx_fallback, np.imag(tx_signal_fallback))
                            
                            if hasattr(self.app, 'ax1'):
                                self.app.ax1.set_xlim(0, fallback_time_us)
                                
                                # Enhanced y-axis scaling
                                if len(tx_signal_fallback) > 0:
                                    max_amplitude = np.max(np.abs(tx_signal_fallback))
                                    if max_amplitude > 0:
                                        y_margin = max_amplitude * 0.1
                                        self.app.ax1.set_ylim(-max_amplitude - y_margin, max_amplitude + y_margin)
                                
                                plot_title = f"TX Signal - {self.app.current_pulse_type} (Fallback view: {fallback_time_us:.1f} µs, {len(tx_signal_fallback)} samples)"
                                self.app.ax1.set_title(plot_title)
                        
                        if self.app.debug_mode:
                            print(f"⚠ TX plot fallback used for {self.app.current_pulse_type} pulse")
                
        except Exception as e:
            if self.app.debug_mode:
                print(f"❌ TX plot update error: {e}")

    def update_rx_range_plot(self, range_km_valid, rx_display_valid):
        """Update RX range display plot"""
        try:
            if len(range_km_valid) > 0 and len(rx_display_valid) > 0:
                rx_magnitude = np.abs(rx_display_valid)
                
                # Update RX range magnitude plot
                if hasattr(self.app, 'line_rx_range_mag'):
                    self.app.line_rx_range_mag.set_data(range_km_valid, rx_magnitude)
                
                # Calculate FFT for range display
                if len(rx_display_valid) > 1:
                    fft_data = np.fft.fftshift(np.fft.fft(rx_display_valid))
                    fft_magnitude_db = 20 * np.log10(np.abs(fft_data) + 1e-10)
                    
                    # Create frequency axis and convert to range
                    freqs = np.fft.fftshift(np.fft.fftfreq(len(rx_display_valid), 1/self.app.sample_rate))
                    # For range, we need to consider the round-trip time
                    range_fft_km = freqs * 3e8 / (2 * self.app.bandwidth) / 1000  # Convert to km
                    
                    # Filter to valid range
                    valid_fft_mask = (range_fft_km >= 0) & (range_fft_km <= 10)
                    if np.any(valid_fft_mask):
                        if hasattr(self.app, 'line_rx_range_fft'):
                            self.app.line_rx_range_fft.set_data(range_fft_km[valid_fft_mask], 
                                                               fft_magnitude_db[valid_fft_mask])
                
                # Auto-scale y-axis
                if hasattr(self.app, 'ax2'):
                    self.app.ax2.relim()
                    self.app.ax2.autoscale_view(scalex=False, scaley=True)
        except Exception as e:
            if self.app.debug_mode:
                print(f"❌ RX range plot update error: {e}")

    def update_rx_iq_plot(self, range_meters_valid, rx_display_valid):
        """Update RX I/Q data plot"""
        try:
            if len(range_meters_valid) > 0 and len(rx_display_valid) > 0:
                # Update I/Q plots
                if hasattr(self.app, 'line_rx_real'):
                    self.app.line_rx_real.set_data(range_meters_valid, np.real(rx_display_valid))
                if hasattr(self.app, 'line_rx_imag'):
                    self.app.line_rx_imag.set_data(range_meters_valid, np.imag(rx_display_valid))
                if hasattr(self.app, 'line_rx_envelope'):
                    self.app.line_rx_envelope.set_data(range_meters_valid, np.abs(rx_display_valid))
                
                # Auto-scale y-axis
                if hasattr(self.app, 'ax_rx'):
                    self.app.ax_rx.relim()
                    self.app.ax_rx.autoscale_view(scalex=False, scaley=True)
        except Exception as e:
            if self.app.debug_mode:
                print(f"❌ RX I/Q plot update error: {e}")

    def update_spectrum_plot(self, rx_display, rx_mean_power, rx_peak_power, rx_snr_estimate):
        """Update spectrum analysis plot"""
        try:
            if len(rx_display) > 1:
                # Calculate spectrum
                fft_data = np.fft.fftshift(np.fft.fft(rx_display))
                power_spectrum = np.abs(fft_data)**2
                power_spectrum_db = 10 * np.log10(power_spectrum + 1e-10)
                
                # Create frequency axis
                freqs = np.fft.fftshift(np.fft.fftfreq(len(rx_display), 1/self.app.sample_rate))
                freqs_mhz = freqs / 1e6  # Convert to MHz
                
                # Update spectrum plot
                if hasattr(self.app, 'line_spectrum'):
                    self.app.line_spectrum.set_data(freqs_mhz, power_spectrum_db)
                
                # Find peak frequency
                peak_idx = np.argmax(power_spectrum)
                peak_freq_mhz = freqs_mhz[peak_idx]
                peak_power_db = power_spectrum_db[peak_idx]
                
                # Update peak marker
                if hasattr(self.app, 'line_peak_marker'):
                    self.app.line_peak_marker.set_data([peak_freq_mhz], [peak_power_db])
                
                # Update frequency detection text
                if hasattr(self.app, 'freq_text'):
                    freq_text = f"Detected Freq: {peak_freq_mhz:.2f} MHz"
                    self.app.freq_text.set_text(freq_text)
                
                # Update RX stats
                if hasattr(self.app, 'rx_stats_text'):
                    stats_text = f"RX Stats:\nMean Power: {rx_mean_power:.2e}\nPeak Power: {rx_peak_power:.2e}\nSNR Est: {rx_snr_estimate:.1f} dB"
                    self.app.rx_stats_text.set_text(stats_text)
                
                # Auto-scale spectrum plot
                if hasattr(self.app, 'ax_spectrum'):
                    self.app.ax_spectrum.relim()
                    self.app.ax_spectrum.autoscale_view()
        except Exception as e:
            if self.app.debug_mode:
                print(f"❌ Spectrum plot update error: {e}")

    def schedule_plot_update(self):
        """Schedule regular plot updates"""
        if self.app.running and hasattr(self.app, 'canvas'):
            current_time = time.time() * 1000  # Convert to milliseconds
            
            # Check if enough time has passed since last update (30 FPS = 33.33ms)
            if current_time - getattr(self.app, 'last_plot_update', 0) >= self.app.plot_update_interval:
                self.update_plots()
                self.app.last_plot_update = current_time
                
                # Update sync status display every 1 second
                if hasattr(self.app, 'gui_controls') and hasattr(self.app.gui_controls, 'update_sync_status_display'):
                    if current_time - getattr(self.app, 'last_sync_status_update', 0) >= 1000:  # 1 second
                        self.app.gui_controls.update_sync_status_display()
                        self.app.last_sync_status_update = current_time
            
            # Schedule next update
            self.app.root.after(self.app.plot_update_interval, self.schedule_plot_update)
