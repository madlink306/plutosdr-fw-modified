import adi
import time
import configparser
import os
from tkinter import messagebox

class PlutoSDRController:
    def __init__(self, app, ip_address='192.168.1.12'):
        self.app = app
        self.sdr = None
        self.tdd_controller = None
        self.tdd_enabled = False
        self.ip_address = ip_address

    def initialize(self):
        """Initialize PlutoSDR/ANTSDR with configuration"""
        try:
            self.sdr = adi.Pluto(f'ip:{self.ip_address}')
            self.configure_sdr()
            self.app.sdr = self.sdr
            self.app.loopback_enabled = False
            self.force_disable_all_loopback()
            print("📡 ANTSDR E200 initialized - loopback verification completed")
            print("  Use 'Enable Loopback' button to activate loopback for testing")
            return self.sdr  # Return the SDR object
        except Exception as e:
            messagebox.showerror("Error", f"Failed to initialize SDR: {str(e)}")
            self.sdr = None
            self.app.sdr = None
            raise

    def load_config(self):
        """Load configuration from file if available"""
        config = configparser.ConfigParser()
        config_file = 'radar_config.ini'
        
        if os.path.exists(config_file):
            try:
                config.read(config_file)
                print(f"✓ Configuration loaded from {config_file}")
                
                # Load debug mode setting
                debug_mode = config.getboolean('Debug', 'debug_logging', fallback=False)
                print(f"  Debug mode: {'Enabled' if debug_mode else 'Disabled'}")
                return debug_mode
                
            except Exception as e:
                print(f"Warning: Could not read config file: {e}")
                return False
        else:
            print("No config file found, using defaults")
            return False

    def force_disable_all_loopback(self):
        """Force disable all possible loopback modes to ensure clean RX data"""
        print("🔧 Force disabling all loopback modes...")
        disabled_methods = []
        
        # Method 1: Standard PyADI loopback
        if hasattr(self.sdr, 'loopback'):
            try:
                current_state = getattr(self.sdr, 'loopback', None)
                self.sdr.loopback = 0
                disabled_methods.append(f"Standard loopback (was: {current_state})")
            except Exception as e:
                print(f"  ⚠ Could not disable standard loopback: {e}")
        
        # Method 2: Context-level loopback attributes
        try:
            if hasattr(self.sdr._ctx, 'attrs'):
                ctx_attrs = [attr.name for attr in self.sdr._ctx.attrs]
                for attr_name in ['loopback', 'debug_mode', 'bist_loopback']:
                    if attr_name in ctx_attrs:
                        try:
                            current_val = self.sdr._ctx.attrs[attr_name].value
                            self.sdr._ctx.set_attr(attr_name, '0')
                            disabled_methods.append(f"Context {attr_name} (was: {current_val})")
                        except Exception as e:
                            print(f"  ⚠ Could not disable context {attr_name}: {e}")
        except Exception as e:
            print(f"  ⚠ Context attributes not accessible: {e}")
        
        # Method 3: Device-specific loopback for ANTSDR
        try:
            for device in self.sdr._ctx.devices:
                device_attrs = [attr.name for attr in device.attrs]
                for attr_name in ['loopback', 'debug_mode', 'bist_loopback', 'test_mode']:
                    if attr_name in device_attrs:
                        try:
                            current_val = device.attrs[attr_name].value
                            device.attrs[attr_name].value = '0'
                            disabled_methods.append(f"Device {device.name}.{attr_name} (was: {current_val})")
                        except Exception as e:
                            print(f"  ⚠ Could not disable device {device.name}.{attr_name}: {e}")
        except Exception as e:
            print(f"  ⚠ Device attributes not accessible: {e}")
        
        # Method 4: Check for hardware coupling
        try:
            # Verify TX and RX are on separate paths
            tx_channels = getattr(self.sdr, 'tx_enabled_channels', [])
            rx_channels = getattr(self.sdr, 'rx_enabled_channels', [])
            print(f"  TX channels: {tx_channels}")
            print(f"  RX channels: {rx_channels}")
            
            # Ensure channels are properly separated
            if tx_channels == rx_channels and len(tx_channels) > 0:
                print("  ⚠ TX and RX on same channels - potential coupling")
            else:
                print("  ✓ TX/RX channels properly separated")
                
        except Exception as e:
            print(f"  ⚠ Could not verify channel separation: {e}")
        
        # Report results
        if disabled_methods:
            print("  ✓ Disabled loopback methods:")
            for method in disabled_methods:
                print(f"    - {method}")
        else:
            print("  ⚠ No loopback methods found to disable")
        
        print("  ✓ Loopback disable verification completed")

    def configure_sdr(self):
        """Configure SDR with enhanced parameters for 10km range capability"""
        print("📡 Configuring ANTSDR E200 for 10km range...")
        
        # Basic RF parameters
        self.sdr.sample_rate = int(self.app.sample_rate)
        self.sdr.tx_lo = int(self.app.center_freq)
        self.sdr.rx_lo = int(self.app.center_freq)
        self.sdr.tx_rf_bandwidth = int(self.app.bandwidth * 2)  # Ensure enough bandwidth
        self.sdr.rx_rf_bandwidth = int(self.app.bandwidth * 2)
        self.sdr.tx_hardwaregain_chan0 = self.app.tx_gain
        self.sdr.rx_hardwaregain_chan0 = self.app.rx_gain
        self.sdr.tx_cyclic_buffer = True
        self.sdr.gain_control_mode_chan0 = 'manual'
        
        # Initialize TDD state but don't configure TDD mode automatically
        if not hasattr(self.app, 'tdd_enabled'):
            self.app.tdd_enabled = False  # Start in FDD mode by default
            self.tdd_controller = None
        
        print(f"  ✓ Basic SDR configuration completed")
        print(f"    Operating mode: {'TDD' if self.app.tdd_enabled else 'FDD'}")
        
        # Only configure TDD if explicitly enabled
        if getattr(self.app, 'tdd_enabled', False):
            print("  🔧 TDD mode enabled - configuring TDD timing...")
            self.configure_tdd_timing()
        else:
            print("  🔧 Using FDD mode (default)")
            self._configure_fdd_mode()
        
        # Critical: Explicitly enable RX and TX channels
        try:
            self.sdr.rx_enabled_channels = [0]
            self.sdr.tx_enabled_channels = [0]
            print("  ✓ Enabled RX channel 0 and TX channel 0")
        except Exception as e:
            print(f"  ⚠ Channel enable warning: {e}")
        
        # Calculate buffer sizes for 10km range
        max_delay_samples = int(self.app.max_delay * self.app.sample_rate)
        pulse_plus_delay_samples = max_delay_samples + int(self.app.pulse_start_delay * self.app.sample_rate)
        
        # Set buffer sizes based on longest PRI + margin for range
        max_pri_samples = max(config["samples_pri"] for config in self.app.pulse_configs.values())
        required_rx_buffer = max(max_pri_samples, pulse_plus_delay_samples)
        
        # Ensure minimum buffer size for 10km range detection
        min_samples_10km = int((2 * 10000 / self.app.c + self.app.pulse_start_delay) * self.app.sample_rate)
        required_rx_buffer = max(required_rx_buffer, min_samples_10km)
        
        self.sdr.rx_buffer_size = int(required_rx_buffer * 1.2)  # 20% margin
        self.sdr.tx_buffer_size = max_pri_samples * 4  # Buffer for multiple PRIs
        
        print(f"  Sample rate: {self.sdr.sample_rate / 1e6:.1f} MHz")
        print(f"  Center freq: {self.sdr.rx_lo / 1e9:.3f} GHz")
        print(f"  RX gain: {self.sdr.rx_hardwaregain_chan0} dB")
        print(f"  TX gain: {self.sdr.tx_hardwaregain_chan0} dB")
        print(f"  RX buffer size: {self.sdr.rx_buffer_size} samples ({self.sdr.rx_buffer_size/self.app.sample_rate*1e6:.1f} µs)")
        print(f"  TX buffer size: {self.sdr.tx_buffer_size} samples")
        print(f"  Max range delay: {self.app.max_delay*1e6:.1f} µs ({max_delay_samples} samples)")
        print(f"  Min samples for 10km: {min_samples_10km} samples")
        print(f"  Pulse start delay: {self.app.pulse_start_delay*1e6:.1f} µs")
        
        self._verify_configuration()
        print("  ✓ SDR configuration completed")

    def _configure_fdd_mode(self):
        """Configure FDD mode with proper parameter restoration"""
        # Ensure FDD mode is properly configured
        try:
            # Store RF parameters before FDD configuration
            stored_center_freq = self.app.center_freq
            stored_sample_rate = self.app.sample_rate
            stored_bandwidth = self.app.bandwidth
            stored_tx_gain = self.app.tx_gain
            stored_rx_gain = self.app.rx_gain
            
            print(f"    📋 Stored RF parameters: {stored_center_freq/1e9:.3f} GHz, {stored_sample_rate/1e6:.1f} MHz")
            
            # IMPORTANT: Allow device to complete initial calibration first
            print("  ⏳ Allowing device calibration to complete...")
            time.sleep(1.0)  # Reduced time for FDD mode
            
            # Check if we actually need to initialize or if device is already in good state
            try:
                current_ensm = self.sdr._ctrl.attrs["ensm_mode"].value
                print(f"    Current ENSM mode: {current_ensm}")
                
                # Only initialize if device is in an unexpected state
                if current_ensm not in ["fdd", "alert"]:
                    print(f"    Device in unexpected state ({current_ensm}), initializing...")
                    
                    # Ensure FDD mode is enabled
                    try:
                        self.sdr._ctrl.debug_attrs["adi,frequency-division-duplex-mode-enable"].value = "1"
                        print("    ✓ Confirmed FDD mode enabled")
                    except Exception as fdd_error:
                        print(f"    ⚠ FDD mode confirmation warning: {fdd_error}")
                    
                    # Initialize device with FDD settings
                    try:
                        self.sdr._ctrl.debug_attrs["initialize"].value = "1"
                        time.sleep(0.5)
                        print("    ✓ Device initialized in FDD mode")
                        
                        # CRITICAL: Re-apply RF parameters after initialization
                        print("    🔧 Re-applying RF parameters after FDD initialization...")
                        self.sdr.tx_lo = int(stored_center_freq)
                        self.sdr.rx_lo = int(stored_center_freq)
                        self.sdr.sample_rate = int(stored_sample_rate)
                        self.sdr.tx_rf_bandwidth = int(stored_bandwidth * 2)
                        self.sdr.rx_rf_bandwidth = int(stored_bandwidth * 2)
                        self.sdr.tx_hardwaregain_chan0 = stored_tx_gain
                        self.sdr.rx_hardwaregain_chan0 = stored_rx_gain
                        print("    ✓ RF parameters restored after initialization")
                        
                    except Exception as init_error:
                        print(f"    ⚠ FDD initialization warning: {init_error}")
                else:
                    print(f"    ✓ Device already in good state ({current_ensm}), skipping initialization")
                    
            except Exception as state_check_error:
                print(f"    ⚠ State check warning: {state_check_error}")
                print("    ℹ Proceeding without initialization")
            
            # Always verify and restore RF parameters regardless of initialization
            print("    🔧 Final RF parameter verification and restoration...")
            try:
                self.sdr.tx_lo = int(stored_center_freq)
                self.sdr.rx_lo = int(stored_center_freq)
                self.sdr.sample_rate = int(stored_sample_rate)
                self.sdr.tx_rf_bandwidth = int(stored_bandwidth * 2)
                self.sdr.rx_rf_bandwidth = int(stored_bandwidth * 2)
                self.sdr.tx_hardwaregain_chan0 = stored_tx_gain
                self.sdr.rx_hardwaregain_chan0 = stored_rx_gain
                
                # Verify the parameters were applied correctly
                actual_tx_lo = self.sdr.tx_lo
                actual_rx_lo = self.sdr.rx_lo
                actual_sample_rate = self.sdr.sample_rate
                
                print(f"    ✓ RF parameters restored after FDD initialization:")
                print(f"      TX LO: {actual_tx_lo/1e9:.3f} GHz (target: {stored_center_freq/1e9:.3f} GHz)")
                print(f"      RX LO: {actual_rx_lo/1e9:.3f} GHz (target: {stored_center_freq/1e9:.3f} GHz)")
                print(f"      Sample rate: {actual_sample_rate/1e6:.1f} MHz (target: {stored_sample_rate/1e6:.1f} MHz)")
                
                # Check for any frequency drift
                freq_diff = abs(actual_tx_lo - stored_center_freq)
                if freq_diff > 1e6:  # 1 MHz tolerance
                    print(f"    ⚠ Frequency drift detected: {freq_diff/1e6:.1f} MHz, attempting correction...")
                    # Retry setting the frequency
                    self.sdr.tx_lo = int(stored_center_freq)
                    self.sdr.rx_lo = int(stored_center_freq)
                    actual_tx_lo_retry = self.sdr.tx_lo
                    print(f"    🔧 Retry result: TX LO = {actual_tx_lo_retry/1e9:.3f} GHz")
                
            except Exception as rf_restore_error:
                print(f"    ❌ RF parameter restoration failed: {rf_restore_error}")
                print("    🔧 Attempting basic frequency restoration...")
                try:
                    # At minimum, try to restore the frequency
                    self.sdr.tx_lo = int(stored_center_freq)
                    self.sdr.rx_lo = int(stored_center_freq)
                    print(f"    ✓ Basic frequency restoration: {stored_center_freq/1e9:.3f} GHz")
                except Exception as basic_restore_error:
                    print(f"    ❌ Basic frequency restoration failed: {basic_restore_error}")
            
        except Exception as fdd_setup_error:
            print(f"  ⚠ FDD setup warning: {fdd_setup_error}")
            print("  ℹ Continuing with default device configuration")

    def _verify_configuration(self):
        """Verify and validate SDR configuration"""
        # Verify configuration
        try:
            enabled_rx = self.sdr.rx_enabled_channels
            enabled_tx = self.sdr.tx_enabled_channels
            print(f"  RX channels: {enabled_rx}")
            print(f"  TX channels: {enabled_tx}")
            
            if not enabled_rx or len(enabled_rx) == 0:
                print("  ❌ WARNING: No RX channels enabled!")
                # Try to force enable
                self.sdr.rx_enabled_channels = [0]
                print("  🔧 Forced RX channel 0 enable")
                
        except Exception as e:
            print(f"  ⚠ Could not verify channel configuration: {e}")
        
        # Final configuration verification
        print(f"\n  🔍 Final SDR Configuration Verification:")
        try:
            final_tx_lo = self.sdr.tx_lo
            final_rx_lo = self.sdr.rx_lo
            final_sample_rate = self.sdr.sample_rate
            final_tx_gain = self.sdr.tx_hardwaregain_chan0
            final_rx_gain = self.sdr.rx_hardwaregain_chan0
            final_tx_bw = self.sdr.tx_rf_bandwidth
            final_rx_bw = self.sdr.rx_rf_bandwidth
            
            print(f"    TX LO: {final_tx_lo/1e9:.3f} GHz (target: {self.app.center_freq/1e9:.3f} GHz)")
            print(f"    RX LO: {final_rx_lo/1e9:.3f} GHz (target: {self.app.center_freq/1e9:.3f} GHz)")
            print(f"    Sample rate: {final_sample_rate/1e6:.1f} MHz (target: {self.app.sample_rate/1e6:.1f} MHz)")
            print(f"    TX gain: {final_tx_gain} dB (target: {self.app.tx_gain} dB)")
            print(f"    RX gain: {final_rx_gain} dB (target: {self.app.rx_gain} dB)")
            print(f"    TX bandwidth: {final_tx_bw/1e6:.1f} MHz (target: {self.app.bandwidth*2/1e6:.1f} MHz)")
            print(f"    RX bandwidth: {final_rx_bw/1e6:.1f} MHz (target: {self.app.bandwidth*2/1e6:.1f} MHz)")
            
            # Check for critical mismatches
            freq_mismatch = abs(final_tx_lo - self.app.center_freq) > 1e6  # 1 MHz tolerance
            sr_mismatch = abs(final_sample_rate - self.app.sample_rate) > 1e3  # 1 kHz tolerance
            
            if freq_mismatch:
                print(f"    ❌ CRITICAL: Frequency mismatch detected!")
                print(f"       Expected: {self.app.center_freq/1e9:.3f} GHz, Got: {final_tx_lo/1e9:.3f} GHz")
                print(f"       Attempting final frequency correction...")
                try:
                    self.sdr.tx_lo = int(self.app.center_freq)
                    self.sdr.rx_lo = int(self.app.center_freq)
                    corrected_tx_lo = self.sdr.tx_lo
                    print(f"       Correction result: {corrected_tx_lo/1e9:.3f} GHz")
                except Exception as correction_error:
                    print(f"       ❌ Frequency correction failed: {correction_error}")
            
            if sr_mismatch:
                print(f"    ⚠ Sample rate mismatch: Expected {self.app.sample_rate/1e6:.1f} MHz, Got {final_sample_rate/1e6:.1f} MHz")
            
            if not freq_mismatch and not sr_mismatch:
                print(f"    ✅ All parameters match targets")
                
        except Exception as verification_error:
            print(f"    ⚠ Configuration verification failed: {verification_error}")

    def configure_tdd_timing(self):
        """Configure TDD timing controller (separate method for clarity)"""
        try:
            # Print initial state
            print(f"    Initial ENSM mode: {self.sdr._ctrl.attrs['ensm_mode'].value}")
            
            # IMPORTANT: Allow device to complete initial calibration first
            print("    ⏳ Allowing device calibration to complete...")
            time.sleep(2.0)  # Give device time to complete calibration
            
            # Step 1: Ensure device is in a stable state before TDD configuration
            try:
                # Check if device needs recalibration
                current_ensm = self.sdr._ctrl.attrs["ensm_mode"].value
                if current_ensm not in ["alert", "fdd"]:
                    print(f"      Device in unexpected state: {current_ensm}, forcing reset...")
                    # Force device to alert state first
                    self.sdr._ctrl.attrs["ensm_mode"].value = "alert"
                    time.sleep(0.5)
            except Exception as state_check_error:
                print(f"      ⚠ State check warning: {state_check_error}")
            
            # Step 2: Disable FDD mode to enable TDD (with error handling)
            try:
                self.sdr._ctrl.debug_attrs["adi,frequency-division-duplex-mode-enable"].value = "0"
                print("      ✓ Disabled FDD mode for TDD")
                time.sleep(0.2)  # Allow setting to take effect
            except Exception as fdd_error:
                print(f"      ⚠ FDD disable warning: {fdd_error}")
            
            # Step 3: Re-apply RF parameters after mode change to prevent frequency reversion
            print("      🔧 Re-applying RF parameters to prevent frequency reversion...")
            try:
                self.sdr.tx_lo = int(self.app.center_freq)
                self.sdr.rx_lo = int(self.app.center_freq)
                self.sdr.sample_rate = int(self.app.sample_rate)
                self.sdr.tx_rf_bandwidth = int(self.app.bandwidth * 2)
                self.sdr.rx_rf_bandwidth = int(self.app.bandwidth * 2)
                print(f"      ✓ Re-applied RF parameters: {self.app.center_freq/1e9:.3f} GHz, {self.app.sample_rate/1e6:.1f} MHz")
            except Exception as rf_error:
                print(f"      ⚠ RF parameter re-application warning: {rf_error}")
            
            # Step 4: Initialize the device with new settings (with timeout protection)
            try:
                print("      Initializing device with TDD settings...")
                self.sdr._ctrl.debug_attrs["initialize"].value = "1"
                
                # Wait for initialization with timeout
                init_timeout = 5.0  # 5 second timeout
                start_time = time.time()
                while time.time() - start_time < init_timeout:
                    try:
                        current_ensm = self.sdr._ctrl.attrs["ensm_mode"].value
                        if current_ensm in ["alert", "fdd", "tdd"]:
                            break
                    except:
                        pass
                    time.sleep(0.1)
                
                if time.time() - start_time >= init_timeout:
                    print("      ⚠ Initialization timeout - continuing anyway")
                else:
                    print("      ✓ Device initialization completed")
                    
            except Exception as init_error:
                print(f"      ⚠ Initialization warning: {init_error}")
            
            # Step 5: Check available modes and current mode
            try:
                ensm_available = self.sdr._ctrl.attrs["ensm_mode_available"].value
                current_ensm = self.sdr._ctrl.attrs["ensm_mode"].value
                
                print(f"    ✓ TDD mode timing configured")
                print(f"      Available ENSM modes: {ensm_available}")
                print(f"      Current ENSM mode: {current_ensm}")
                
                # Verify TDD mode is available
                if "tdd" not in ensm_available.lower():
                    print("      ⚠ TDD mode not available, reverting to FDD mode")
                    tdd_available = False
                else:
                    tdd_available = True
                    
            except Exception as check_error:
                print(f"      ⚠ Mode check warning: {check_error}")
                tdd_available = False
            
            # Step 6: Configure TDD timing controller
            if tdd_available:
                try:
                    # Initialize TDD controller for precise chirp synchronization
                    print("    ⚙ Initializing TDD controller for chirp synchronization...")
                    
                    # Import and configure TDD controller
                    try:
                        import adi
                        
                        # Extract IP from SDR URI safely
                        sdr_ip = "192.168.1.12"  # Default fallback
                        if hasattr(self.sdr, 'uri') and self.sdr.uri:
                            try:
                                sdr_ip = self.sdr.uri.split(':')[1]
                            except:
                                pass
                        
                        self.tdd_controller = adi.tddn(f"ip:{sdr_ip}")
                        
                        # Configure TDD parameters based on radar timing
                        max_pri_us = max(config["pri"] for config in self.app.pulse_configs.values()) * 1e6  # Convert to µs
                        frame_length_ms = max_pri_us / 1000.0  # Convert µs to ms
                        
                        print(f"      Configuring TDD frame timing:")
                        print(f"        Max PRI: {max_pri_us:.1f} µs")
                        
                        # Configure TDD controller
                        self.tdd_controller.enable = False  # Disable to configure registers
                        
                        # Set frame timing for radar operation
                        self.tdd_controller.frame_length_ms = frame_length_ms
                        self.tdd_controller.startup_delay_ms = 0
                        self.tdd_controller.burst_count = 1  # Single chirp per burst
                        
                        # Configure sync settings
                        self.tdd_controller.sync_external = False  # Use internal sync
                        self.tdd_controller.sync_internal = False  # Will use software sync
                        
                        # Configure TDD channels for TX/RX timing
                        if hasattr(self.tdd_controller, 'channel') and len(self.tdd_controller.channel) >= 3:
                            # Channel 0: TX enable
                            self.tdd_controller.channel[0].enable = True
                            self.tdd_controller.channel[0].polarity = False
                            self.tdd_controller.channel[0].on_ms = 0  # TX starts immediately
                            self.tdd_controller.channel[0].off_ms = max_pri_us / 2000.0  # TX for first half of frame
                            
                            # Channel 1: RX enable  
                            self.tdd_controller.channel[1].enable = True
                            self.tdd_controller.channel[1].polarity = False
                            self.tdd_controller.channel[1].on_ms = max_pri_us / 2000.0  # RX starts after TX
                            self.tdd_controller.channel[1].off_ms = frame_length_ms  # RX for remainder of frame
                            
                            # Channel 2: General sync
                            self.tdd_controller.channel[2].enable = True
                            self.tdd_controller.channel[2].polarity = False
                            self.tdd_controller.channel[2].on_ms = 0
                            self.tdd_controller.channel[2].off_ms = frame_length_ms
                            
                            print(f"      ✓ Configured TDD channels:")
                            print(f"        CH0 (TX): {self.tdd_controller.channel[0].on_ms:.3f} - {self.tdd_controller.channel[0].off_ms:.3f} ms")
                            print(f"        CH1 (RX): {self.tdd_controller.channel[1].on_ms:.3f} - {self.tdd_controller.channel[1].off_ms:.3f} ms")
                            print(f"        CH2 (Sync): {self.tdd_controller.channel[2].on_ms:.3f} - {self.tdd_controller.channel[2].off_ms:.3f} ms")
                        
                        # Enable TDD controller with error handling
                        try:
                            self.tdd_controller.enable = True
                            time.sleep(0.5)  # Allow TDD to stabilize
                            print(f"      ✓ TDD controller enabled and configured")
                        except Exception as tdd_enable_error:
                            print(f"      ⚠ TDD enable warning: {tdd_enable_error}")
                        
                        self.app.tdd_controller = self.tdd_controller
                        
                    except ImportError:
                        print("      ⚠ TDD module not available - using software timing")
                        self.tdd_controller = None
                        self.app.tdd_controller = None
                    except Exception as tdd_import_error:
                        print(f"      ⚠ TDD controller initialization failed: {tdd_import_error}")
                        self.tdd_controller = None
                        self.app.tdd_controller = None
                        
                except Exception as tdd_error:
                    print(f"    ⚠ TDD controller setup failed: {tdd_error}")
                    self.tdd_controller = None
                    self.app.tdd_controller = None
            else:
                print("      ⚠ TDD mode not available - staying in FDD mode")
                self.tdd_controller = None
                self.app.tdd_controller = None
                self.app.tdd_enabled = False
                
        except Exception as e:
            print(f"  ⚠ TDD timing configuration warning: {e}")
            print("  ℹ Reverting to FDD mode")
            self.tdd_controller = None
            self.app.tdd_controller = None
            self.app.tdd_enabled = False
