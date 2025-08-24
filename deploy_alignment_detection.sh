#!/bin/bash

echo "================================================"
echo "ANTSDR Frame Alignment Detection Deployment"
echo "================================================"

DEVICE_IP="192.168.1.12"
DEVICE_USER="root"

echo "[INFO] Deploying enhanced driver and alignment test tool..."

# Check if device is reachable
ping -c 1 $DEVICE_IP > /dev/null 2>&1
if [ $? -ne 0 ]; then
    echo "[ERROR] Device $DEVICE_IP is not reachable"
    exit 1
fi

echo "[INFO] Device $DEVICE_IP is reachable"

# Copy enhanced driver module
echo "[INFO] Copying enhanced driver module..."
scp build/antsdr_dma.ko $DEVICE_USER@$DEVICE_IP:/tmp/
if [ $? -ne 0 ]; then
    echo "[ERROR] Failed to copy driver module"
    exit 1
fi

# Copy alignment test tool
echo "[INFO] Copying alignment test tool..."
scp antsdr_alignment_test $DEVICE_USER@$DEVICE_IP:/tmp/
if [ $? -ne 0 ]; then
    echo "[ERROR] Failed to copy alignment test tool"
    exit 1
fi

# Deploy and load driver on device
echo "[INFO] Loading enhanced driver on device..."
ssh $DEVICE_USER@$DEVICE_IP << 'EOF'
    echo "[DEVICE] Unloading existing driver..."
    rmmod antsdr_dma 2>/dev/null
    
    echo "[DEVICE] Loading enhanced driver..."
    insmod /tmp/antsdr_dma.ko
    
    if [ $? -eq 0 ]; then
        echo "[DEVICE] Enhanced driver loaded successfully"
        lsmod | grep antsdr_dma
        ls -l /dev/antsdr_dma
    else
        echo "[DEVICE] Failed to load enhanced driver"
        dmesg | tail -10
        exit 1
    fi
    
    echo "[DEVICE] Making alignment test tool executable..."
    chmod +x /tmp/antsdr_alignment_test
    
    echo "[DEVICE] Ready for frame alignment testing"
EOF

if [ $? -eq 0 ]; then
    echo "[SUCCESS] Deployment completed successfully!"
    echo ""
    echo "Next steps:"
    echo "1. SSH to device: ssh $DEVICE_USER@$DEVICE_IP"
    echo "2. Run alignment test: /tmp/antsdr_alignment_test 60"
    echo "3. Monitor kernel logs: dmesg -w | grep antsdr"
    echo ""
    echo "For detailed analysis, see: FRAME_ALIGNMENT_ENHANCEMENT.md"
else
    echo "[ERROR] Deployment failed"
    exit 1
fi
