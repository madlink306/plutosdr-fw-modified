#!/bin/bash
# ANTSDR Streaming Diagnostic Script

echo "ANTSDR Streaming Diagnostic"
echo "==========================="

# Check if we're on the ANTSDR device
if [ -f /opt/antsdr/VERSION ]; then
    echo "✓ Running on ANTSDR device"
    echo "  Version: $(cat /opt/antsdr/VERSION)"
else
    echo "⚠ Not running on ANTSDR device - this is a host PC test"
fi

echo
echo "1. Driver Status"
echo "----------------"

# Check if driver is loaded
if lsmod | grep -q antsdr_dma; then
    echo "✓ ANTSDR DMA driver is loaded"
    lsmod | grep antsdr_dma
else
    echo "✗ ANTSDR DMA driver not loaded"
    echo "  Available drivers:"
    find /lib/modules/$(uname -r) -name "*antsdr*" 2>/dev/null || echo "  No ANTSDR drivers found"
fi

# Check device file
if [ -e /dev/antsdr_dma ]; then
    echo "✓ Device file exists: /dev/antsdr_dma"
    ls -la /dev/antsdr_dma
else
    echo "✗ Device file missing: /dev/antsdr_dma"
fi

echo
echo "2. System Resources"
echo "-------------------"

# Check memory
echo "Memory usage:"
free -h | head -2

# Check network interfaces
echo
echo "Network interfaces:"
ip addr show | grep "inet " | grep -v "127.0.0.1"

echo
echo "3. DMA and GPIO Status"
echo "----------------------"

# Check device tree info
if [ -d /proc/device-tree ]; then
    echo "Device tree nodes:"
    find /proc/device-tree -name "*antsdr*" -o -name "*dma*" | grep -v "/proc/device-tree/.*/" | head -5
fi

# Check for GPIO info
if [ -d /sys/class/gpio ]; then
    echo
    echo "GPIO status:"
    ls /sys/class/gpio/ | grep -E "gpio|export|unexport" | head -5
fi

echo
echo "4. Kernel Messages"
echo "------------------"
echo "Recent ANTSDR related kernel messages:"
dmesg | grep -i antsdr | tail -10

echo
echo "5. Process and Port Status"
echo "--------------------------"

# Check for processes using the device
if command -v lsof >/dev/null 2>&1; then
    echo "Processes using ANTSDR device:"
    lsof /dev/antsdr_dma 2>/dev/null || echo "No processes using /dev/antsdr_dma"
else
    echo "lsof not available"
fi

# Check for UDP listeners
echo
echo "UDP listeners on common ports:"
netstat -ulnp 2>/dev/null | grep -E ":(1234[0-9]|50[0-9][0-9])" || echo "No UDP listeners on common ports"

echo
echo "6. Test Connectivity"
echo "--------------------"

# Test basic connectivity if on device
if [ -f /opt/antsdr/VERSION ]; then
    # Try to ping host
    if ping -c 1 -W 2 192.168.1.1 >/dev/null 2>&1; then
        echo "✓ Can reach 192.168.1.1"
    else
        echo "✗ Cannot reach 192.168.1.1"
    fi
    
    # Check default route
    echo "Default route:"
    ip route | grep default
else
    echo "Skipping connectivity test (not on ANTSDR device)"
fi

echo
echo "7. Diagnostic Commands"
echo "----------------------"
echo "If the driver is loaded, try these commands:"
echo "  # Check driver statistics:"
echo "  cat /proc/antsdr_dma_stats"
echo ""
echo "  # Monitor kernel messages in real-time:"
echo "  dmesg -w | grep -i antsdr"
echo ""
echo "  # Test UDP reception (run on host PC):"
echo "  nc -ul 12345"
echo ""
echo "  # Start streaming (if device is available):"
echo "  echo 'start' > /proc/antsdr_dma_control"

echo
echo "Diagnostic complete."
