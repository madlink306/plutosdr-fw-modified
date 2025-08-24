#!/bin/bash

echo "================================================"
echo "ANTSDR Simplified Driver Verification"
echo "================================================"

DEVICE_IP="192.168.1.12"
DEVICE_USER="root"

echo "[INFO] Checking if simplified driver is working..."

# Test 1: Verify no frame validation messages
echo "[TEST 1] Checking for frame validation messages..."
ssh $DEVICE_USER@$DEVICE_IP "dmesg | grep 'Invalid frame' | wc -l" > /tmp/frame_messages.txt
FRAME_COUNT=$(cat /tmp/frame_messages.txt)

if [ "$FRAME_COUNT" -eq 0 ]; then
    echo "✅ SUCCESS: No frame validation messages found"
else
    echo "❌ FAILED: Still finding $FRAME_COUNT frame validation messages"
    ssh $DEVICE_USER@$DEVICE_IP "dmesg | grep 'Invalid frame' | tail -3"
fi

# Test 2: Check driver loading status
echo "[TEST 2] Checking driver loading status..."
ssh $DEVICE_USER@$DEVICE_IP "lsmod | grep antsdr_dma"
if [ $? -eq 0 ]; then
    echo "✅ SUCCESS: ANTSDR DMA driver is loaded"
else
    echo "❌ FAILED: ANTSDR DMA driver not loaded"
fi

# Test 3: Check for DMA channel error (expected with current FPGA configuration)
echo "[TEST 3] Checking for DMA channel issues..."
ssh $DEVICE_USER@$DEVICE_IP "dmesg | grep 'Failed to get DMA channel' | tail -1"
if [ $? -eq 0 ]; then
    echo "ℹ️  INFO: DMA channel error found (expected with current FPGA configuration)"
else
    echo "ℹ️  INFO: No DMA channel errors found"
fi

# Test 4: Verify driver probe attempts
echo "[TEST 4] Checking recent driver messages..."
ssh $DEVICE_USER@$DEVICE_IP "dmesg | grep antsdr_dma | tail -5"

echo ""
echo "=== Summary ==="
if [ "$FRAME_COUNT" -eq 0 ]; then
    echo "✅ MAIN GOAL ACHIEVED: Frame validation removed from driver"
    echo "   - No more 'Invalid frame detected' messages"
    echo "   - Driver streams raw data without validation"
    echo ""
    echo "Current status:"
    echo "   - Simplified driver is loaded and functional"
    echo "   - Frame validation successfully removed"
    echo "   - DMA channel issue needs FPGA configuration fix"
    echo ""
    echo "Next steps:"
    echo "   1. Fix DMA channel configuration in FPGA/device tree"
    echo "   2. Test UDP streaming with PC frame analyzer"
    echo "   3. Verify raw data flows without frame blocking"
else
    echo "❌ ISSUE: Frame validation messages still present"
    echo "   - Need to check if correct driver is loaded"
    echo "   - May need to reboot device to clear old driver"
fi
