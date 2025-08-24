#!/usr/bin/env python3
"""
Enhanced ANTSDR UDP Receiver with Frame Analysis
Receives UDP data and performs frame validation/analysis on the PC side
"""

import socket
import struct
import time
import threading
import signal
import sys
import argparse
from collections import defaultdict
import statistics

class ANTSDRFrameAnalyzer:
    def __init__(self, host='0.0.0.0', port=12345, buffer_size=2048):
        self.host = host
        self.port = port
        self.buffer_size = buffer_size
        self.running = False
        
        # Frame validation constants
        self.FRAME_HEADER = 0xFFFFFFFE
        self.FRAME_FOOTER = 0xFFFFFFFF
        
        # Statistics
        self.stats = {
            'packets_received': 0,
            'bytes_received': 0,
            'valid_frames': 0,
            'invalid_frames': 0,
            'frame_alignment_errors': 0,
            'orphaned_headers': 0,
            'orphaned_footers': 0,
            'multiple_frames': 0,
            'header_positions': [],
            'footer_positions': [],
            'packet_sizes': [],
            'last_data_sample': None
        }
        
        # Frame analysis details
        self.frame_details = defaultdict(int)
        
    def analyze_frame(self, data):
        """Analyze frame structure in received data"""
        if len(data) < 8:  # At least 2 words
            return {'valid': False, 'reason': 'packet too small'}
        
        # Convert to 32-bit words
        words = struct.unpack(f'<{len(data)//4}I', data[:len(data)//4*4])
        
        # Find headers and footers
        header_positions = [i for i, word in enumerate(words) if word == self.FRAME_HEADER]
        footer_positions = [i for i, word in enumerate(words) if word == self.FRAME_FOOTER]
        
        analysis = {
            'total_words': len(words),
            'header_count': len(header_positions),
            'footer_count': len(footer_positions),
            'header_positions': header_positions,
            'footer_positions': footer_positions,
            'valid': False,
            'alignment_ok': False,
            'first_bytes': words[:4] if len(words) >= 4 else words,
            'last_bytes': words[-4:] if len(words) >= 4 else words
        }
        
        # Check for perfect frame alignment
        if len(header_positions) == 1 and len(footer_positions) == 1:
            if header_positions[0] == 0 and footer_positions[0] == len(words) - 1:
                analysis['valid'] = True
                analysis['alignment_ok'] = True
                analysis['frame_size'] = len(words)
        
        # Detailed analysis
        if header_positions:
            analysis['first_header_pos'] = header_positions[0]
            if header_positions[0] != 0:
                analysis['misalignment_offset'] = header_positions[0]
                analysis['data_before_header'] = words[:header_positions[0]]
        
        if len(header_positions) > 1:
            analysis['multiple_frames'] = True
            analysis['frame_boundaries'] = []
            for i in range(1, len(header_positions)):
                frame_size = header_positions[i] - header_positions[i-1]
                analysis['frame_boundaries'].append({
                    'start': header_positions[i-1],
                    'end': header_positions[i],
                    'size': frame_size
                })
        
        return analysis
    
    def print_frame_analysis(self, analysis, packet_num):
        """Print detailed frame analysis"""
        print(f"\n--- Packet {packet_num} Analysis ---")
        print(f"Total words: {analysis['total_words']}")
        print(f"Headers found: {analysis['header_count']} at positions {analysis['header_positions']}")
        print(f"Footers found: {analysis['footer_count']} at positions {analysis['footer_positions']}")
        
        if analysis['valid']:
            print("✓ VALID FRAME - Perfect alignment")
        else:
            print("✗ INVALID FRAME")
            if 'misalignment_offset' in analysis:
                print(f"  Misalignment: Header at word {analysis['misalignment_offset']}, expected at 0")
                print(f"  Data before header: {[hex(x) for x in analysis['data_before_header']]}")
        
        if analysis.get('multiple_frames'):
            print(f"  Multiple frames detected:")
            for i, boundary in enumerate(analysis['frame_boundaries']):
                print(f"    Frame {i+1}: words {boundary['start']}-{boundary['end']} (size: {boundary['size']})")
        
        print(f"First 4 words: {[hex(x) for x in analysis['first_bytes']]}")
        print(f"Last 4 words: {[hex(x) for x in analysis['last_bytes']]}")
    
    def update_statistics(self, analysis, data_size):
        """Update overall statistics"""
        self.stats['packets_received'] += 1
        self.stats['bytes_received'] += data_size
        self.stats['packet_sizes'].append(data_size)
        
        if analysis['valid']:
            self.stats['valid_frames'] += 1
        else:
            self.stats['invalid_frames'] += 1
            
        if not analysis.get('alignment_ok', False):
            self.stats['frame_alignment_errors'] += 1
            
        if analysis['header_count'] != analysis['footer_count']:
            if analysis['header_count'] > analysis['footer_count']:
                self.stats['orphaned_headers'] += analysis['header_count'] - analysis['footer_count']
            else:
                self.stats['orphaned_footers'] += analysis['footer_count'] - analysis['header_count']
                
        if analysis.get('multiple_frames'):
            self.stats['multiple_frames'] += 1
            
        # Track positions for pattern analysis
        self.stats['header_positions'].extend(analysis['header_positions'])
        self.stats['footer_positions'].extend(analysis['footer_positions'])
        
        # Keep sample of raw data
        if len(analysis['first_bytes']) >= 4:
            self.stats['last_data_sample'] = analysis['first_bytes']
    
    def print_statistics(self):
        """Print comprehensive statistics"""
        print("\n" + "="*60)
        print("ANTSDR FRAME ANALYSIS STATISTICS")
        print("="*60)
        
        print(f"Packets received: {self.stats['packets_received']}")
        print(f"Bytes received: {self.stats['bytes_received']:,}")
        print(f"Valid frames: {self.stats['valid_frames']}")
        print(f"Invalid frames: {self.stats['invalid_frames']}")
        
        if self.stats['packets_received'] > 0:
            valid_rate = self.stats['valid_frames'] / self.stats['packets_received'] * 100
            print(f"Frame validity rate: {valid_rate:.2f}%")
            
            if self.stats['packet_sizes']:
                avg_size = statistics.mean(self.stats['packet_sizes'])
                print(f"Average packet size: {avg_size:.1f} bytes")
        
        print(f"Frame alignment errors: {self.stats['frame_alignment_errors']}")
        print(f"Orphaned headers: {self.stats['orphaned_headers']}")
        print(f"Orphaned footers: {self.stats['orphaned_footers']}")
        print(f"Packets with multiple frames: {self.stats['multiple_frames']}")
        
        # Pattern analysis
        if self.stats['header_positions']:
            header_hist = defaultdict(int)
            for pos in self.stats['header_positions']:
                header_hist[pos] += 1
            print(f"\nHeader position histogram:")
            for pos in sorted(header_hist.keys()):
                print(f"  Position {pos}: {header_hist[pos]} occurrences")
        
        if self.stats['last_data_sample']:
            print(f"\nLast data sample: {[hex(x) for x in self.stats['last_data_sample']]}")
    
    def receive_loop(self, verbose=False):
        """Main receiving loop"""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind((self.host, self.port))
        sock.settimeout(1.0)  # 1 second timeout for checking self.running
        
        print(f"Listening for ANTSDR data on {self.host}:{self.port}")
        print("Press Ctrl+C to stop and show statistics")
        
        packet_count = 0
        start_time = time.time()
        last_stats_time = start_time
        
        try:
            while self.running:
                try:
                    data, addr = sock.recvfrom(self.buffer_size * 2)  # Allow larger packets
                    packet_count += 1
                    
                    # Analyze frame structure
                    analysis = self.analyze_frame(data)
                    self.update_statistics(analysis, len(data))
                    
                    # Verbose output for debugging
                    if verbose and packet_count <= 10:  # Show first 10 packets in detail
                        self.print_frame_analysis(analysis, packet_count)
                    
                    # Periodic statistics
                    current_time = time.time()
                    if current_time - last_stats_time >= 10.0:  # Every 10 seconds
                        elapsed = current_time - start_time
                        rate = self.stats['bytes_received'] / elapsed / 1024  # KB/s
                        print(f"\nStatus: {self.stats['packets_received']} packets, "
                              f"{self.stats['bytes_received']:,} bytes, "
                              f"{rate:.1f} KB/s, "
                              f"{self.stats['valid_frames']} valid frames")
                        last_stats_time = current_time
                        
                except socket.timeout:
                    continue
                    
        except KeyboardInterrupt:
            pass
        finally:
            sock.close()
    
    def start(self, verbose=False):
        """Start the analyzer"""
        self.running = True
        self.receive_loop(verbose)
    
    def stop(self):
        """Stop the analyzer"""
        self.running = False

def signal_handler(sig, frame):
    print("\nStopping analyzer...")
    analyzer.stop()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='ANTSDR UDP Frame Analyzer')
    parser.add_argument('--host', default='0.0.0.0', help='Host to bind to')
    parser.add_argument('--port', type=int, default=12345, help='Port to listen on')
    parser.add_argument('--buffer-size', type=int, default=2048, help='Expected buffer size')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose output')
    
    args = parser.parse_args()
    
    analyzer = ANTSDRFrameAnalyzer(args.host, args.port, args.buffer_size)
    
    # Set up signal handler
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        analyzer.start(args.verbose)
    finally:
        analyzer.print_statistics()
