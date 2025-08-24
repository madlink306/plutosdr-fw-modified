#!/bin/bash

# ANTSDR E200 Interactive GPIO Firmware Deployment Script
# This script handles password-based SSH authentication

ANTSDR_IP="${1:-192.168.1.12}"
FIRMWARE_FILE="build/e200.frm"
VERIFICATION_SCRIPT="verify_gpio_driver.sh"

echo "=== ANTSDR E200 GPIO Firmware Interactive Deployment ==="
echo "Target IP: $ANTSDR_IP"
echo "Firmware: $FIRMWARE_FILE"
echo "Date: $(date)"
echo ""

# Check if firmware file exists
if [ ! -f "$FIRMWARE_FILE" ]; then
    echo "❌ Firmware file $FIRMWARE_FILE not found!"
    echo "Please run 'make' to build the firmware first."
    exit 1
fi

# Check network connectivity
echo "1. Checking network connectivity..."
if ping -c 3 -W 5 "$ANTSDR_IP" >/dev/null 2>&1; then
    echo "   ✅ ANTSDR E200 board is reachable at $ANTSDR_IP"
else
    echo "   ❌ Cannot reach ANTSDR E200 board at $ANTSDR_IP"
    exit 1
fi

# Verify firmware integrity
echo ""
echo "2. Verifying firmware integrity..."
FILESIZE=$(stat -c%s "$FIRMWARE_FILE")
echo "   Firmware size: $FILESIZE bytes ($(echo "scale=2; $FILESIZE/1024/1024" | bc) MB)"
if [ -f "build/e200.frm.md5" ]; then
    EXPECTED_MD5=$(cat build/e200.frm.md5)
    ACTUAL_MD5=$(md5sum build/e200.itb | cut -d ' ' -f 1)
    if [ "$EXPECTED_MD5" = "$ACTUAL_MD5" ]; then
        echo "   ✅ Firmware integrity verified"
    else
        echo "   ❌ Firmware checksum mismatch!"
        echo "   Expected: $EXPECTED_MD5"
        echo "   Actual: $ACTUAL_MD5"
        exit 1
    fi
fi

echo ""
echo "3. Deploying firmware (you will be prompted for the root password)..."

# Step 1: Upload firmware
echo "   Uploading firmware file..."
if scp -o StrictHostKeyChecking=no "$FIRMWARE_FILE" root@"$ANTSDR_IP":/tmp/e200_new.frm; then
    echo "   ✅ Firmware uploaded successfully"
else
    echo "   ❌ Failed to upload firmware"
    exit 1
fi

# Step 2: Upload verification script
echo "   Uploading verification script..."
if scp -o StrictHostKeyChecking=no "$VERIFICATION_SCRIPT" root@"$ANTSDR_IP":/tmp/; then
    echo "   ✅ Verification script uploaded"
else
    echo "   ⚠️  Failed to upload verification script (non-critical)"
fi

# Step 3: Verify upload
echo "   Verifying uploaded firmware..."
LOCAL_MD5=$(md5sum "$FIRMWARE_FILE" | cut -d' ' -f1)
REMOTE_MD5=$(ssh -o StrictHostKeyChecking=no root@"$ANTSDR_IP" "md5sum /tmp/e200_new.frm | cut -d' ' -f1" 2>/dev/null)

if [ "$LOCAL_MD5" = "$REMOTE_MD5" ]; then
    echo "   ✅ Upload verified (MD5: $LOCAL_MD5)"
else
    echo "   ❌ Upload verification failed!"
    echo "   Local MD5:  $LOCAL_MD5"
    echo "   Remote MD5: $REMOTE_MD5"
    exit 1
fi

echo ""
echo "4. Installing firmware..."
echo "   ⚠️  WARNING: This will replace the current firmware and reboot the board!"
read -p "   Continue with installation? (y/N): " -n 1 -r
echo ""

if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "   Installing firmware on the board..."
    
    # Create installation script on the board
    ssh -o StrictHostKeyChecking=no root@"$ANTSDR_IP" 'cat > /tmp/install_firmware.sh << EOF
#!/bin/bash
echo "Creating backup of current firmware..."
cp /lib/firmware/pluto.frm /tmp/backup_firmware.frm 2>/dev/null || echo "No existing firmware to backup"

echo "Installing new GPIO-enabled firmware..."
cp /tmp/e200_new.frm /lib/firmware/pluto.frm
chmod +x /tmp/verify_gpio_driver.sh
sync

echo "Firmware installed successfully!"
echo "Rebooting in 3 seconds..."
sleep 3
reboot
EOF
chmod +x /tmp/install_firmware.sh
/tmp/install_firmware.sh'

    if [ $? -eq 0 ]; then
        echo "   ✅ Firmware installation initiated"
        echo "   📡 Board is rebooting..."
    else
        echo "   ❌ Installation failed"
        exit 1
    fi

    echo ""
    echo "5. Waiting for board to reboot..."
    echo "   This may take 30-60 seconds..."
    sleep 15
    
    # Wait for board to come back online
    echo "   Waiting for board to come back online..."
    for i in {1..30}; do
        if ping -c 1 -W 2 "$ANTSDR_IP" >/dev/null 2>&1; then
            echo "   ✅ Board is back online after $((15 + i*2)) seconds"
            break
        fi
        if [ $i -eq 30 ]; then
            echo "   ⚠️  Board taking longer than expected to boot"
            echo "   Please check the board status manually"
            exit 1
        fi
        echo -n "."
        sleep 2
    done
    
    echo ""
    echo "6. Verifying GPIO driver functionality..."
    sleep 5  # Give the board time to fully boot
    
    if ssh -o StrictHostKeyChecking=no root@"$ANTSDR_IP" "/tmp/verify_gpio_driver.sh" 2>/dev/null; then
        echo ""
        echo "🎉 DEPLOYMENT SUCCESSFUL! 🎉"
        echo "GPIO-enabled firmware is now running on your ANTSDR E200!"
        echo ""
        echo "The GPIO driver will:"
        echo "• Set GPIO HIGH when streaming starts"
        echo "• Set GPIO LOW when streaming stops"
        echo "• Control AXI GPIO controller at address 0x41200000"
    else
        echo ""
        echo "⚠️  Deployment completed but verification needs manual check"
        echo "Please run this command to verify manually:"
        echo "ssh root@$ANTSDR_IP '/tmp/verify_gpio_driver.sh'"
    fi
else
    echo "   Installation cancelled"
    echo "   Firmware files are uploaded to /tmp/ on the board"
    echo "   You can install manually by running:"
    echo "   ssh root@$ANTSDR_IP 'cp /tmp/e200_new.frm /lib/firmware/pluto.frm && reboot'"
fi

echo ""
echo "=== Deployment Complete ==="
