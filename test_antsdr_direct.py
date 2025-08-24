#!/usr/bin/env python3
"""
Test application for ANTSDR DMA Direct Register Driver
"""

import os
import sys
import fcntl
import struct
import time
import signal

# IOCTL commands (must match driver definitions)
ANTSDR_IOC_MAGIC = ord('A')
ANTSDR_IOC_START_STREAMING = (0x40000000 | (0 << 8) | (ANTSDR_IOC_MAGIC << 8) | 1)
ANTSDR_IOC_STOP_STREAMING = (0x40000000 | (0 << 8) | (ANTSDR_IOC_MAGIC << 8) | 2)
ANTSDR_IOC_SET_PULSE_MODE = (0x40000000 | (4 << 16) | (ANTSDR_IOC_MAGIC << 8) | 7)
ANTSDR_IOC_GET_PULSE_MODE = (0x80000000 | (4 << 16) | (ANTSDR_IOC_MAGIC << 8) | 9)
ANTSDR_IOC_GET_STATS = (0x80000000 | (144 << 16) | (ANTSDR_IOC_MAGIC << 8) | 4)  # 144 = sizeof(stats)

def signal_handler(sig, frame):
    print("\nCtrl+C pressed, stopping...")
    sys.exit(0)

def test_direct_driver():
    device_path = "/dev/antsdr_dma_direct"
    
    if not os.path.exists(device_path):
        print(f"Device {device_path} not found. Is the driver loaded?")
        print("Load the driver with: insmod antsdr_dma_direct.ko")
        return False
    
    try:
        # Open device
        with open(device_path, 'rb') as dev:
            print(f"Opened device: {device_path}")
            
            # Get current pulse mode
            try:
                result = fcntl.ioctl(dev, ANTSDR_IOC_GET_PULSE_MODE, struct.pack('I', 0))
                pulse_mode = struct.unpack('I', result)[0]
                print(f"Current pulse mode: {pulse_mode}")
            except Exception as e:
                print(f"Failed to get pulse mode: {e}")
            
            # Set pulse mode to long pulse (1)
            try:
                fcntl.ioctl(dev, ANTSDR_IOC_SET_PULSE_MODE, struct.pack('I', 1))
                print("Set pulse mode to long pulse (1)")
            except Exception as e:
                print(f"Failed to set pulse mode: {e}")
            
            # Get statistics before streaming
            try:
                stats_fmt = 'QQQQQQQQQQQQIIII'  # 14 uint64_t + 4 uint32_t
                result = fcntl.ioctl(dev, ANTSDR_IOC_GET_STATS, struct.pack(stats_fmt, *([0]*18)))
                stats = struct.unpack(stats_fmt, result)
                print(f"Initial stats - transfers: {stats[0]}, success: {stats[1]}, failed: {stats[2]}")
            except Exception as e:
                print(f"Failed to get initial stats: {e}")
            
            # Start streaming
            try:
                fcntl.ioctl(dev, ANTSDR_IOC_START_STREAMING)
                print("Started DMA streaming")
            except Exception as e:
                print(f"Failed to start streaming: {e}")
                return False
            
            # Let it run for a few seconds
            print("Streaming for 5 seconds...")
            time.sleep(5)
            
            # Stop streaming
            try:
                fcntl.ioctl(dev, ANTSDR_IOC_STOP_STREAMING)
                print("Stopped DMA streaming")
            except Exception as e:
                print(f"Failed to stop streaming: {e}")
            
            # Get final statistics
            try:
                result = fcntl.ioctl(dev, ANTSDR_IOC_GET_STATS, struct.pack(stats_fmt, *([0]*18)))
                stats = struct.unpack(stats_fmt, result)
                print(f"Final stats:")
                print(f"  Total transfers: {stats[0]}")
                print(f"  Successful transfers: {stats[1]}")
                print(f"  Failed transfers: {stats[2]}")
                print(f"  Bytes transferred: {stats[3]}")
                print(f"  Valid frames extracted: {stats[8]}")
                print(f"  Invalid frames dropped: {stats[9]}")
                print(f"  UDP packets sent: {stats[4]}")
                print(f"  Ring buffer overruns: {stats[13]}")
            except Exception as e:
                print(f"Failed to get final stats: {e}")
                
    except Exception as e:
        print(f"Error opening device: {e}")
        return False
    
    return True

def main():
    signal.signal(signal.SIGINT, signal_handler)
    
    print("ANTSDR DMA Direct Register Driver Test")
    print("=====================================")
    
    if test_direct_driver():
        print("Test completed successfully")
    else:
        print("Test failed")
        return 1
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
