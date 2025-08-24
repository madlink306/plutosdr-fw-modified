#!/usr/bin/env python3
"""
Integration Test for Tx/Rx Synchronization
==========================================

This test integrates with the existing modular LFM application to test
Tx/Rx synchronization using cross-correlation analysis.

This test can be run standalone or integrated with the main application.
"""

import numpy as np
import matplotlib.pyplot as plt
from scipy import signal
import time
import sys
import os

# Import from the modular application
try:
    from signal_processing import SignalProcessor
    from plutosdr_control import PlutoSDRController
    from data_management import DataManager
except ImportError:
    print("❌ Cannot import modules - make sure you're in the lfm_plutosdr directory")
    sys.exit(1)

class SyncTester:
    def __init__(self, app_config=None):
        """Initialize sync tester with application configuration"""
        self.config = app_config or self._default_config()
        
        # Create module instances
        self.signal_proc = SignalProcessor(self)
        self.sdr_control = PlutoSDRController(self)
        self.data_mgr = DataManager(self)
        
        # Test parameters
        self.test_duration = 5.0  # seconds
        self.correlation_threshold = 0.2
        self.sync_results = {}
        
        print("🔧 Sync Tester initialized with modular components")

    def _default_config(self):
        """Default configuration matching the main app"""
        return {
            'sample_rate': 40e6,
            'center_freq': 5.6e9,
            'bandwidth': 15e6,
            'rf_bandwidth': 30e6,
            'pulse_width': 2e-6,
            'pri': 51e-6,
            'tx_gain': -20,
            'rx_gain': 50,
            'window_function': 'hanning',
            'max_amplitude': 0.5,
            'debug_mode': True,
            'current_pulse_type': 'Long',
            'alternating_mode': False,
            'transmit_enabled': True
        }

    @property
    def sample_rate(self):
        return self.config['sample_rate']
    
    @property
    def center_freq(self):
        return self.config['center_freq']
    
    @property
    def bandwidth(self):
        return self.config['bandwidth']
    
    @property
    def rf_bandwidth(self):
        return self.config['rf_bandwidth']
    
    @property
    def current_pulse_type(self):
        return self.config['current_pulse_type']
    
    @property
    def window_function(self):
        return self.config['window_function']
    
    @property
    def max_amplitude(self):
        return self.config['max_amplitude']
    
    @property
    def debug_mode(self):
        return self.config['debug_mode']

    def setup_pulse_config(self):
        """Setup pulse configuration"""
        self.pulse_configs = {
            "Short": {
                "chirp_duration": 0.3e-6,
                "pri": 6e-6,
                "samples_pulse": int(0.3e-6 * self.sample_rate),
                "samples_pri": int(6e-6 * self.sample_rate)
            },
            "Long": {
                "chirp_duration": 2e-6,
                "pri": 51e-6,
                "samples_pulse": int(2e-6 * self.sample_rate),
                "samples_pri": int(51e-6 * self.sample_rate)
            }
        }

    def test_correlation_sync(self, num_captures=10):
        """Test Tx/Rx synchronization using correlation"""
        print("\n🎯 Starting Tx/Rx Synchronization Test")
        print("=" * 50)
        
        self.setup_pulse_config()
        
        try:
            # Initialize SDR
            try:
                self.sdr_control.initialize()
                print("✅ SDR initialized successfully")
            except Exception as e:
                print(f"❌ Failed to initialize SDR: {e}")
                return False
            
            # Get current pulse configuration
            current_config = self.pulse_configs[self.current_pulse_type]
            pulse_samples = current_config["samples_pulse"]
            pri_samples = current_config["samples_pri"]
            
            print(f"📡 Using {self.current_pulse_type} pulse:")
            print(f"  Pulse: {pulse_samples} samples ({current_config['chirp_duration']*1e6:.1f} µs)")
            print(f"  PRI: {pri_samples} samples ({current_config['pri']*1e6:.1f} µs)")
            
            # Generate reference pulse
            reference_pulse = self.signal_proc.generate_lfm_pulse(pulse_samples, self.bandwidth)
            
            # Create Tx signal
            tx_signal = self.signal_proc.create_pulse_train(self.current_pulse_type)
            
            # Setup capture parameters
            capture_pri_count = 15
            rx_buffer_size = pri_samples * capture_pri_count
            
            print(f"📥 Capture setup:")
            print(f"  Buffer size: {rx_buffer_size} samples")
            print(f"  Capture PRIs: {capture_pri_count}")
            print(f"  Expected duration: {rx_buffer_size/self.sample_rate*1e3:.1f} ms")
            
            # Configure SDR for synchronized capture
            self.sdr_control.sdr.rx_buffer_size = rx_buffer_size
            self.sdr_control.configure_tx_parameters(
                gain=self.config['tx_gain'],
                cyclic=True
            )
            self.sdr_control.configure_rx_parameters(
                gain=self.config['rx_gain']
            )
            
            correlation_results = []
            sync_offsets = []
            
            for capture_idx in range(num_captures):
                print(f"\n📊 Capture {capture_idx + 1}/{num_captures}")
                
                # Start transmission
                self.sdr_control.start_transmission(tx_signal)
                time.sleep(0.2)  # Let transmission stabilize
                
                # Capture RX data
                rx_data = self.sdr_control.sdr.rx()
                
                print(f"  RX samples: {len(rx_data)}")
                print(f"  RX power: {np.mean(np.abs(rx_data)**2):.2e}")
                print(f"  RX peak: {np.max(np.abs(rx_data)):.3f}")
                
                # Perform cross-correlation
                correlation = np.correlate(rx_data, reference_pulse, mode='valid')
                correlation_norm = np.abs(correlation) / (np.linalg.norm(rx_data[:len(correlation)]) * np.linalg.norm(reference_pulse))
                
                # Find peaks
                peak_height = np.max(correlation_norm) * self.correlation_threshold
                peaks, _ = signal.find_peaks(correlation_norm, 
                                           height=peak_height,
                                           distance=pri_samples//2)
                
                print(f"  Correlation peaks: {len(peaks)}")
                if len(peaks) > 0:
                    primary_peak = peaks[0]
                    sync_offset = primary_peak
                    sync_delay_us = sync_offset / self.sample_rate * 1e6
                    
                    print(f"  Primary peak: {primary_peak} samples ({sync_delay_us:.2f} µs)")
                    
                    # Validate peak spacing
                    if len(peaks) > 1:
                        peak_distances = np.diff(peaks)
                        avg_distance = np.mean(peak_distances)
                        expected_distance = pri_samples
                        distance_error = abs(avg_distance - expected_distance)
                        
                        print(f"  Peak spacing: {avg_distance:.1f} samples (expected: {expected_distance})")
                        print(f"  Spacing error: {distance_error:.1f} samples ({distance_error/self.sample_rate*1e6:.2f} µs)")
                    
                    correlation_results.append({
                        'correlation': correlation_norm,
                        'peaks': peaks,
                        'sync_offset': sync_offset,
                        'sync_delay_us': sync_delay_us,
                        'peak_count': len(peaks),
                        'rx_power': np.mean(np.abs(rx_data)**2)
                    })
                    sync_offsets.append(sync_offset)
                else:
                    print("  ❌ No correlation peaks found")
                
                # Stop transmission for this capture
                self.sdr_control.stop_transmission()
                time.sleep(0.1)
            
            # Analyze results
            self._analyze_sync_results(correlation_results, sync_offsets, reference_pulse, current_config)
            
            return True
            
        except Exception as e:
            print(f"❌ Test error: {e}")
            import traceback
            traceback.print_exc()
            return False
        
        finally:
            try:
                self.sdr_control.stop_transmission()
            except:
                pass

    def _analyze_sync_results(self, results, sync_offsets, reference_pulse, pulse_config):
        """Analyze synchronization test results"""
        print(f"\n📊 Synchronization Analysis")
        print("=" * 40)
        
        if not results:
            print("❌ No valid results to analyze")
            return
        
        # Calculate statistics
        valid_offsets = [offset for offset in sync_offsets if offset is not None]
        
        if valid_offsets:
            mean_offset = np.mean(valid_offsets)
            std_offset = np.std(valid_offsets)
            mean_delay_us = mean_offset / self.sample_rate * 1e6
            std_delay_us = std_offset / self.sample_rate * 1e6
            
            print(f"📈 Offset Statistics:")
            print(f"  Valid measurements: {len(valid_offsets)}/{len(results)}")
            print(f"  Mean offset: {mean_offset:.1f} ± {std_offset:.1f} samples")
            print(f"  Mean delay: {mean_delay_us:.2f} ± {std_delay_us:.2f} µs")
            print(f"  Consistency: {100*(1-std_offset/mean_offset if mean_offset > 0 else 0):.1f}%")
        
        # Peak detection statistics
        peak_counts = [r['peak_count'] for r in results]
        avg_peaks = np.mean(peak_counts)
        expected_peaks = 15  # Based on capture_pri_count
        
        print(f"📡 Peak Detection:")
        print(f"  Average peaks found: {avg_peaks:.1f}")
        print(f"  Expected peaks: {expected_peaks}")
        print(f"  Detection rate: {100*avg_peaks/expected_peaks:.1f}%")
        
        # Power analysis
        rx_powers = [r['rx_power'] for r in results]
        avg_power = np.mean(rx_powers)
        power_variation = np.std(rx_powers) / avg_power * 100 if avg_power > 0 else 0
        
        print(f"🔋 Power Analysis:")
        print(f"  Average RX power: {avg_power:.2e}")
        print(f"  Power variation: {power_variation:.1f}%")
        
        # Store results for plotting
        self.sync_results = {
            'results': results,
            'sync_offsets': valid_offsets,
            'reference_pulse': reference_pulse,
            'pulse_config': pulse_config,
            'mean_offset': mean_offset if valid_offsets else 0,
            'std_offset': std_offset if valid_offsets else 0,
            'detection_rate': avg_peaks/expected_peaks if expected_peaks > 0 else 0
        }
        
        # Generate plots
        self._plot_sync_analysis()

    def _plot_sync_analysis(self):
        """Plot synchronization analysis results"""
        if not self.sync_results:
            return
        
        print("📊 Generating analysis plots...")
        
        fig, axes = plt.subplots(2, 2, figsize=(12, 8))
        fig.suptitle('Tx/Rx Synchronization Analysis', fontsize=14, fontweight='bold')
        
        # 1. Sync offset distribution
        ax1 = axes[0, 0]
        if self.sync_results['sync_offsets']:
            ax1.hist(self.sync_results['sync_offsets'], bins=20, alpha=0.7, edgecolor='black')
            ax1.axvline(self.sync_results['mean_offset'], color='red', linestyle='--', 
                       label=f'Mean: {self.sync_results["mean_offset"]:.1f}')
            ax1.set_xlabel('Sync Offset (samples)')
            ax1.set_ylabel('Count')
            ax1.set_title('Sync Offset Distribution')
            ax1.legend()
            ax1.grid(True, alpha=0.3)
        
        # 2. Reference pulse
        ax2 = axes[0, 1]
        ref_pulse = self.sync_results['reference_pulse']
        t_pulse = np.arange(len(ref_pulse)) / self.sample_rate * 1e6
        ax2.plot(t_pulse, np.abs(ref_pulse), 'b-', label='Magnitude')
        ax2.set_xlabel('Time (µs)')
        ax2.set_ylabel('Amplitude')
        ax2.set_title('Reference LFM Pulse')
        ax2.grid(True, alpha=0.3)
        
        # 3. Example correlation
        ax3 = axes[1, 0]
        if self.sync_results['results']:
            example_corr = self.sync_results['results'][0]['correlation']
            corr_samples = np.arange(len(example_corr))
            ax3.plot(corr_samples, example_corr, 'g-', linewidth=1)
            
            # Mark peaks
            example_peaks = self.sync_results['results'][0]['peaks']
            if len(example_peaks) > 0:
                ax3.plot(example_peaks, example_corr[example_peaks], 'ro', markersize=6)
            
            ax3.set_xlabel('Sample Offset')
            ax3.set_ylabel('Correlation')
            ax3.set_title('Example Cross-Correlation')
            ax3.grid(True, alpha=0.3)
        
        # 4. Detection performance
        ax4 = axes[1, 1]
        results = self.sync_results['results']
        capture_indices = range(len(results))
        peak_counts = [r['peak_count'] for r in results]
        rx_powers = [r['rx_power'] for r in results]
        
        ax4_twin = ax4.twinx()
        line1 = ax4.plot(capture_indices, peak_counts, 'bo-', label='Peak Count')
        line2 = ax4_twin.plot(capture_indices, rx_powers, 'ro-', label='RX Power')
        
        ax4.set_xlabel('Capture Index')
        ax4.set_ylabel('Peak Count', color='blue')
        ax4_twin.set_ylabel('RX Power', color='red')
        ax4.set_title('Detection Performance')
        ax4.grid(True, alpha=0.3)
        
        # Combine legends
        lines1, labels1 = ax4.get_legend_handles_labels()
        lines2, labels2 = ax4_twin.get_legend_handles_labels()
        ax4.legend(lines1 + lines2, labels1 + labels2, loc='upper right')
        
        plt.tight_layout()
        
        # Save plot
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        filename = f"sync_test_results_{timestamp}.png"
        plt.savefig(filename, dpi=300, bbox_inches='tight')
        print(f"📁 Plot saved: {filename}")
        
        plt.show()

def main():
    """Main test function"""
    print("🔬 Modular Tx/Rx Synchronization Test")
    print("=" * 50)
    
    # Create tester instance
    tester = SyncTester()
    
    # Run synchronization test
    success = tester.test_correlation_sync(num_captures=5)
    
    if success:
        print("\n✅ Synchronization test completed successfully")
        
        # Print summary
        if tester.sync_results:
            results = tester.sync_results
            print(f"\n📋 Summary:")
            print(f"  Mean sync delay: {results['mean_offset']/tester.sample_rate*1e6:.2f} µs")
            print(f"  Sync consistency: {100*(1-results['std_offset']/results['mean_offset'] if results['mean_offset'] > 0 else 0):.1f}%")
            print(f"  Peak detection rate: {100*results['detection_rate']:.1f}%")
    else:
        print("\n❌ Synchronization test failed")
    
    return success

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
