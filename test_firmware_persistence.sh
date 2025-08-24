#!/bin/bash
#
# Test script to verify ANTSDR firmware persistence
# This script verifies that the ANTSDR driver and applications are properly
# included in the firmware and will persist after reboot
#

echo "=== ANTSDR Firmware Persistence Test ==="
echo ""

# Check if we have the required build artifacts
echo "1. Checking build artifacts..."
if [ -f "build/antsdr_dma.ko" ]; then
    echo "   ✓ ANTSDR DMA driver: build/antsdr_dma.ko"
else
    echo "   ✗ ANTSDR DMA driver: build/antsdr_dma.ko (missing)"
    exit 1
fi

if [ -f "build/antsdr_dma_remote_control" ]; then
    echo "   ✓ Remote control app: build/antsdr_dma_remote_control"
else
    echo "   ✗ Remote control app: build/antsdr_dma_remote_control (missing)"
    exit 1
fi

if [ -f "build/antsdr_dma_test" ]; then
    echo "   ✓ Test application: build/antsdr_dma_test"
else
    echo "   ✗ Test application: build/antsdr_dma_test (missing)"
    exit 1
fi

# Check if startup script exists
echo ""
echo "2. Checking startup script..."
if [ -f "buildroot/board/e200/S99antsdr" ]; then
    echo "   ✓ Startup script: buildroot/board/e200/S99antsdr"
else
    echo "   ✗ Startup script: buildroot/board/e200/S99antsdr (missing)"
    exit 1
fi

# Check if post-build script includes ANTSDR
echo ""
echo "3. Checking post-build script..."
if grep -q "ANTSDR DMA driver" buildroot/board/e200/post-build.sh; then
    echo "   ✓ Post-build script includes ANTSDR components"
else
    echo "   ✗ Post-build script missing ANTSDR components"
    exit 1
fi

echo ""
echo "4. Board connectivity test..."
ping -c 1 192.168.1.12 > /dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "   ✓ E200 board reachable at 192.168.1.12"
    
    # Test SSH connectivity
    ssh -o ConnectTimeout=5 -o BatchMode=yes root@192.168.1.12 'echo "SSH OK"' > /dev/null 2>&1
    if [ $? -eq 0 ]; then
        echo "   ✓ SSH connection to E200 board working"
        
        # Check if update_frm.sh exists on target
        ssh root@192.168.1.12 'test -f /tmp/update_frm.sh || test -f /sbin/update_frm.sh' > /dev/null 2>&1
        if [ $? -eq 0 ]; then
            echo "   ✓ update_frm.sh available on target board"
        else
            echo "   ⚠ update_frm.sh not found - firmware update may fail"
        fi
    else
        echo "   ✗ SSH connection failed - check authentication"
    fi
else
    echo "   ✗ E200 board not reachable at 192.168.1.12"
    echo "     Please ensure the board is connected and powered on"
fi

echo ""
echo "=== Summary ==="
echo "To deploy persistent firmware that survives reboots:"
echo "1. Run: make build/e200.frm"
echo "2. Run: make firmware-update"
echo "3. After reboot, the ANTSDR driver will auto-load"
echo "4. Remote control will be available on port 12345"
echo ""
echo "Test completed!"
