#!/usr/bin/env python3
"""
ANTSDR UDP Receiver Test Tool
============================

Simple UDP receiver to test ANTSDR DMA streaming.
Receives and analyzes UDP packets from the ANTSDR E200.
"""

import socket
import struct
import time
import sys
from collections import defaultdict

# ANTSDR packet protocol constants (must match driver)
ANTSDR_PACKET_START_MARKER = 0xABCD1234
ANTSDR_PACKET_END_MARKER = 0x5678DCBA
ANTSDR_PACKET_HEADER_SIZE = 40

def parse_antsdr_packet(data):
    """Parse ANTSDR packet header and return packet info"""
    if len(data) < ANTSDR_PACKET_HEADER_SIZE:
        return None
    
    # Unpack header (10 uint32_t fields = 40 bytes)
    header = struct.unpack('>10I', data[:ANTSDR_PACKET_HEADER_SIZE])
    
    packet_info = {
        'start_marker': header[0],
        'sequence_number': header[1], 
        'total_length': header[2],
        'payload_length': header[3],
        'frame_id': header[4],
        'fragment_offset': header[5],
        'fragment_count': header[6],
        'fragment_index': header[7],
        'frame_payload_total': header[8],
        'checksum': header[9]
    }
    
    # Extract payload
    payload = data[ANTSDR_PACKET_HEADER_SIZE:ANTSDR_PACKET_HEADER_SIZE + packet_info['payload_length']]
    packet_info['payload'] = payload
    
    return packet_info

def main():
    if len(sys.argv) != 2:
        print("ANTSDR UDP Receiver Test Tool")
        print("=" * 30)
        print()
        print("Usage: python3 antsdr_udp_receiver.py <listen_port>")
        print()
        print("Example:")
        print("  python3 antsdr_udp_receiver.py 5000")
        print()
        print("This will listen for ANTSDR UDP packets on port 5000.")
        sys.exit(1)
    
    listen_port = int(sys.argv[1])
    
    # Create UDP socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(('0.0.0.0', listen_port))
    sock.settimeout(1.0)  # 1 second timeout for status updates
    
    print(f"🎯 Listening for ANTSDR packets on port {listen_port}...")
    print("   Use Ctrl+C to stop")
    print()
    
    # Statistics
    total_packets = 0
    total_bytes = 0
    frame_counts = defaultdict(int)
    last_stats_time = time.time()
    start_time = time.time()
    
    try:
        while True:
            try:
                # Receive packet
                data, addr = sock.recvfrom(65536)
                total_packets += 1
                total_bytes += len(data)
                
                # Parse packet
                packet = parse_antsdr_packet(data)
                if packet:
                    frame_id = packet['frame_id']
                    frame_counts[frame_id] += 1
                    
                    # Print packet info for first few packets
                    if total_packets <= 5:
                        print(f"📦 Packet #{total_packets} from {addr[0]}:")
                        print(f"   Frame ID: {frame_id}")
                        print(f"   Sequence: {packet['sequence_number']}")
                        print(f"   Fragment: {packet['fragment_index']+1}/{packet['fragment_count']}")
                        print(f"   Payload: {packet['payload_length']} bytes")
                        print(f"   Total length: {packet['total_length']} bytes")
                        if packet['start_marker'] == ANTSDR_PACKET_START_MARKER:
                            print(f"   ✅ Valid start marker")
                        else:
                            print(f"   ❌ Invalid start marker: 0x{packet['start_marker']:08x}")
                        print()
                
                # Print statistics every 5 seconds
                current_time = time.time()
                if current_time - last_stats_time >= 5.0:
                    elapsed = current_time - start_time
                    packets_per_sec = total_packets / elapsed
                    bytes_per_sec = total_bytes / elapsed
                    unique_frames = len(frame_counts)
                    
                    print(f"📊 Statistics (after {elapsed:.1f}s):")
                    print(f"   Total packets: {total_packets}")
                    print(f"   Total bytes: {total_bytes:,}")
                    print(f"   Unique frames: {unique_frames}")
                    print(f"   Rate: {packets_per_sec:.1f} packets/s, {bytes_per_sec/1024:.1f} KB/s")
                    print()
                    
                    last_stats_time = current_time
                    
            except socket.timeout:
                # Print status if no packets received
                current_time = time.time()
                if current_time - last_stats_time >= 5.0:
                    elapsed = current_time - start_time
                    print(f"⏱️  Waiting... ({elapsed:.1f}s elapsed, {total_packets} packets received)")
                    last_stats_time = current_time
                continue
                
    except KeyboardInterrupt:
        print("\n🛑 Stopped by user")
        
    finally:
        sock.close()
        
        # Final statistics
        elapsed = time.time() - start_time
        print("\n📊 Final Statistics:")
        print(f"   Runtime: {elapsed:.1f} seconds")
        print(f"   Total packets: {total_packets}")
        print(f"   Total bytes: {total_bytes:,}")
        print(f"   Unique frames: {len(frame_counts)}")
        if elapsed > 0:
            print(f"   Average rate: {total_packets/elapsed:.1f} packets/s, {total_bytes/elapsed/1024:.1f} KB/s")
        
        if total_packets == 0:
            print("\n❌ No packets received!")
            print("   Check:")
            print("   1. ANTSDR driver is loaded and streaming")
            print("   2. UDP destination is configured correctly")
            print("   3. Network connectivity")
            print("   4. Firewall settings")
        else:
            print(f"\n✅ Successfully received {total_packets} packets")

if __name__ == "__main__":
    main()
