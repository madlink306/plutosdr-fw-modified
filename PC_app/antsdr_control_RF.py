#!/usr/bin/env python3
"""ANTSDR DMA GUI Control & Monitor (Clean Rebuild)

Features:
  - UDP command control (setup/start/stop, RF params)
  - Reception of fragmented data packets (driver protocol)
  - Reassembly of short (50 words) or long (400 words) frames
  - Zero‑padding of short frames to 400 words for uniform plotting
  - Fixed 400-cell plot (abs amplitude) with 30 fps target
  - Little-endian payload interpretation, network-order header parsing

Protocol Header (48 bytes, 12 x uint32 big-endian):
  start_marker, sequence_number, total_length, payload_length,
  frame_id, fragment_offset, fragment_count, fragment_index,
  frame_payload_total, missing_frame_count, checksum (CRC32 of fragment payload), end_marker.

Driver sets frame_payload_total = total payload bytes per frame (200 or 1600).
Missing_frame_count tracks total missing frames detected by DMA driver.
"""

import sys
import threading
import time
import socket
import struct
import binascii
import numpy as np
from datetime import datetime

try:
    import tkinter as tk
    from tkinter import ttk, messagebox, scrolledtext
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.animation import FuncAnimation
    from matplotlib.figure import Figure
except ImportError as e:
    print(f"Missing dependency: {e}")
    print("Install: pip install matplotlib numpy")
    sys.exit(1)

# ---------------- Protocol Constants ----------------
ANTSDR_PACKET_START_MARKER = 0xABCD1234
ANTSDR_PACKET_END_MARKER   = 0x5678DCBA
ANTSDR_PACKET_HEADER_SIZE  = 48   # 12 * 4 bytes
ALLOWED_PAYLOAD_WORDS = {50, 400}
VERIFY_FRAGMENT_CRC = True


class PacketHeader:
    """Parse 48-byte network-order header."""
    __slots__ = (
        'start_marker','sequence_number','total_length','payload_length',
        'frame_id','fragment_offset','fragment_count','fragment_index',
        'frame_payload_total','missing_frame_count','checksum','end_marker'
    )

    def __init__(self, data: bytes):
        if len(data) < ANTSDR_PACKET_HEADER_SIZE:
            raise ValueError("Header too short")
        (self.start_marker, self.sequence_number, self.total_length, self.payload_length,
         self.frame_id, self.fragment_offset, self.fragment_count, self.fragment_index,
         self.frame_payload_total, self.missing_frame_count, self.checksum, self.end_marker) = struct.unpack('>12I', data[:ANTSDR_PACKET_HEADER_SIZE])

    def valid(self) -> bool:
        return self.start_marker == ANTSDR_PACKET_START_MARKER and self.end_marker == ANTSDR_PACKET_END_MARKER


class Reassembler:
    """Collect fragments until a frame is complete."""
    def __init__(self):
        self.frames = {}  # frame_id -> record
        self.max_age = 5.0
        self._last_gc = time.time()

    def add(self, hdr: PacketHeader, payload: bytes):
        rec = self.frames.get(hdr.frame_id)
        if rec is None:
            rec = {
                'expected': hdr.fragment_count,
                'received': 0,
                'fragments': {},  # idx -> (offset, data)
                'ts': time.time(),
                'total': hdr.frame_payload_total
            }
            self.frames[hdr.frame_id] = rec
        if hdr.fragment_index not in rec['fragments']:
            rec['fragments'][hdr.fragment_index] = (hdr.fragment_offset, payload)
            rec['received'] += 1
        frame = None
        if rec['expected'] > 0 and rec['received'] == rec['expected']:
            ordered = sorted(rec['fragments'].values(), key=lambda x: x[0])
            frame = b''.join(p for _o, p in ordered)
            del self.frames[hdr.frame_id]
        now = time.time()
        if now - self._last_gc > 1.0:
            self._gc(now)
        return frame

    def _gc(self, now):
        stale = [fid for fid, rec in self.frames.items() if now - rec['ts'] > self.max_age]
        for fid in stale:
            del self.frames[fid]
        self._last_gc = now


class ANTSDRController:
    def __init__(self):
        # Network defaults
        self.device_ip = "192.168.1.12"
        self.device_control_port = 12346
        self.local_data_port = 12288
        self.local_ip = "0.0.0.0"

        # Frame sizing
        self.short_words = 50
        self.long_words = 400
        self.word_count_max = self.long_words
        self.current_payload_words = self.long_words

        # Frame buffer & state
        self.current_frame = np.zeros(self.word_count_max, dtype=np.uint32)
        self.frame_ready = False
        self.frame_counter = 0
        self.last_plotted_frame = -1
        self.plot_update_counter = 0
        self.frame_skip_threshold = 2
        self.buffer_lock = threading.Lock()

        # Reassembler & stats
        self.reassembler = Reassembler()
        self.packet_stats = {
            'packets_received': 0,
            'packets_valid': 0,
            'packets_invalid': 0,
            'fragments_received': 0,
            'frames_completed': 0,
            'crc_ok': 0,
            'crc_fail': 0
        }
        self._last_missing_count = 0  # Debug tracking for missing frame updates

        # Streaming control
        self.streaming = False
        self.running = True
        self.data_socket = None
        self.data_thread = None

        # High-level stats
        self.stats = {
            'frames_received': 0,
            'bytes_received': 0,
            'missing_frames_total': 0,
            'start_time': None,
            'last_frame_time': None
        }

        self.setup_gui()
        self.setup_data_socket()

    # ---------------- GUI Construction ----------------
    def setup_gui(self):
        self.root = tk.Tk()
        self.root.title("ANTSDR DMA Control & Monitor")
        self.root.geometry("1200x800")
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.create_connection_frame()
        self.create_control_frame()
        self.create_status_frame()
        self.create_plot_frame()
        self.create_log_frame()
        self.status_thread = threading.Thread(target=self.update_status_loop, daemon=True)
        self.status_thread.start()

    def create_connection_frame(self):
        frame = ttk.LabelFrame(self.root, text="Connection Settings", padding=5)
        frame.grid(row=0, column=0, columnspan=2, sticky="ew", padx=5, pady=5)
        ttk.Label(frame, text="Device IP:").grid(row=0, column=0, sticky="w")
        self.device_ip_var = tk.StringVar(value=self.device_ip)
        ttk.Entry(frame, textvariable=self.device_ip_var, width=15).grid(row=0, column=1, padx=5)
        ttk.Label(frame, text="Control Port:").grid(row=0, column=2, sticky="w")
        self.control_port_var = tk.StringVar(value=str(self.device_control_port))
        ttk.Entry(frame, textvariable=self.control_port_var, width=8).grid(row=0, column=3, padx=5)
        ttk.Label(frame, text="Data Port:").grid(row=0, column=4, sticky="w")
        self.data_port_var = tk.StringVar(value=str(self.local_data_port))
        ttk.Entry(frame, textvariable=self.data_port_var, width=8).grid(row=0, column=5, padx=5)
        ttk.Button(frame, text="Ping Device", command=self.ping_device).grid(row=0, column=6, padx=5)

    def create_control_frame(self):
        frame = ttk.LabelFrame(self.root, text="Streaming Control", padding=5)
        frame.grid(row=1, column=0, columnspan=2, sticky="ew", padx=5, pady=5)
        ttk.Label(frame, text="Mode:").grid(row=0, column=0, sticky="w")
        self.mode_var = tk.StringVar(value="0")
        mode_cb = ttk.Combobox(frame, textvariable=self.mode_var, width=12, state="readonly")
        mode_cb['values'] = ("0 - Real Data", "1 - Simulation")
        mode_cb.grid(row=0, column=1, padx=5)
        mode_cb.bind('<<ComboboxSelected>>', self.on_mode_change)
        ttk.Label(frame, text="Buffer Size:").grid(row=0, column=2, sticky="w")
        self.buffer_size_var = tk.StringVar(value="1608")
        size_cb = ttk.Combobox(frame, textvariable=self.buffer_size_var, width=10, state="readonly")
        size_cb['values'] = ("1608",)
        size_cb.grid(row=0, column=3, padx=5)
        self.dac_bypass_var = tk.BooleanVar()
        ttk.Checkbutton(frame, text="DAC Bypass", variable=self.dac_bypass_var, command=self.on_dac_bypass_change).grid(row=0, column=4, padx=5)
        self.pulse_mode_var = tk.BooleanVar()
        ttk.Checkbutton(frame, text="Pulse Mode", variable=self.pulse_mode_var, command=self.on_pulse_mode_change).grid(row=0, column=5, padx=5)
        self.tdd_mode_var = tk.BooleanVar()
        ttk.Checkbutton(frame, text="TDD Mode", variable=self.tdd_mode_var, command=self.on_tdd_mode_change).grid(row=0, column=6, padx=5)

        # Control buttons
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=2, column=0, columnspan=7, pady=8)
        self.setup_btn = ttk.Button(btn_frame, text="Setup Stream", command=self.setup_stream)
        self.setup_btn.grid(row=0, column=0, padx=5)
        self.start_btn = ttk.Button(btn_frame, text="Start Stream", command=self.start_stream)
        self.start_btn.grid(row=0, column=1, padx=5)
        self.stop_btn = ttk.Button(btn_frame, text="Stop Stream", command=self.stop_stream)
        self.stop_btn.grid(row=0, column=2, padx=5)
        self.stop_btn.config(state="disabled")
        ttk.Button(btn_frame, text="Get Status", command=self.get_device_status).grid(row=0, column=3, padx=5)
        ttk.Button(btn_frame, text="Reset Device", command=self.reset_device).grid(row=0, column=4, padx=5)

    def create_status_frame(self):
        frame = ttk.LabelFrame(self.root, text="Device Status", padding=5)
        frame.grid(row=2, column=0, sticky="nsew", padx=5, pady=5)
        self.device_status_var = tk.StringVar(value="Disconnected")
        self.stream_status_var = tk.StringVar(value="Stopped")
        self.mode_status_var = tk.StringVar(value="Unknown")
        self.frames_var = tk.StringVar(value="0")
        self.frame_rate_var = tk.StringVar(value="0 fps")
        self.data_rate_var = tk.StringVar(value="0 KB/s")
        self.missing_frames_var = tk.StringVar(value="0")
        self.plot_stats_var = tk.StringVar(value="Plot: 0")
        labels = [
            ("Device:", self.device_status_var),
            ("Stream:", self.stream_status_var),
            ("Mode:", self.mode_status_var),
            ("Frames:", self.frames_var),
            ("Frame Rate:", self.frame_rate_var),
            ("Data Rate:", self.data_rate_var),
            ("Missing Frames:", self.missing_frames_var),
            ("Plot Stats:", self.plot_stats_var),
        ]
        for i, (lbl, var) in enumerate(labels):
            ttk.Label(frame, text=lbl).grid(row=i, column=0, sticky="w")
            ttk.Label(frame, textvariable=var).grid(row=i, column=1, sticky="w")

    def create_plot_frame(self):
        frame = ttk.LabelFrame(self.root, text="Real-time Data Plot", padding=5)
        frame.grid(row=2, column=1, sticky="nsew", padx=5, pady=5)
        self.fig = Figure(figsize=(8, 6), dpi=100)
        self.ax1 = self.fig.add_subplot(111)
        self.ax1.set_title("Current Frame Data (400 Cells)")
        self.ax1.set_xlabel("Cell Number (0-399)")
        self.ax1.set_ylabel("Amplitude (abs)")
        self.ax1.grid(True)
        self.canvas = FigureCanvasTkAgg(self.fig, frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        ctrl = ttk.Frame(frame)
        ctrl.pack(fill=tk.X, pady=5)
        self.plot_enabled_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(ctrl, text="Enable Plotting", variable=self.plot_enabled_var).pack(side=tk.LEFT)
        ttk.Button(ctrl, text="Clear Buffer", command=self.clear_data_buffer).pack(side=tk.LEFT, padx=5)
        ttk.Button(ctrl, text="Save Frame", command=self.save_current_frame).pack(side=tk.LEFT, padx=5)
        ttk.Button(ctrl, text="Refresh Plot", command=self.manual_plot_update).pack(side=tk.LEFT, padx=5)
        self.cell_numbers = np.arange(self.word_count_max)
        self.line1, = self.ax1.plot(self.cell_numbers, np.zeros(self.word_count_max), 'b-', linewidth=1, label='Current Frame')
        self.ax1.set_xlim(0, self.word_count_max - 1)
        self.ax1.set_ylim(0, 65535)  # fixed range
        self.ax1.legend()
        self.ani = FuncAnimation(self.fig, self.update_plot, interval=33, blit=True, cache_frame_data=False)

    def create_log_frame(self):
        frame = ttk.LabelFrame(self.root, text="Log Messages", padding=5)
        frame.grid(row=3, column=0, columnspan=2, sticky="ew", padx=5, pady=5)
        self.log_text = scrolledtext.ScrolledText(frame, height=8, width=80)
        self.log_text.pack(fill=tk.BOTH, expand=True)
        self.root.grid_rowconfigure(2, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

    # ---------------- Utility ----------------
    def log_message(self, msg: str):
        ts = datetime.now().strftime('%H:%M:%S')
        line = f"[{ts}] {msg}\n"
        def _update():
            self.log_text.insert(tk.END, line)
            self.log_text.see(tk.END)
        self.root.after(0, _update)

    # ---------------- Networking ----------------
    def setup_data_socket(self):
        try:
            self.data_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.data_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.data_socket.bind((self.local_ip, self.local_data_port))
            self.data_socket.settimeout(1.0)
            self.log_message(f"Data socket listening on {self.local_data_port}")
        except Exception as e:
            self.log_message(f"Socket setup failed: {e}")

    def send_command(self, cmd: str):
        try:
            ip = self.device_ip_var.get()
            port = int(self.control_port_var.get())
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(3.0)
            s.sendto(cmd.encode(), (ip, port))
            resp, _ = s.recvfrom(1024)
            s.close()
            resp_s = resp.decode(errors='ignore').strip()
            self.log_message(f"Command: {cmd} -> {resp_s}")
            return resp_s
        except Exception as e:
            self.log_message(f"Command '{cmd}' failed: {e}")
            return None

    # ---------------- Control Actions ----------------
    def ping_device(self):
        r = self.send_command("ping")
        if r and "PONG" in r:
            self.device_status_var.set("Connected")
            messagebox.showinfo("Ping", "Device responded")
        else:
            self.device_status_var.set("Disconnected")
            messagebox.showerror("Ping", "No response")

    def setup_stream(self):
        try:
            tmp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            tmp.connect((self.device_ip_var.get(), 80))
            local_ip = tmp.getsockname()[0]
            tmp.close()
            port = int(self.data_port_var.get())
            size = int(self.buffer_size_var.get())
            cmd = f"setup_stream {local_ip} {port} {size}"
            r = self.send_command(cmd)
            if r and "OK" in r:
                self.setup_btn.config(state="disabled")
                self.start_btn.config(state="normal")
                messagebox.showinfo("Setup", "Stream setup OK")
            else:
                messagebox.showerror("Setup", "Failed")
        except Exception as e:
            messagebox.showerror("Setup", str(e))

    def start_stream(self):
        r = self.send_command("start_stream")
        if r and "OK" in r:
            self.streaming = True
            self.stats['start_time'] = time.time()
            self.data_thread = threading.Thread(target=self.data_receiver_thread, daemon=True)
            self.data_thread.start()
            self.start_btn.config(state="disabled")
            self.stop_btn.config(state="normal")
            self.stream_status_var.set("Streaming")
            messagebox.showinfo("Stream", "Started")
        else:
            messagebox.showerror("Stream", "Start failed")

    def stop_stream(self):
        self.streaming = False
        r = self.send_command("stop_stream")
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.setup_btn.config(state="normal")
        self.stream_status_var.set("Stopped")
        if r and "OK" in r:
            messagebox.showinfo("Stream", "Stopped")
        else:
            messagebox.showwarning("Stream", "Stop command issue")

    def on_mode_change(self, _=None):
        mode = self.mode_var.get().split()[0]
        r = self.send_command(f"set_mode {mode}")
        if r and "OK" in r:
            self.mode_status_var.set(f"Mode {mode}")

    def on_dac_bypass_change(self):
        v = 1 if self.dac_bypass_var.get() else 0
        self.send_command(f"set_dac_bypass {v}")

    def on_pulse_mode_change(self):
        v = 1 if self.pulse_mode_var.get() else 0
        self.send_command(f"set_pulse_mode {v}")

    def on_tdd_mode_change(self):
        v = 1 if self.tdd_mode_var.get() else 0
        self.send_command(f"set_tdd_mode {v}")

    def get_device_status(self):
        self.send_command("get_status")
        self.send_command("get_stats")

    def reset_device(self):
        if not messagebox.askyesno("Reset", "Reset device?"):
            return
        self.streaming = False
        r = self.send_command("reset")
        if r and "OK" in r:
            self.setup_btn.config(state="normal")
            self.start_btn.config(state="normal")
            self.stop_btn.config(state="disabled")
            self.stream_status_var.set("Reset")
            self.clear_data_buffer()
            messagebox.showinfo("Reset", "Device reset")
        else:
            messagebox.showerror("Reset", "Failed")

    # ---------------- Data Handling ----------------
    def clear_data_buffer(self):
        with self.buffer_lock:
            self.current_frame[:] = 0
            self.frame_ready = False
            self.frame_counter = 0
            self.last_plotted_frame = -1
            self.plot_update_counter = 0
        self.line1.set_ydata(np.zeros(self.word_count_max))
        self.ax1.set_title("Frame Data (400 Cells) - Cleared")
        self.canvas.draw()
        self.log_message("Buffers cleared")

    def manual_plot_update(self):
        with self.buffer_lock:
            frame = self.current_frame.copy()
            num = self.frame_counter
        self.line1.set_ydata(np.abs(frame.astype(np.float32)))
        self.ax1.set_title(f"Frame #{num} (manual)")
        self.canvas.draw()
        self.log_message(f"Manual plot update frame {num}")

    def save_current_frame(self):
        with self.buffer_lock:
            frame = self.current_frame.copy()
            num = self.frame_counter
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        fname = f"antsdr_frame_{ts}_f{num}.txt"
        np.savetxt(fname, frame, fmt='%u', header='ANTSDR 400 cells (short padded)')
        self.log_message(f"Saved frame {num} -> {fname}")

    def data_receiver_thread(self):
        self.log_message("Receiver thread started")
        while self.streaming and self.running:
            try:
                pkt, _ = self.data_socket.recvfrom(1600)
            except socket.timeout:
                continue
            except Exception as e:
                if self.streaming:
                    self.log_message(f"Socket error: {e}")
                break
            self.packet_stats['packets_received'] += 1
            if len(pkt) < ANTSDR_PACKET_HEADER_SIZE:
                self.packet_stats['packets_invalid'] += 1
                continue
            try:
                hdr = PacketHeader(pkt)
                if not hdr.valid():
                    self.packet_stats['packets_invalid'] += 1
                    continue
                self.packet_stats['packets_valid'] += 1
                
                # Update missing frames total from packet header
                self.stats['missing_frames_total'] = hdr.missing_frame_count
                
                # Debug: Log missing frame count updates
                if hasattr(self, '_last_missing_count') and self._last_missing_count != hdr.missing_frame_count:
                    self.log_message(f"Missing frame count updated: {self._last_missing_count} -> {hdr.missing_frame_count}")
                self._last_missing_count = hdr.missing_frame_count
                
                payload = pkt[ANTSDR_PACKET_HEADER_SIZE:ANTSDR_PACKET_HEADER_SIZE + hdr.payload_length]
                if len(payload) != hdr.payload_length:
                    self.packet_stats['packets_invalid'] += 1
                    continue
                if VERIFY_FRAGMENT_CRC:
                    crc = binascii.crc32(payload) & 0xFFFFFFFF
                    if crc == hdr.checksum:
                        self.packet_stats['crc_ok'] += 1
                    else:
                        self.packet_stats['crc_fail'] += 1
                self.packet_stats['fragments_received'] += 1
                complete = self.reassembler.add(hdr, payload)
                if complete is None:
                    continue
                total_bytes = hdr.frame_payload_total or len(complete)
                words = total_bytes // 4
                if words not in ALLOWED_PAYLOAD_WORDS:
                    self.log_message(f"Unexpected frame words={words}")
                    continue
                self.current_payload_words = words
                if len(complete) < words * 4:
                    continue
                data_words = struct.unpack(f'<{words}I', complete[:words * 4])
                if words < self.word_count_max:
                    padded = np.zeros(self.word_count_max, dtype=np.uint32)
                    padded[:words] = data_words
                else:
                    padded = np.frombuffer(complete[:self.word_count_max * 4], dtype='<u4', count=self.word_count_max)
                with self.buffer_lock:
                    self.current_frame = padded.copy()
                    self.frame_counter += 1
                    self.frame_ready = True
                    self.stats['frames_received'] += 1
                    self.stats['bytes_received'] += len(complete)
                    self.stats['last_frame_time'] = time.time()
                self.packet_stats['frames_completed'] += 1
            except Exception as e:
                self.packet_stats['packets_invalid'] += 1
                self.log_message(f"Packet error: {e}")
        self.log_message("Receiver thread stopped")

    def update_plot(self, _frame):
        if not self.plot_enabled_var.get():
            self.line1.set_ydata(np.zeros(self.word_count_max))
            return self.line1,
        try:
            with self.buffer_lock:
                if self.frame_ready and self.frame_counter > self.last_plotted_frame:
                    frame = self.current_frame.copy()
                    num = self.frame_counter
                    self.last_plotted_frame = num
                    self.frame_ready = False
                    self.plot_update_counter += 1
                else:
                    return self.line1,
            sig = np.abs(frame.astype(np.float32))
            self.line1.set_ydata(sig)
            mode = 'LONG' if self.current_payload_words == self.long_words else 'SHORT'
            ts = datetime.now().strftime('%H:%M:%S.%f')[:-3]
            self.ax1.set_title(f"Frame #{num} {mode} ({self.current_payload_words}->400) {ts}")
        except Exception as e:
            self.log_message(f"Plot error: {e}")
        return self.line1,

    def update_status_loop(self):
        last_frames = 0
        last_time = time.time()
        while self.running:
            try:
                if self.stats['start_time'] and self.streaming:
                    now = time.time()
                    elapsed = now - self.stats['start_time']
                    if elapsed > 0:
                        rate_kB = (self.stats['bytes_received']/elapsed)/1024
                        self.data_rate_var.set(f"{rate_kB:.1f} KB/s")
                    if now - last_time >= 1.0:
                        with self.buffer_lock:
                            fc = self.frame_counter
                        fps = (fc - last_frames)/(now - last_time)
                        self.frame_rate_var.set(f"{fps:.1f} fps")
                        last_frames = fc
                        last_time = now
                    self.frames_var.set(str(self.stats['frames_received']))
                    self.missing_frames_var.set(str(self.stats['missing_frames_total']))
                    if self.packet_stats['packets_received']:
                        valid_pct = (self.packet_stats['packets_valid']/self.packet_stats['packets_received'])*100
                    else:
                        valid_pct = 0
                    info = (f"Plot:{self.plot_update_counter} Frames:{self.frame_counter} "
                            f"Pkts:{self.packet_stats['packets_received']} {valid_pct:.1f}% "
                            f"Frags:{self.packet_stats['fragments_received']} Done:{self.packet_stats['frames_completed']} "
                            f"CRC ok:{self.packet_stats['crc_ok']} fail:{self.packet_stats['crc_fail']}")
                    self.plot_stats_var.set(info)
                time.sleep(1)
            except Exception:
                break

    # ---------------- Shutdown / Run ----------------
    def on_closing(self):
        self.running = False
        self.streaming = False
        if self.data_socket:
            try:
                self.data_socket.close()
            except Exception:
                pass
        self.root.quit()
        self.root.destroy()

    def run(self):
        self.log_message("ANTSDR GUI Control started")
        self.log_message(f"Listening on port {self.local_data_port}")
        self.root.mainloop()


def main():
    print("ANTSDR DMA GUI Control Application")
    try:
        app = ANTSDRController()
        app.run()
    except KeyboardInterrupt:
        print("Interrupted")
    except Exception as e:
        print(f"Error: {e}")
        import traceback; traceback.print_exc()


if __name__ == "__main__":
    main()