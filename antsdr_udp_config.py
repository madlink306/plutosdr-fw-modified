#!/usr/bin/env python3
"""
ANTSDR UDP Configuration Tool
=============================

Simple tool to configure the ANTSDR DMA driver's UDP destination and start streaming.
This demonstrates how to set up UDP streaming for the ANTSDR E200.
"""

import sys
import fcntl
import struct
import socket

# IOCTL constants (must match driver definitions)
ANTSDR_IOC_MAGIC = ord('A')
ANTSDR_IOC_SET_UDP_DEST = (1 << 30) | (struct.calcsize('II') << 16) | (ANTSDR_IOC_MAGIC << 8) | 3
ANTSDR_IOC_START_STREAMING = (2 << 30) | (0 << 16) | (ANTSDR_IOC_MAGIC << 8) | 1
ANTSDR_IOC_STOP_STREAMING = (2 << 30) | (0 << 16) | (ANTSDR_IOC_MAGIC << 8) | 2
ANTSDR_IOC_SET_PULSE_MODE = (1 << 30) | (4 << 16) | (ANTSDR_IOC_MAGIC << 8) | 7

def ip_to_int(ip_str):
    """Convert IP string to 32-bit integer in network byte order"""
    return struct.unpack("!I", socket.inet_aton(ip_str))[0]

def configure_antsdr_udp(device_path, dest_ip, dest_port, pulse_mode=1):
    """
    Configure ANTSDR DMA driver for UDP streaming
    
    Args:
        device_path: Path to ANTSDR device (e.g., '/dev/antsdr_dma')
        dest_ip: Destination IP address as string (e.g., '192.168.1.100')
        dest_port: Destination UDP port (e.g., 5000)
        pulse_mode: 0 = short pulse (53 words), 1 = long pulse (403 words)
    """
    try:
        # Open the device
        print(f"Opening device: {device_path}")
        with open(device_path, 'r+b') as dev:
            
            # Set pulse mode first
            print(f"Setting pulse mode to: {pulse_mode} ({'long' if pulse_mode else 'short'} pulse)")
            pulse_data = struct.pack('I', pulse_mode)
            fcntl.ioctl(dev.fileno(), ANTSDR_IOC_SET_PULSE_MODE, pulse_data)
            
            # Configure UDP destination
            print(f"Setting UDP destination to: {dest_ip}:{dest_port}")
            ip_int = ip_to_int(dest_ip)
            udp_data = struct.pack('IH', ip_int, dest_port)
            fcntl.ioctl(dev.fileno(), ANTSDR_IOC_SET_UDP_DEST, udp_data)
            
            # Start streaming
            print("Starting DMA streaming...")
            fcntl.ioctl(dev.fileno(), ANTSDR_IOC_START_STREAMING)
            
            print(f"✅ ANTSDR configured successfully!")
            print(f"   - Pulse mode: {pulse_mode} ({'403 words' if pulse_mode else '53 words'})")
            print(f"   - UDP destination: {dest_ip}:{dest_port}")
            print(f"   - Streaming: ACTIVE")
            print()
            print("The driver should now be sending UDP packets to the specified destination.")
            print("Use Wireshark or a UDP receiver to monitor the packets.")
            print()
            print("To stop streaming, run:")
            print(f"   python3 -c \"import fcntl; dev=open('{device_path}','rb'); fcntl.ioctl(dev.fileno(), {ANTSDR_IOC_STOP_STREAMING})\"")
            
    except FileNotFoundError:
        print(f"❌ Error: Device {device_path} not found!")
        print("   Make sure the ANTSDR DMA driver is loaded and the device exists.")
        return False
    except PermissionError:
        print(f"❌ Error: Permission denied accessing {device_path}")
        print("   Try running as root: sudo python3 antsdr_udp_config.py")
        return False
    except OSError as e:
        print(f"❌ Error: IOCTL failed: {e}")
        print("   Check that the driver supports the required IOCTLs.")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False
    
    return True

def main():
    if len(sys.argv) != 4:
        print("ANTSDR UDP Configuration Tool")
        print("=" * 30)
        print()
        print("Usage: python3 antsdr_udp_config.py <dest_ip> <dest_port> <pulse_mode>")
        print()
        print("Parameters:")
        print("  dest_ip     - Destination IP address (e.g., '192.168.1.100')")
        print("  dest_port   - Destination UDP port (e.g., 5000)")
        print("  pulse_mode  - 0 = short pulse (53 words), 1 = long pulse (403 words)")
        print()
        print("Example:")
        print("  python3 antsdr_udp_config.py 192.168.1.100 5000 1")
        print()
        print("This will configure the ANTSDR to send UDP packets to 192.168.1.100:5000")
        print("using long pulse mode (403 words per frame).")
        sys.exit(1)
    
    dest_ip = sys.argv[1]
    dest_port = int(sys.argv[2])
    pulse_mode = int(sys.argv[3])
    
    # Validate inputs
    try:
        socket.inet_aton(dest_ip)  # Validate IP address
    except socket.error:
        print(f"❌ Error: Invalid IP address: {dest_ip}")
        sys.exit(1)
    
    if not (0 <= dest_port <= 65535):
        print(f"❌ Error: Invalid port number: {dest_port}")
        sys.exit(1)
    
    if pulse_mode not in [0, 1]:
        print(f"❌ Error: Invalid pulse mode: {pulse_mode} (must be 0 or 1)")
        sys.exit(1)
    
    # Try common device paths
    device_paths = ['/dev/antsdr_dma', '/dev/antsdr-dma']
    device_found = False
    
    for device_path in device_paths:
        try:
            if configure_antsdr_udp(device_path, dest_ip, dest_port, pulse_mode):
                device_found = True
                break
        except FileNotFoundError:
            continue
    
    if not device_found:
        print("❌ Error: No ANTSDR device found!")
        print("   Tried paths:", device_paths)
        print("   Make sure the ANTSDR DMA driver is loaded.")
        sys.exit(1)

if __name__ == "__main__":
    main()
