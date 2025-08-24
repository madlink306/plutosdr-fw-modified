import numpy as np
import matplotlib.pyplot as plt
import threading
import queue
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache

class SignalProcessor:
    def __init__(self, app, enable_threading=False):
        self.app = app
        self.tx_waveform = None  # Initialize TX waveform attribute
        
        # Threading components for performance optimization (optional)
        self.enable_threading = enable_threading  # Accept parameter, default: disabled for GUI compatibility
        
        self._initialize_threading_components()
        
        if self.enable_threading:
            if getattr(self.app, 'debug_mode', False):
                print("[THREADING] Signal Processor initialized with 2 worker threads")
        else:
            if getattr(self.app, 'debug_mode', False):
                print("[SYNC] Signal Processor initialized (threading disabled for GUI compatibility)")
    
    def _initialize_threading_components(self):
        """Initialize or reinitialize threading components"""
        if self.enable_threading:
            self.processing_thread_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="SignalProc")
            self.fft_cache = {}  # Cache for FFT results
            self.waveform_cache = {}  # Cache for generated waveforms
            
            # Processing queues (smaller sizes to prevent blocking)
            self.fft_queue = queue.Queue(maxsize=3)
            self.plot_queue = queue.Queue(maxsize=2)
            
            # Threading control
            self.processing_active = True
            self.background_threads = []
            
            # Start background processing threads
            self._start_background_threads()
        else:
            # Initialize empty attributes for compatibility
            self.processing_thread_pool = None
            self.fft_cache = {}
            self.waveform_cache = {}
            self.fft_queue = None
            self.plot_queue = None
            self.processing_active = False
            self.background_threads = []
    
    def _start_background_threads(self):
        """Start background processing threads for improved performance"""
        if not self.enable_threading:
            return
            
        # FFT processing thread
        fft_thread = threading.Thread(target=self._fft_worker, name="FFT-Worker", daemon=True)
        fft_thread.start()
        self.background_threads.append(fft_thread)
        
        # Plot data preparation thread
        plot_thread = threading.Thread(target=self._plot_worker, name="Plot-Worker", daemon=True)
        plot_thread.start()
        self.background_threads.append(plot_thread)
    
    def _fft_worker(self):
        """Background thread for FFT processing"""
        while self.processing_active:
            try:
                # Get FFT task from queue with timeout
                task = self.fft_queue.get(timeout=1.0)
                if task is None:  # Shutdown signal
                    break
                
                signal_data, callback, task_id = task
                
                # Perform FFT calculation
                start_time = time.time()
                fft_result = np.fft.fftshift(np.fft.fft(signal_data))
                fft_freqs = np.fft.fftshift(np.fft.fftfreq(len(signal_data), 1/self.app.sample_rate))
                fft_magnitude = np.abs(fft_result)
                fft_power_db = 20 * np.log10(fft_magnitude + 1e-10)
                
                processing_time = time.time() - start_time
                
                # Cache result for future use
                cache_key = f"fft_{len(signal_data)}_{hash(signal_data.tobytes())}"
                self.fft_cache[cache_key] = {
                    'fft_result': fft_result,
                    'fft_freqs': fft_freqs,
                    'fft_magnitude': fft_magnitude,
                    'fft_power_db': fft_power_db,
                    'timestamp': time.time()
                }
                
                # Execute callback with results
                if callback:
                    callback({
                        'fft_result': fft_result,
                        'fft_freqs': fft_freqs,
                        'fft_magnitude': fft_magnitude,
                        'fft_power_db': fft_power_db,
                        'processing_time': processing_time,
                        'task_id': task_id
                    })
                
                self.fft_queue.task_done()
                
            except queue.Empty:
                continue
            except Exception as e:
                if self.app.debug_mode:
                    print(f"⚠ FFT worker error: {e}")
                continue
    
    def _plot_worker(self):
        """Background thread for plot data preparation"""
        while self.processing_active:
            try:
                # Get plot task from queue with timeout
                task = self.plot_queue.get(timeout=1.0)
                if task is None:  # Shutdown signal
                    break
                
                plot_type, data, callback = task
                
                start_time = time.time()
                
                if plot_type == "time_domain":
                    # Prepare time domain plot data
                    t = np.arange(len(data)) / self.app.sample_rate * 1e6  # microseconds
                    magnitude = np.abs(data)
                    real_part = np.real(data)
                    imag_part = np.imag(data)
                    phase = np.angle(data)
                    
                    plot_data = {
                        'time_us': t,
                        'magnitude': magnitude,
                        'real': real_part,
                        'imag': imag_part,
                        'phase': phase
                    }
                
                elif plot_type == "range_profile":
                    # Prepare range profile data
                    sample_indices = np.arange(len(data))
                    range_meters = self.calculate_range_from_samples(sample_indices)
                    range_km = range_meters / 1000.0
                    magnitude = np.abs(data)
                    magnitude_db = 20 * np.log10(magnitude + 1e-10)
                    
                    plot_data = {
                        'range_m': range_meters,
                        'range_km': range_km,
                        'magnitude': magnitude,
                        'magnitude_db': magnitude_db
                    }
                
                elif plot_type == "constellation":
                    # Prepare constellation diagram data
                    decimation = max(1, len(data) // 1000)  # Limit to 1000 points for performance
                    decimated_data = data[::decimation]
                    
                    plot_data = {
                        'real': np.real(decimated_data),
                        'imag': np.imag(decimated_data),
                        'magnitude': np.abs(decimated_data)
                    }
                
                else:
                    plot_data = {}
                
                processing_time = time.time() - start_time
                plot_data['processing_time'] = processing_time
                
                # Execute callback with results
                if callback:
                    callback(plot_data)
                
                self.plot_queue.task_done()
                
            except queue.Empty:
                continue
            except Exception as e:
                if self.app.debug_mode:
                    print(f"⚠ Plot worker error: {e}")
                continue
    
    def queue_fft_processing(self, signal_data, callback=None, task_id=None):
        """Queue FFT processing in background thread (if threading enabled)"""
        if not self.enable_threading or self.fft_queue is None:
            # Fallback to synchronous processing
            return self._process_fft_sync(signal_data, callback, task_id)
            
        try:
            if not self.fft_queue.full():
                self.fft_queue.put((signal_data.copy(), callback, task_id), block=False)
                return True
            else:
                if self.app.debug_mode:
                    print(f"[WARNING] FFT queue full, using synchronous processing")
                return self._process_fft_sync(signal_data, callback, task_id)
        except Exception as e:
            if self.app.debug_mode:
                print(f"[WARNING] Error queuing FFT task: {e}")
            return self._process_fft_sync(signal_data, callback, task_id)
    
    def _process_fft_sync(self, signal_data, callback, task_id):
        """Synchronous FFT processing fallback"""
        try:
            start_time = time.time()
            fft_result = np.fft.fftshift(np.fft.fft(signal_data))
            fft_freqs = np.fft.fftshift(np.fft.fftfreq(len(signal_data), 1/self.app.sample_rate))
            fft_magnitude = np.abs(fft_result)
            fft_power_db = 20 * np.log10(fft_magnitude + 1e-10)
            
            processing_time = time.time() - start_time
            
            if callback:
                callback({
                    'fft_result': fft_result,
                    'fft_freqs': fft_freqs,
                    'fft_magnitude': fft_magnitude,
                    'fft_power_db': fft_power_db,
                    'processing_time': processing_time,
                    'task_id': task_id
                })
            return True
        except Exception as e:
            if self.app.debug_mode:
                print(f"⚠ Synchronous FFT processing failed: {e}")
            return False
    
    def queue_plot_processing(self, plot_type, data, callback=None):
        """Queue plot data preparation in background thread (if threading enabled)"""
        if not self.enable_threading or self.plot_queue is None:
            # Fallback to synchronous processing
            return self._process_plot_sync(plot_type, data, callback)
            
        try:
            if not self.plot_queue.full():
                self.plot_queue.put((plot_type, data.copy(), callback), block=False)
                return True
            else:
                if self.app.debug_mode:
                    print("⚠ Plot queue full, using synchronous processing")
                return self._process_plot_sync(plot_type, data, callback)
        except Exception as e:
            if self.app.debug_mode:
                print(f"⚠ Error queuing plot task: {e}")
            return self._process_plot_sync(plot_type, data, callback)
    
    def _process_plot_sync(self, plot_type, data, callback):
        """Synchronous plot processing fallback"""
        try:
            start_time = time.time()
            
            # Process plot data synchronously (simplified)
            processed_data = data  # For now, just pass through
            
            processing_time = time.time() - start_time
            
            if callback:
                callback({
                    'plot_type': plot_type,
                    'data': processed_data,
                    'processing_time': processing_time
                })
            return True
        except Exception as e:
            if self.app.debug_mode:
                print(f"⚠ Synchronous plot processing failed: {e}")
            return False
    
    @lru_cache(maxsize=32)
    def _cached_lfm_pulse(self, pulse_width_samples, bandwidth, window_type, sample_rate):
        """Generate LFM pulse with caching for performance"""
        return self._generate_lfm_pulse_core(pulse_width_samples, bandwidth, window_type, sample_rate)
    
    def shutdown_threading(self):
        """Shutdown background threads gracefully"""
        if not self.enable_threading or self.processing_thread_pool is None:
            # No threading to shutdown
            return
            
        self.processing_active = False
        
        # Send shutdown signals to queues
        try:
            if self.fft_queue:
                self.fft_queue.put(None, timeout=1.0)
            if self.plot_queue:
                self.plot_queue.put(None, timeout=1.0)
        except:
            pass
        
        # Wait for threads to finish
        for thread in self.background_threads:
            thread.join(timeout=2.0)
        
        # Shutdown thread pool
        if self.processing_thread_pool:
            self.processing_thread_pool.shutdown(wait=True)
        
        if getattr(self.app, 'debug_mode', False):
            print("[SHUTDOWN] Signal processor threads shutdown complete")

    def generate_alternating_waveform(self):
        """Generate waveform based on current pulse mode settings using threading"""
        try:
            if self.app.alternating_mode:
                if self.enable_threading and self.processing_thread_pool:
                    # Use thread pool for parallel waveform generation
                    future_short = self.processing_thread_pool.submit(
                        self.create_transmission_pulse_train, "Short"
                    )
                    future_long = self.processing_thread_pool.submit(
                        self.create_transmission_pulse_train, "Long"
                    )
                    
                    # Wait for both pulses to complete
                    short_pulse_train = future_short.result(timeout=5.0)
                    long_pulse_train = future_long.result(timeout=5.0)
                else:
                    # Synchronous generation when threading is disabled
                    short_pulse_train = self.create_transmission_pulse_train("Short")
                    long_pulse_train = self.create_transmission_pulse_train("Long")
                
                # Calculate minimum buffer size requirements
                total_samples = len(short_pulse_train) + len(long_pulse_train)
                
                # Ensure minimum buffer size of 8192 samples by repeating
                repeats_needed = max(1, 8192 // total_samples)
                
                # Build alternating waveform using vectorized operations
                waveform_list = []
                for i in range(repeats_needed):
                    waveform_list.extend([short_pulse_train, long_pulse_train])
                
                waveform = np.concatenate(waveform_list)
                
                # Store the generated waveform
                self.tx_waveform = waveform
                
                if getattr(self.app, 'debug_mode', False):
                    print(f"⚡ Generated alternating waveform using threading: {len(waveform)} samples")
                    print(f"  Short pulse: {len(short_pulse_train)} samples")
                    print(f"  Long pulse: {len(long_pulse_train)} samples")
                    print(f"  Total repeats: {repeats_needed}")
            else:
                # Generate only the current pulse type
                current_pulse_train = self.create_transmission_pulse_train(self.app.current_pulse_type)
                
                # Calculate minimum buffer size requirements
                repeats_needed = max(1, 8192 // len(current_pulse_train))
                
                # Build single-type waveform using vectorized operations
                waveform = np.tile(current_pulse_train, repeats_needed)
                
                # Store the generated waveform
                self.tx_waveform = waveform
                
                if getattr(self.app, 'debug_mode', False):
                    print(f"⚡ Generated {self.app.current_pulse_type} pulse waveform: {len(waveform)} samples")
                    print(f"  {self.app.current_pulse_type} pulse: {len(current_pulse_train)} samples")
                    print(f"  Total repeats: {repeats_needed}")
            
            return waveform
            
        except Exception as e:
            print(f"Failed to generate waveform: {e}")
            # Fallback to simple test waveform
            print("Using fallback test waveform")
            waveform = np.ones(8192, dtype=complex) * 0.5
            self.tx_waveform = waveform
            return waveform

    def create_transmission_pulse_train(self, pulse_type):
        """Create a pulse train for transmission"""
        try:
            if self.app.debug_mode:
                print(f"🔍 Debug: Creating {pulse_type} pulse train...")
            
            config = self.app.pulse_configs[pulse_type]
            pulse_samples = config["samples_pulse"]
            pri_samples = config["samples_pri"]
            if self.app.debug_mode:
                print(f"🔍 Debug: {pulse_type} config - pulse_samples: {pulse_samples}, pri_samples: {pri_samples}")
            
            # Generate LFM pulse
            if self.app.debug_mode:
                print(f"🔍 Debug: Generating LFM pulse for {pulse_type}...")
            lfm_pulse = self.generate_lfm_pulse(pulse_samples, self.app.bandwidth)
            if self.app.debug_mode:
                print(f"🔍 Debug: LFM pulse generated: {len(lfm_pulse)} samples")
            
            # Create PRI signal (filled with zeros initially)
            pri_signal = np.zeros(pri_samples, dtype=complex)
            
            # Calculate pulse start delay (adjust for pulse type)
            pulse_start_delay = getattr(self.app, 'pulse_start_delay', 50e-6)
            
            # For long pulses, reduce the delay to fit within the PRI
            if pulse_type == "Long":
                # Ensure pulse fits within PRI with some margin
                max_delay_samples = pri_samples - pulse_samples - 100  # Leave 100 sample margin
                max_delay_time = max_delay_samples / self.app.sample_rate
                pulse_start_delay = min(pulse_start_delay, max_delay_time)
                if self.app.debug_mode:
                    print(f"🔍 Debug: Adjusted delay for Long pulse: {pulse_start_delay*1e6:.1f} µs")
            
            pulse_start_delay_samples = int(pulse_start_delay * self.app.sample_rate)
            if self.app.debug_mode:
                print(f"🔍 Debug: Pulse start delay: {pulse_start_delay_samples} samples ({pulse_start_delay*1e6:.1f} µs)")
            
            # Place pulse in the PRI window
            pulse_start = pulse_start_delay_samples
            pulse_end = pulse_start + pulse_samples
            
            if pulse_end <= pri_samples:
                pri_signal[pulse_start:pulse_end] = lfm_pulse
                if self.app.debug_mode:
                    print(f"🔍 Debug: Pulse placed from {pulse_start} to {pulse_end}")
            else:
                # If pulse doesn't fit, truncate it
                available_samples = pri_samples - pulse_start
                if available_samples > 0:
                    pri_signal[pulse_start:] = lfm_pulse[:available_samples]
                    if self.app.debug_mode:
                        print(f"🔍 Debug: Pulse truncated to {available_samples} samples")
            
            # Apply amplitude scaling
            max_amplitude = getattr(self.app, 'max_amplitude', 0.5)
            pri_signal = pri_signal * max_amplitude
            if self.app.debug_mode:
                print(f"🔍 Debug: Amplitude scaling applied: {max_amplitude}")
            
            if self.app.debug_mode:
                print(f"🔍 Debug: {pulse_type} pulse train completed: {len(pri_signal)} samples")
            return pri_signal
            
        except Exception as e:
            print(f"[ERROR] Failed to create {pulse_type} pulse train: {e}")
            import traceback
            print(f"[TRACEBACK] {traceback.format_exc()}")
            return np.zeros(1024, dtype=complex)  # Return minimal signal

    def generate_lfm_pulse(self, pulse_width_samples, bandwidth):
        """Generate LFM pulse with caching and threading optimization"""
        # Create cache key
        cache_key = (pulse_width_samples, bandwidth, self.app.window_function.lower(), 
                    getattr(self.app, 'chebyshev_attenuation', 40))
        
        # Check cache first
        if cache_key in self.waveform_cache:
            cached_result = self.waveform_cache[cache_key]
            if time.time() - cached_result['timestamp'] < 300:  # 5 minute cache validity
                if self.app.debug_mode:
                    print(f"⚡ Using cached LFM pulse: {pulse_width_samples} samples")
                return cached_result['waveform']
        
        # Generate new waveform
        lfm_signal = self._cached_lfm_pulse(
            pulse_width_samples, bandwidth, 
            self.app.window_function.lower(), self.app.sample_rate
        )
        
        # Cache the result
        self.waveform_cache[cache_key] = {
            'waveform': lfm_signal.copy(),
            'timestamp': time.time()
        }
        
        # Debug plotting in background if enabled
        if getattr(self.app, 'debug_mode', False):
            # Queue debug plotting in background thread
            self.processing_thread_pool.submit(
                self._plot_lfm_debug_threaded, 
                lfm_signal, pulse_width_samples, bandwidth
            )
        
        return lfm_signal
    
    def _generate_lfm_pulse_core(self, pulse_width_samples, bandwidth, window_type, sample_rate):
        """Core LFM pulse generation (used by cached version)"""
        # Generate time array
        t = np.arange(pulse_width_samples, dtype=np.float32) / sample_rate
        
        # Calculate chirp parameters
        f_start = -bandwidth / 2
        f_end = bandwidth / 2
        chirp_rate = (f_end - f_start) / (pulse_width_samples / sample_rate)
        
        # Calculate phase using vectorized operations
        phase = 2 * np.pi * (f_start * t + 0.5 * chirp_rate * t**2)
        
        # Generate window function
        if window_type == 'hanning':
            window = np.hanning(pulse_width_samples)
        elif window_type == 'hamming':
            window = np.hamming(pulse_width_samples)
        elif window_type == 'blackman':
            window = np.blackman(pulse_width_samples)
        elif window_type == 'chebyshev':
            window = self.generate_chebyshev_window(pulse_width_samples, 
                                                  getattr(self.app, 'chebyshev_attenuation', 40))
        else:
            window = np.ones(pulse_width_samples, dtype=np.float32)
        
        # Generate complex LFM signal
        lfm_signal = np.exp(1j * phase, dtype=np.complex64)
        
        return lfm_signal
    
    def _plot_lfm_debug_threaded(self, lfm_signal, pulse_width_samples, bandwidth):
        """Threaded version of LFM debug plotting to avoid blocking main thread"""
        try:
            t = np.arange(len(lfm_signal)) / self.app.sample_rate
            instantaneous_freq = np.gradient(np.unwrap(np.angle(lfm_signal))) * self.app.sample_rate / (2 * np.pi)
            
            # Calculate phase and window for plotting
            phase = np.angle(lfm_signal)
            window = np.abs(lfm_signal)  # Use magnitude as window approximation
            
            # Call the original plotting function in background
            self._plot_lfm_debug(lfm_signal, t, instantaneous_freq, window, phase, bandwidth, pulse_width_samples)
            
        except Exception as e:
            if self.app.debug_mode:
                print(f"⚠ Threaded LFM debug plotting failed: {e}")

    def _plot_lfm_debug(self, lfm_signal, t, instantaneous_freq, window, phase, bandwidth, pulse_width_samples):
        """Create debug plots for LFM pulse generation verification"""
        try:
            # Create a new figure with subplots
            fig, axes = plt.subplots(2, 3, figsize=(15, 10))
            fig.suptitle(f'LFM Pulse Debug - {pulse_width_samples} samples, {bandwidth/1e6:.1f} MHz BW', fontsize=14)
            
            # Plot 1: Real and Imaginary parts
            axes[0, 0].plot(t * 1e6, np.real(lfm_signal), 'b-', label='Real', linewidth=1)
            axes[0, 0].plot(t * 1e6, np.imag(lfm_signal), 'r-', label='Imaginary', linewidth=1)
            axes[0, 0].set_xlabel('Time (µs)')
            axes[0, 0].set_ylabel('Amplitude')
            axes[0, 0].set_title('LFM Signal - Real & Imaginary')
            axes[0, 0].legend()
            axes[0, 0].grid(True, alpha=0.3)
            
            # Plot 2: Magnitude and Phase
            axes[0, 1].plot(t * 1e6, np.abs(lfm_signal), 'g-', label='Magnitude', linewidth=1)
            axes[0, 1].set_xlabel('Time (µs)')
            axes[0, 1].set_ylabel('Magnitude')
            axes[0, 1].set_title('LFM Signal - Magnitude')
            axes[0, 1].grid(True, alpha=0.3)
            
            # Plot 3: Instantaneous Phase
            axes[0, 2].plot(t * 1e6, np.unwrap(phase), 'purple', linewidth=1)
            axes[0, 2].set_xlabel('Time (µs)')
            axes[0, 2].set_ylabel('Phase (radians)')
            axes[0, 2].set_title('LFM Signal - Unwrapped Phase')
            axes[0, 2].grid(True, alpha=0.3)
            
            # Plot 4: Instantaneous Frequency
            axes[1, 0].plot(t * 1e6, instantaneous_freq / 1e6, 'orange', linewidth=1)
            axes[1, 0].set_xlabel('Time (µs)')
            axes[1, 0].set_ylabel('Frequency (MHz)')
            axes[1, 0].set_title('LFM Signal - Instantaneous Frequency')
            axes[1, 0].grid(True, alpha=0.3)
            
            # Plot 5: Window Function
            axes[1, 1].plot(t * 1e6, window, 'brown', linewidth=1)
            axes[1, 1].set_xlabel('Time (µs)')
            axes[1, 1].set_ylabel('Window Amplitude')
            axes[1, 1].set_title(f'Window Function - {self.app.window_function}')
            axes[1, 1].grid(True, alpha=0.3)
            
            # Plot 6: Frequency Spectrum
            fft_signal = np.fft.fft(lfm_signal)
            fft_freq = np.fft.fftfreq(len(lfm_signal), 1/self.app.sample_rate)
            fft_magnitude = 20 * np.log10(np.abs(fft_signal) + 1e-10)
            
            # Plot only positive frequencies
            positive_freq_mask = fft_freq >= 0
            axes[1, 2].plot(fft_freq[positive_freq_mask] / 1e6, fft_magnitude[positive_freq_mask], 'cyan', linewidth=1)
            axes[1, 2].set_xlabel('Frequency (MHz)')
            axes[1, 2].set_ylabel('Magnitude (dB)')
            axes[1, 2].set_title('LFM Signal - Frequency Spectrum')
            axes[1, 2].grid(True, alpha=0.3)
            
            # Add bandwidth markers
            center_freq = 0  # Baseband signal
            bw_start = center_freq - bandwidth/2e6
            bw_end = center_freq + bandwidth/2e6
            axes[1, 2].axvline(bw_start, color='red', linestyle='--', alpha=0.7, label=f'BW: ±{bandwidth/2e6:.1f} MHz')
            axes[1, 2].axvline(bw_end, color='red', linestyle='--', alpha=0.7)
            axes[1, 2].legend()
            
            plt.tight_layout()
            plt.show(block=False)  # Non-blocking to allow continued execution
            
            # Print debug information
            print(f"🔍 LFM Pulse Debug Info:")
            print(f"  Duration: {pulse_width_samples/self.app.sample_rate*1e6:.2f} µs ({pulse_width_samples} samples)")
            print(f"  Bandwidth: {bandwidth/1e6:.1f} MHz")
            print(f"  Sample Rate: {self.app.sample_rate/1e6:.1f} MHz")
            print(f"  Window: {self.app.window_function}")
            print(f"  Max Magnitude: {np.max(np.abs(lfm_signal)):.3f}")
            print(f"  RMS Power: {np.sqrt(np.mean(np.abs(lfm_signal)**2)):.3f}")
            
        except Exception as e:
            print(f"⚠ LFM debug plotting failed: {e}")
            # Don't let plotting errors break signal generation

    def generate_chebyshev_window(self, N, attenuation_db):
        try:
            if N <= 0:
                return np.ones(1)
            if N == 1:
                return np.ones(1)
            attenuation_linear = 10**(attenuation_db / 20.0)
            beta = np.cosh(np.arccosh(attenuation_linear) / (N - 1))
            n = np.arange(N)
            if N % 2 == 0:
                M = N // 2
                k = np.arange(M)
                x = beta * np.cos(np.pi * k / N)
                T = np.ones_like(x)
                T = np.where(np.abs(x) <= 1, np.cos((N-1) * np.arccos(x)), np.cosh((N-1) * np.arccosh(np.abs(x))) * np.sign(x)**(N-1))
                W = np.zeros(N, dtype=complex)
                W[0] = T[0]
                if M > 1:
                    W[1:M] = T[1:M]
                    W[N-M+1:N] = T[M-1:0:-1]
                W[M] = T[M-1] if M < len(T) else T[-1]
            else:
                M = (N - 1) // 2
                k = np.arange(M + 1)
                x = beta * np.cos(np.pi * k / N)
                T = np.ones_like(x)
                T = np.where(np.abs(x) <= 1, np.cos((N-1) * np.arccos(x)), np.cosh((N-1) * np.arccosh(np.abs(x))) * np.sign(x)**(N-1))
                W = np.zeros(N, dtype=complex)
                W[0] = T[0]
                if M > 0:
                    W[1:M+1] = T[1:M+1]
                    W[N-M:N] = T[M:0:-1]
            w = np.real(np.fft.ifft(W))
            w = np.roll(w, N//2)
            w = w / np.max(w)
            w = np.abs(w)
            return w
        except Exception as e:
            print(f"⚠ Chebyshev window generation failed: {e}")
            return np.hanning(N)

    def create_pulse_train(self, pulse_type):
        config = self.app.pulse_configs[pulse_type]
        pulse_samples = config["samples_pulse"]
        pri_samples = config["samples_pri"]
        lfm_pulse = self.generate_lfm_pulse(pulse_samples, self.app.bandwidth)
        extended_pri_duration = 57e-6
        extended_pri_samples = int(extended_pri_duration * self.app.sample_rate)
        display_pri_samples = max(pri_samples, extended_pri_samples)
        pri_signal = np.zeros(display_pri_samples, dtype=complex)
        pulse_start_delay_samples = int(self.app.pulse_start_delay * self.app.sample_rate)
        pulse_start = pulse_start_delay_samples
        pulse_end = pulse_start + pulse_samples
        if pulse_end <= display_pri_samples:
            pri_signal[pulse_start:pulse_end] = lfm_pulse
        self.app.pulse_start_sample = pulse_start
        self.app.pulse_end_sample = pulse_end
        self.app.pri_total_samples = display_pri_samples
        self.app.actual_pri_samples = pri_samples
        pri_signal = pri_signal * self.app.max_amplitude
        if getattr(self.app, 'debug_mode', False):
            print(f"  Pulse train created - Type: {pulse_type}")
            print(f"    Pulse duration: {pulse_samples/self.app.sample_rate*1e6:.2f} µs ({pulse_samples} samples)")
            print(f"    Display PRI: {display_pri_samples/self.app.sample_rate*1e6:.2f} µs ({display_pri_samples} samples)")
            print(f"    Actual PRI: {pri_samples/self.app.sample_rate*1e6:.2f} µs ({pri_samples} samples)")
            print(f"    Pulse delay: {self.app.pulse_start_delay*1e6:.1f} µs")
        return pri_signal

    def update_display_signal(self):
        current_config = self.app.pulse_configs[self.app.current_pulse_type]
        self.app.lfm_signal = self.create_pulse_train(self.app.current_pulse_type)
        self.app.t = np.arange(len(self.app.lfm_signal)) / self.app.sample_rate

    def calculate_range_from_samples(self, sample_indices):
        time_from_rx_start = sample_indices / self.app.sample_rate
        round_trip_time = time_from_rx_start - self.app.pulse_start_delay
        range_meters = (round_trip_time * self.app.c) / 2
        range_meters = np.maximum(range_meters, 0)
        return range_meters

    def calculate_samples_from_range(self, range_meters):
        range_meters = np.array(range_meters, dtype=float)
        round_trip_time = (2 * range_meters) / self.app.c
        time_from_rx_start = round_trip_time + self.app.pulse_start_delay
        sample_indices = time_from_rx_start * self.app.sample_rate
        return sample_indices.astype(int)

    def analyze_received_data(self):
        if not self.app.rx_data_buffer:
            return None, None, None
        latest_data = self.app.rx_data_buffer[-1]['data']
        magnitude = np.abs(latest_data)
        phase = np.angle(latest_data)
        threshold = np.mean(magnitude) + 3 * np.std(magnitude)
        peaks = magnitude > threshold
        return magnitude, phase, peaks
