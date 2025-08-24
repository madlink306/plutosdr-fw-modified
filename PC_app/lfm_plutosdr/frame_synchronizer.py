#!/usr/bin/env python3
"""
Frame Synchronizer Module for LFM Radar Application
===================================================

This module provides real-time Tx/Rx frame synchronization using cross-correlation
for the modular LFM radar application.

Features:
- Real-time synchronization monitoring
- Adaptive frame alignment
- Integration with existing application architecture
- Performance metrics and quality assessment
"""

import numpy as np
from scipy import signal
import time
from collections import deque

class FrameSynchronizer:
    """Real-time frame synchronizer for LFM radar application"""
    
    def __init__(self, app):
        self.app = app
        
        # Synchronization parameters
        self.sync_offset = None
        self.measured_pri_samples = None
        self.correlation_strength = 0.0
        self.sync_quality = 0.0
        self.sync_active = False
        self.calibrated = False
        self.fallback_mode = False  # Flag for fallback calibration mode
        
        # Reference pulse for correlation
        self.reference_pulse = None
        
        # Monitoring and history
        self.sync_history = deque(maxlen=100)
        self.correlation_history = deque(maxlen=50)
        self.last_sync_check = 0
        
        # Thresholds and parameters
        self.min_correlation_strength = 0.15
        self.correlation_threshold = 0.2
        self.sync_check_interval = 1.0  # seconds
        self.calibration_captures = 3
        
        # Frame alignment
        self.aligned_frames_buffer = deque(maxlen=10)
        self.frame_timing_info = {}
        
        print("-> Frame Synchronizer initialized")
    
    def initialize_reference_pulse(self):
        """Initialize reference pulse for correlation"""
        try:
            # Get current pulse configuration
            current_config = self.app.pulse_configs[self.app.current_pulse_type]
            pulse_samples = current_config["samples_pulse"]
            
            # Generate reference LFM pulse
            self.reference_pulse = self.app.signal_processor.generate_lfm_pulse(
                pulse_samples, self.app.bandwidth
            )
            
            print(f"✓ Reference pulse initialized: {len(self.reference_pulse)} samples")
            print(f"  Pulse type: {self.app.current_pulse_type}")
            print(f"  Pulse width: {current_config['chirp_duration']*1e6:.1f} µs")
            
            return True
            
        except Exception as e:
            print(f"ERROR: Failed to initialize reference pulse: {e}")
            return False

    def auto_calibrate(self, num_captures=None):
        """Auto-calibrate synchronization parameters"""
        if num_captures is None:
            num_captures = self.calibration_captures
        
        print(f"\n>> Auto-calibrating frame synchronizer...")
        print(f"  Captures: {num_captures}")
        
        if not self.initialize_reference_pulse():
            return False
        
        # Wait for RX data to be available with retry logic
        max_wait_attempts = 15  # Wait up to 15 seconds
        wait_count = 0
        
        while wait_count < max_wait_attempts:
            if hasattr(self.app, 'rx_data_buffer') and len(self.app.rx_data_buffer) > 0:
                print(f"OK: RX data available after {wait_count} seconds")
                break
            print(f"  Waiting for RX data... ({wait_count + 1}/{max_wait_attempts})")
            time.sleep(1.0)
            wait_count += 1
        
        if wait_count >= max_wait_attempts:
            print("ERROR: Timeout waiting for RX data - trying fallback calibration")
            # Try to use a reasonable default calibration based on pulse timing
            return self._fallback_calibration()
        
        calibration_offsets = []
        calibration_pri_samples = []
        correlation_strengths = []
        calibration_pri_samples = []
        correlation_strengths = []
        
        for i in range(num_captures):
            print(f"  Calibration capture {i+1}/{num_captures}")
            
            # Wait for fresh RX data
            time.sleep(0.5)  # Increased delay for better data capture
            
            # Get latest RX data from buffer
            if not self.app.rx_data_buffer:
                print("    No RX data available")
                continue
            
            latest_rx = self.app.rx_data_buffer[-1]['data']
            
            # Find sync parameters
            sync_result = self._find_sync_parameters(latest_rx)
            
            if sync_result['success']:
                calibration_offsets.append(sync_result['sync_offset'])
                calibration_pri_samples.append(sync_result['measured_pri_samples'])
                correlation_strengths.append(sync_result['correlation_strength'])
                
                print(f"    Offset: {sync_result['sync_offset']} samples")
                print(f"    PRI: {sync_result['measured_pri_samples']} samples")
                print(f"    Correlation: {sync_result['correlation_strength']:.3f}")
            else:
                print(f"    Failed: {sync_result.get('reason', 'Unknown')}")
        
        # Process calibration results
        if len(calibration_offsets) >= 2:  # Need at least 2 successful measurements
            self.sync_offset = int(np.median(calibration_offsets))
            self.measured_pri_samples = int(np.median(calibration_pri_samples))
            
            offset_std = np.std(calibration_offsets)
            pri_std = np.std(calibration_pri_samples)
            avg_correlation = np.mean(correlation_strengths)
            
            # Update frame timing info
            self._update_frame_timing_info()
            
            self.calibrated = True
            self.sync_active = True
            
            print(f"\nSUCCESS: Calibration successful:")
            print(f"  Sync offset: {self.sync_offset} samples ({self.sync_offset/self.app.sample_rate*1e6:.2f} µs)")
            print(f"  Measured PRI: {self.measured_pri_samples} samples ({self.measured_pri_samples/self.app.sample_rate*1e6:.1f} µs)")
            print(f"  Offset stability: ±{offset_std:.1f} samples")
            print(f"  PRI stability: ±{pri_std:.1f} samples")
            print(f"  Average correlation: {avg_correlation:.3f}")
            
            return True
        else:
            print(f"\nERROR: Calibration failed - insufficient valid measurements")
            print(f"  Valid captures: {len(calibration_offsets)}/{num_captures}")
            return False

    def _fallback_calibration(self):
        """Fallback calibration using pulse timing estimates with 18µs delay compensation"""
        print("\n>> Using fallback calibration with 18µs delay compensation...")
        
        try:
            # Use expected pulse timing for reasonable defaults
            current_config = self.app.pulse_configs[self.app.current_pulse_type]
            
            # Apply 18µs delay compensation as requested
            delay_compensation_us = 18.0  # 18µs delay compensation
            delay_compensation_samples = int(delay_compensation_us * 1e-6 * self.app.sample_rate)
            
            # Estimate sync offset based on pulse start delay + compensation
            pulse_start_delay_samples = int(current_config.get('pulse_start_delay_samples', 
                                                            self.app.sample_rate * 50e-6))  # 50µs default
            
            # Set sync offset with delay compensation
            self.sync_offset = pulse_start_delay_samples + delay_compensation_samples
            self.measured_pri_samples = current_config['samples_pri']
            
            # Update frame timing info
            self._update_frame_timing_info()
            
            # Mark as calibrated but with lower confidence
            self.calibrated = True
            self.sync_active = True
            self.fallback_mode = True  # Flag to indicate this is fallback calibration
            
            print(f"SUCCESS: Fallback calibration with delay compensation completed:")
            print(f"  Base sync offset: {pulse_start_delay_samples} samples")
            print(f"  Delay compensation: {delay_compensation_samples} samples ({delay_compensation_us}µs)")
            print(f"  Total sync offset: {self.sync_offset} samples ({self.sync_offset/self.app.sample_rate*1e6:.2f} µs)")
            print(f"  Expected PRI: {self.measured_pri_samples} samples ({self.measured_pri_samples/self.app.sample_rate*1e6:.1f} µs)")
            print(f"  WARNING: Using timing estimates with 18µs compensation - manual recalibration recommended")
            
            return True
            
        except Exception as e:
            print(f"ERROR: Fallback calibration failed: {e}")
            return False
    
    def _find_sync_parameters(self, rx_data):
        """Find synchronization parameters from RX data"""
        try:
            if self.reference_pulse is None:
                return {'success': False, 'reason': 'No reference pulse'}
            
            if len(rx_data) < len(self.reference_pulse) * 2:
                return {'success': False, 'reason': 'Insufficient RX data'}
            
            # Cross-correlation
            correlation = np.correlate(rx_data, self.reference_pulse, mode='valid')
            correlation_norm = np.abs(correlation) / (
                np.linalg.norm(rx_data[:len(correlation)]) * np.linalg.norm(self.reference_pulse)
            )
            
            # Find peaks
            peak_height = np.max(correlation_norm) * self.correlation_threshold
            min_distance = len(self.reference_pulse) // 2
            
            peaks, _ = signal.find_peaks(correlation_norm, 
                                       height=peak_height,
                                       distance=min_distance)
            
            if len(peaks) < 2:
                return {'success': False, 'reason': f'Insufficient peaks ({len(peaks)})'}
            
            # Calculate PRI from peaks
            peak_distances = np.diff(peaks)
            measured_pri_samples = int(np.median(peak_distances))
            
            # Validate PRI reasonableness
            current_config = self.app.pulse_configs[self.app.current_pulse_type]
            expected_pri_samples = current_config["samples_pri"]
            pri_error = abs(measured_pri_samples - expected_pri_samples) / expected_pri_samples
            
            if pri_error > 0.5:  # 50% tolerance
                return {'success': False, 'reason': f'PRI error too large ({pri_error:.1%})'}
            
            sync_offset = peaks[0]
            correlation_strength = np.max(correlation_norm)
            
            return {
                'success': True,
                'sync_offset': sync_offset,
                'measured_pri_samples': measured_pri_samples,
                'correlation_strength': correlation_strength,
                'num_peaks': len(peaks),
                'correlation': correlation_norm
            }
            
        except Exception as e:
            return {'success': False, 'reason': f'Error: {e}'}
    
    def _update_frame_timing_info(self):
        """Update frame timing information"""
        if not self.calibrated:
            return
        
        self.frame_timing_info = {
            'sync_delay_us': self.sync_offset / self.app.sample_rate * 1e6,
            'frame_duration_us': self.measured_pri_samples / self.app.sample_rate * 1e6,
            'time_per_sample_us': 1e6 / self.app.sample_rate,
            'sync_offset_samples': self.sync_offset,
            'frame_samples': self.measured_pri_samples
        }
    
    def sync_rx_data(self, rx_data):
        """Synchronize RX data into aligned frames with proper bounds checking"""
        if not self.sync_active or not self.calibrated:
            return None
        
        try:
            # Validate input data
            if rx_data is None or len(rx_data) == 0:
                if self.app.debug_mode:
                    print("⚠ Empty or invalid RX data received for synchronization")
                return None
            
            # Convert to numpy array if needed and ensure proper shape
            if not isinstance(rx_data, np.ndarray):
                rx_data = np.array(rx_data)
            
            # Ensure data is at least 1D
            if rx_data.ndim == 0:
                rx_data = np.array([rx_data])
            
            # Apply sync offset with bounds checking
            sync_offset = max(0, min(self.sync_offset, len(rx_data) - 1))
            
            if sync_offset >= len(rx_data):
                if self.app.debug_mode:
                    print(f"⚠ Sync offset ({sync_offset}) exceeds data length ({len(rx_data)})")
                return None
            
            aligned_data = rx_data[sync_offset:]
            
            # Ensure we have enough data for at least one frame
            if len(aligned_data) < self.measured_pri_samples:
                if self.app.debug_mode:
                    print(f"⚠ Insufficient data for frame: {len(aligned_data)} < {self.measured_pri_samples}")
                return None
            
            # Segment into frames
            num_frames = len(aligned_data) // self.measured_pri_samples
            if num_frames == 0:
                return None
            
            frames = []
            for i in range(num_frames):
                start_idx = i * self.measured_pri_samples
                end_idx = start_idx + self.measured_pri_samples
                
                # Bounds check for frame extraction
                if end_idx > len(aligned_data):
                    break  # Skip incomplete frames
                
                frame = aligned_data[start_idx:end_idx]
                frames.append(frame)
            
            if len(frames) == 0:
                return None
            
            aligned_frames = np.array(frames)
            
            # Store in buffer for access
            frame_info = {
                'frames': aligned_frames,
                'timestamp': time.time(),
                'num_frames': len(frames),
                'frame_samples': self.measured_pri_samples
            }
            self.aligned_frames_buffer.append(frame_info)
            
            return aligned_frames
            
        except IndexError as e:
            if self.app.debug_mode:
                print(f"⚠ Index error in frame sync: {e}")
                print(f"  RX data shape: {rx_data.shape if hasattr(rx_data, 'shape') else 'unknown'}")
                print(f"  Sync offset: {self.sync_offset}")
            return None
        except Exception as e:
            if self.app.debug_mode:
                print(f"⚠ Frame sync error: {e}")
            return None
    
    def monitor_sync_quality(self, rx_data):
        """Monitor synchronization quality in real-time"""
        if not self.sync_active or not self.calibrated:
            return None
        
        # Check if reference pulse is available
        if self.reference_pulse is None:
            if self.app.debug_mode:
                print("⚠ Sync monitor error: No reference pulse available")
            return None
            
        # Validate input data
        if rx_data is None or len(rx_data) == 0:
            if self.app.debug_mode:
                print("⚠ Sync monitor error: Invalid RX data")
            return None
        
        current_time = time.time()
        if current_time - self.last_sync_check < self.sync_check_interval:
            return None
        
        self.last_sync_check = current_time
        
        try:
            # Quick sync check around expected position
            search_window = 50  # ±50 samples
            expected_peak = self.sync_offset
            
            # Bounds checking for search window
            start_idx = max(0, expected_peak - search_window)
            end_idx = min(len(rx_data) - len(self.reference_pulse), 
                         expected_peak + search_window)
            
            if end_idx <= start_idx or start_idx >= len(rx_data):
                return None
            
            # Ensure we have enough data for correlation
            search_end = min(end_idx + len(self.reference_pulse), len(rx_data))
            if search_end <= start_idx:
                return None
            
            # Correlation in search window with bounds checking
            search_data = rx_data[start_idx:search_end]
            
            if len(search_data) < len(self.reference_pulse):
                return None
            
            correlation = np.correlate(search_data, self.reference_pulse, mode='valid')
            
            if len(correlation) == 0:
                return None
            
            # Normalize correlation with bounds checking
            search_norm_len = min(len(correlation), len(search_data))
            correlation_norm = np.abs(correlation) / (
                np.linalg.norm(search_data[:search_norm_len]) * np.linalg.norm(self.reference_pulse) + 1e-10
            )
            
            # Find peak in window
            peak_idx = np.argmax(correlation_norm)
            peak_position = start_idx + peak_idx
            correlation_strength = np.max(correlation_norm)
            
            # Calculate drift
            sync_drift = peak_position - expected_peak
            
            # Update metrics
            self.correlation_strength = correlation_strength
            
            # Quality assessment
            drift_quality = max(0, 1 - abs(sync_drift) / search_window)
            strength_quality = min(1, correlation_strength / self.min_correlation_strength)
            self.sync_quality = (drift_quality + strength_quality) / 2
            
            # Store in history
            sync_status = {
                'timestamp': current_time,
                'sync_drift': sync_drift,
                'correlation_strength': correlation_strength,
                'sync_quality': self.sync_quality,
                'status': self._assess_sync_status()
            }
            self.sync_history.append(sync_status)
            
            if self.app.debug_mode and len(self.sync_history) % 10 == 0:
                print(f"🔍 Sync Monitor: {sync_status['status']} "
                      f"(drift: {sync_drift:+d}, corr: {correlation_strength:.3f})")
            
            return sync_status
            
        except Exception as e:
            if self.app.debug_mode:
                print(f"⚠ Sync monitor error: {e}")
            return None
    
    def _assess_sync_status(self):
        """Assess current synchronization status"""
        # Safely handle potential None values
        correlation_strength = self.correlation_strength if self.correlation_strength is not None else 0.0
        sync_quality = self.sync_quality if self.sync_quality is not None else 0.0
        
        if correlation_strength < self.min_correlation_strength:
            return "WEAK_SIGNAL"
        elif sync_quality > 0.8:
            return "EXCELLENT"
        elif sync_quality > 0.6:
            return "GOOD"
        elif sync_quality > 0.4:
            return "FAIR"
        else:
            return "POOR"
    
    def calculate_target_range(self, echo_delay_samples):
        """Calculate target range from echo delay in samples"""
        if not self.calibrated:
            return None
        
        try:
            # Convert samples to time
            echo_delay_us = echo_delay_samples * self.frame_timing_info['time_per_sample_us']
            
            # Calculate range (c/2 for round trip)
            range_meters = (echo_delay_us * 1e-6 * self.app.c) / 2
            
            return range_meters
            
        except Exception as e:
            if self.app.debug_mode:
                print(f"⚠ Range calculation error: {e}")
            return None
    
    def get_latest_aligned_frames(self):
        """Get the most recent aligned frames"""
        if not self.aligned_frames_buffer:
            return None
        return self.aligned_frames_buffer[-1]
    
    def get_sync_status(self):
        """Get current synchronization status"""
        if not self.sync_active:
            return {
                'active': False,
                'calibrated': self.calibrated,
                'status': 'INACTIVE',
                'correlation_strength': 0.0,
                'sync_quality': 0.0,
                'frame_timing': None
            }
        
        return {
            'active': self.sync_active,
            'calibrated': self.calibrated,
            'sync_offset': self.sync_offset if self.sync_offset is not None else 0,
            'measured_pri_samples': self.measured_pri_samples if self.measured_pri_samples is not None else 0,
            'correlation_strength': self.correlation_strength if self.correlation_strength is not None else 0.0,
            'sync_quality': self.sync_quality if self.sync_quality is not None else 0.0,
            'status': self._assess_sync_status(),
            'frame_timing': self.frame_timing_info.copy() if self.frame_timing_info else None
        }
    
    def print_status(self):
        """Print detailed synchronization status"""
        status = self.get_sync_status()
        
        if not status['active']:
            print("🔴 Frame Synchronizer: INACTIVE")
            return
        
        status_icons = {
            "EXCELLENT": "🟢",
            "GOOD": "🟡", 
            "FAIR": "🟠",
            "POOR": "🔴",
            "WEAK_SIGNAL": "⚫"
        }
        
        icon = status_icons.get(status['status'], '❓')
        print(f"{icon} Frame Sync: {status['status']}")
        
        if status['calibrated']:
            if status['frame_timing'] is not None:
                print(f"  Sync delay: {status['frame_timing']['sync_delay_us']:.2f} µs")
                print(f"  Frame duration: {status['frame_timing']['frame_duration_us']:.1f} µs")
            else:
                print(f"  Sync delay: {self.sync_offset/self.app.sample_rate*1e6:.2f} µs")
                print(f"  Frame duration: {self.measured_pri_samples/self.app.sample_rate*1e6:.1f} µs")
            
            # Safely handle correlation_strength and sync_quality
            correlation_str = status.get('correlation_strength', 0.0)
            quality_val = status.get('sync_quality', 0.0)
            print(f"  Correlation: {correlation_str:.3f}")
            print(f"  Quality: {quality_val:.1%}")
        else:
            print("  Status: Not calibrated")
    
    def reset_synchronization(self):
        """Reset synchronization state"""
        print("🔄 Resetting frame synchronization...")
        
        self.sync_active = False
        self.calibrated = False
        self.sync_offset = None
        self.measured_pri_samples = None
        self.correlation_strength = 0.0
        self.sync_quality = 0.0
        
        # Clear buffers
        self.sync_history.clear()
        self.correlation_history.clear()
        self.aligned_frames_buffer.clear()
        self.frame_timing_info.clear()
        
        print("✓ Synchronization reset complete")
