#!/bin/bash
"""
ANTSDR UDP Test Script
======================

Quick test script to verify UDP streaming is working with the default configuration.
This script can be run on the PC side to receive UDP packets.
"""

echo "ANTSDR UDP Test - Checking for packets on 192.168.1.125:12288"
echo "============================================================"
echo
echo "This script will listen for UDP packets from the ANTSDR E200."
echo "Make sure:"
echo "1. ANTSDR driver is loaded and streaming"
echo "2. This PC has IP 192.168.1.125 (or update the driver default)"
echo "3. No firewall is blocking port 12288"
echo
echo "Starting UDP receiver..."
echo "Press Ctrl+C to stop"
echo

# Check if Python3 is available
if command -v python3 &> /dev/null; then
    # Use our UDP receiver script if it exists
    if [ -f "antsdr_udp_receiver.py" ]; then
        python3 antsdr_udp_receiver.py 12288
    else
        # Simple Python UDP receiver
        python3 -c "
import socket
import time
import sys

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(('0.0.0.0', 12288))
sock.settimeout(1.0)

print('🎯 Listening on port 12288...')
total_packets = 0
start_time = time.time()

try:
    while True:
        try:
            data, addr = sock.recvfrom(65536)
            total_packets += 1
            if total_packets <= 3:
                print(f'📦 Packet #{total_packets} from {addr[0]}: {len(data)} bytes')
            elif total_packets % 100 == 0:
                elapsed = time.time() - start_time
                print(f'📊 {total_packets} packets received in {elapsed:.1f}s')
        except socket.timeout:
            elapsed = time.time() - start_time
            if elapsed > 5 and total_packets == 0:
                print(f'⏱️  No packets after {elapsed:.1f}s...')
            continue
except KeyboardInterrupt:
    print(f'\n🛑 Stopped. Total packets: {total_packets}')
finally:
    sock.close()
"
    fi
else
    # Fallback to netcat if available
    if command -v nc &> /dev/null; then
        echo "Using netcat to listen for UDP packets..."
        nc -ul 12288
    else
        echo "❌ Error: Neither Python3 nor netcat is available."
        echo "   Please install one of them to test UDP reception."
        exit 1
    fi
fi
