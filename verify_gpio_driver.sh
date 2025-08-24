#!/bin/bash

# ANTSDR E200 GPIO Driver Verification Script
# This script verifies that the GPIO driver functionality is working correctly

echo "=== ANTSDR E200 GPIO Driver Verification ==="
echo "Date: $(date)"
echo ""

# Check if antsdr_dma module is loaded
echo "1. Checking if antsdr_dma module is loaded..."
if lsmod | grep -q antsdr_dma; then
    echo "   ✅ antsdr_dma module is loaded"
    lsmod | grep antsdr_dma
else
    echo "   ❌ antsdr_dma module is NOT loaded"
    echo "   Attempting to load module..."
    if modprobe antsdr_dma 2>/dev/null; then
        echo "   ✅ Module loaded successfully"
    else
        echo "   ❌ Failed to load module"
    fi
fi
echo ""

# Check kernel GPIO support
echo "2. Checking kernel GPIO support..."
if ls /sys/class/gpio/ >/dev/null 2>&1; then
    echo "   ✅ GPIO sysfs interface is available"
    echo "   Available GPIO controllers:"
    ls /sys/class/gpio/
else
    echo "   ❌ GPIO sysfs interface not available"
fi
echo ""

# Check for Xilinx GPIO driver
echo "3. Checking for Xilinx GPIO driver..."
if grep -q "CONFIG_GPIO_XILINX=y" /proc/config.gz 2>/dev/null || \
   zcat /proc/config.gz | grep -q "CONFIG_GPIO_XILINX=y" 2>/dev/null; then
    echo "   ✅ CONFIG_GPIO_XILINX is enabled in kernel"
else
    echo "   ⚠️  Cannot verify CONFIG_GPIO_XILINX (config.gz not available)"
fi
echo ""

# Check device tree GPIO configuration
echo "4. Checking device tree for GPIO configuration..."
if [ -d /sys/firmware/devicetree/base ]; then
    if find /sys/firmware/devicetree/base -name "*antsdr*" -type d | head -1 | xargs -I {} find {} -name "*gpio*" 2>/dev/null | grep -q .; then
        echo "   ✅ ANTSDR device tree node has GPIO properties"
    else
        echo "   ⚠️  ANTSDR device tree GPIO properties not found"
    fi
    
    if find /sys/firmware/devicetree/base -name "*axi*gpio*" -type d 2>/dev/null | grep -q .; then
        echo "   ✅ AXI GPIO controller found in device tree"
    else
        echo "   ❌ AXI GPIO controller not found in device tree"
    fi
else
    echo "   ❌ Device tree interface not available"
fi
echo ""

# Check for GPIO character device interface
echo "5. Checking GPIO character device interface..."
if ls /dev/gpiochip* >/dev/null 2>&1; then
    echo "   ✅ GPIO character devices available:"
    ls -la /dev/gpiochip*
else
    echo "   ❌ No GPIO character devices found"
fi
echo ""

# Check dmesg for GPIO-related messages
echo "6. Checking system logs for GPIO messages..."
echo "   Recent GPIO-related kernel messages:"
if dmesg | grep -i "gpio\|antsdr" | tail -5 | grep -q .; then
    dmesg | grep -i "gpio\|antsdr" | tail -5
else
    echo "   ⚠️  No recent GPIO/ANTSDR messages in dmesg"
fi
echo ""

# Final summary
echo "=== GPIO Driver Verification Complete ==="
echo "If all checks show ✅, your GPIO driver is properly configured!"
echo "If any checks show ❌, there may be configuration issues."
echo "If checks show ⚠️, the functionality may work but cannot be fully verified."
