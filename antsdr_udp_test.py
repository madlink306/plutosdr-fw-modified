#!/usr/bin/env python3
"""
Enhanced ANTSDR UDP Test Application
Tests UDP streaming with detailed diagnostics and raw data streaming
"""

import sys
import time
import socket
import struct
import threading
import argparse
from datetime import datetime

def udp_listener(port, duration=30, show_data=False):
    """Listen for UDP data and analyze it"""
    print(f"[{datetime.now()}] Starting UDP listener on port {port}")
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(('', port))
    sock.settimeout(1.0)
    
    start_time = time.time()
    packet_count = 0
    total_bytes = 0
    last_report = start_time
    
    print(f"Listening for {duration} seconds...")
    
    try:
        while time.time() - start_time < duration:
            try:
                data, addr = sock.recvfrom(65536)
                current_time = time.time()
                packet_count += 1
                total_bytes += len(data)
                
                # Show detailed info for first few packets
                if packet_count <= 5:
                    print(f"[{datetime.now()}] Packet {packet_count}: {len(data)} bytes from {addr}")
                    
                    if show_data and len(data) >= 16:
                        # Show first 16 bytes as hex and uint32
                        hex_data = ' '.join(f'{b:02x}' for b in data[:16])
                        print(f"  First 16 bytes (hex): {hex_data}")
                        
                        if len(data) >= 16:
                            uint32_data = struct.unpack('<4I', data[:16])
                            print(f"  As uint32: {' '.join(f'0x{x:08x}' for x in uint32_data)}")
                            
                            # Check for frame markers
                            header_count = sum(1 for x in uint32_data if x == 0xFFFFFFFE)
                            footer_count = sum(1 for x in uint32_data if x == 0xFFFFFFFF)
                            if header_count > 0 or footer_count > 0:
                                print(f"  Frame markers found: {header_count} headers, {footer_count} footers")
                
                # Progress report every 5 seconds
                if current_time - last_report >= 5.0:
                    elapsed = current_time - start_time
                    rate_mbps = (total_bytes * 8) / (elapsed * 1000000)
                    pps = packet_count / elapsed
                    avg_size = total_bytes / packet_count if packet_count > 0 else 0
                    
                    print(f"[{datetime.now()}] Progress: {packet_count} packets, {total_bytes} bytes")
                    print(f"  Rate: {rate_mbps:.2f} Mbps, {pps:.1f} pps, avg {avg_size:.0f} bytes/packet")
                    last_report = current_time
                    
            except socket.timeout:
                continue
                
    except KeyboardInterrupt:
        print(f"\n[{datetime.now()}] Interrupted by user")
    finally:
        sock.close()
    
    # Final statistics
    elapsed = time.time() - start_time
    if packet_count > 0:
        rate_mbps = (total_bytes * 8) / (elapsed * 1000000)
        pps = packet_count / elapsed
        avg_size = total_bytes / packet_count
        
        print(f"\n[{datetime.now()}] Final Statistics:")
        print(f"  Duration: {elapsed:.1f} seconds")
        print(f"  Packets: {packet_count}")
        print(f"  Bytes: {total_bytes}")
        print(f"  Average packet size: {avg_size:.0f} bytes")
        print(f"  Data rate: {rate_mbps:.2f} Mbps")
        print(f"  Packet rate: {pps:.1f} pps")
        
        return packet_count > 0
    else:
        print(f"\n[{datetime.now()}] No data received!")
        return False

def test_driver_control():
    """Test basic driver control via Python ctypes"""
    try:
        import ctypes
        import fcntl
        
        # Try to open the device
        try:
            fd = open('/dev/antsdr_dma', 'rb')
            print("✓ Successfully opened /dev/antsdr_dma")
            fd.close()
            return True
        except Exception as e:
            print(f"✗ Failed to open /dev/antsdr_dma: {e}")
            return False
            
    except ImportError:
        print("⚠ ctypes not available for driver testing")
        return False

def main():
    parser = argparse.ArgumentParser(description='ANTSDR UDP Test Application')
    parser.add_argument('--port', type=int, default=12345, help='UDP port to listen on (default: 12345)')
    parser.add_argument('--duration', type=int, default=30, help='Test duration in seconds (default: 30)')
    parser.add_argument('--show-data', action='store_true', help='Show packet data contents')
    parser.add_argument('--test-driver', action='store_true', help='Test driver access')
    
    args = parser.parse_args()
    
    print("ANTSDR Enhanced UDP Test")
    print("========================\n")
    
    # Test driver access if requested
    if args.test_driver:
        print("Testing driver access...")
        driver_ok = test_driver_control()
        print()
    
    # Start UDP test
    print("Starting UDP streaming test...")
    success = udp_listener(args.port, args.duration, args.show_data)
    
    if success:
        print("\n✓ UDP streaming test PASSED - data was received")
        sys.exit(0)
    else:
        print("\n✗ UDP streaming test FAILED - no data received")
        print("\nTroubleshooting:")
        print("1. Check if ANTSDR driver is loaded: lsmod | grep antsdr")
        print("2. Check device file: ls -la /dev/antsdr_dma")
        print("3. Check kernel messages: dmesg | grep -i antsdr")
        print("4. Verify network connectivity between devices")
        print("5. Run diagnostic script: ./antsdr_diagnostic.sh")
        sys.exit(1)

if __name__ == '__main__':
    main()
