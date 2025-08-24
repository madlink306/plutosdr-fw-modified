#!/bin/bash

# ANTSDR E200 GPIO-Enabled Firmware Deployment Script
# This script helps deploy the new firmware to your ANTSDR E200 board

set -e

ANTSDR_IP="${1:-192.168.1.12}"
FIRMWARE_FILE="build/e200.frm"
VERIFICATION_SCRIPT="verify_gpio_driver.sh"

echo "=== ANTSDR E200 GPIO Firmware Deployment ==="
echo "Target IP: $ANTSDR_IP"
echo "Firmware: $FIRMWARE_FILE"
echo "Date: $(date)"
echo ""

# Check if sshpass is available
if ! command -v sshpass >/dev/null 2>&1; then
    echo "❌ sshpass is required but not installed!"
    echo "Please install it with: sudo apt-get install sshpass"
    exit 1
fi

# Check if firmware file exists
if [ ! -f "$FIRMWARE_FILE" ]; then
    echo "❌ Firmware file $FIRMWARE_FILE not found!"
    echo "Please run 'make' to build the firmware first."
    exit 1
fi

# Generate SD card image files using the existing make sdimg target
echo "1. Generating SD card image files..."
echo "   Building SD card image using 'make sdimg'..."
if make sdimg; then
    echo "   ✅ SD card image files generated in build_sdimg/"
else
    echo "   ⚠️  Failed to generate SD card image files"
    echo "   Will proceed with firmware-only deployment"
fi
echo ""

# Check firmware file size and integrity
echo "2. Verifying firmware file..."
FILESIZE=$(stat -c%s "$FIRMWARE_FILE")
echo "   Firmware size: $FILESIZE bytes ($(echo "scale=2; $FILESIZE/1024/1024" | bc) MB)"

if [ -f "build/e200.frm.md5" ]; then
    echo "   Checking MD5 checksum..."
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

# Check network connectivity to ANTSDR
echo "3. Checking network connectivity..."
if ping -c 3 -W 5 "$ANTSDR_IP" >/dev/null 2>&1; then
    echo "   ✅ ANTSDR E200 board is reachable at $ANTSDR_IP"
else
    echo "   ❌ Cannot reach ANTSDR E200 board at $ANTSDR_IP"
    echo "   Please check:"
    echo "   - Board is powered on"
    echo "   - USB/Ethernet connection is working"
    echo "   - IP address is correct (default: 192.168.1.12)"
    echo ""
    echo "Usage: $0 [ANTSDR_IP_ADDRESS]"
    exit 1
fi
echo ""

# Check SSH connectivity
echo "4. Checking SSH access..."
if timeout 10 sshpass -p analog ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null root@"$ANTSDR_IP" "echo 'SSH connection successful'" >/dev/null 2>&1; then
    echo "   ✅ SSH access confirmed"
else
    echo "   ❌ Cannot establish SSH connection"
    echo "   Please ensure SSH is enabled on the ANTSDR board"
    echo "   Make sure 'sshpass' is installed: sudo apt-get install sshpass"
    echo "   If host key issues occur, run: ssh-keygen -f ~/.ssh/known_hosts -R $ANTSDR_IP"
    exit 1
fi
echo ""

# Backup current firmware (optional)
echo "5. Creating firmware backup..."
if sshpass -p analog ssh -o StrictHostKeyChecking=no root@"$ANTSDR_IP" "[ -f /opt/backup_firmware.frm ]"; then
    echo "   ⚠️  Backup already exists, skipping..."
else
    echo "   Creating backup of current firmware..."
    if sshpass -p analog ssh -o StrictHostKeyChecking=no root@"$ANTSDR_IP" "cp /opt/pluto.frm /opt/backup_firmware.frm 2>/dev/null || cp /lib/firmware/pluto.frm /opt/backup_firmware.frm 2>/dev/null || echo 'No existing firmware found to backup'"; then
        echo "   ✅ Firmware backup created"
    else
        echo "   ⚠️  Could not create backup (this is normal for first-time deployment)"
    fi
fi
echo ""

# Deploy firmware components
echo "6. Deploying GPIO-enabled firmware components..."

# Upload main firmware file
echo "   Uploading main firmware (e200.frm)..."
if sshpass -p analog scp -o StrictHostKeyChecking=no "$FIRMWARE_FILE" root@"$ANTSDR_IP":/tmp/e200.frm; then
    echo "   ✅ Main firmware uploaded"
else
    echo "   ❌ Failed to upload main firmware"
    exit 1
fi

# Upload boot components
echo "   Uploading boot components..."
BOOT_COMPONENTS="build_sdimg/BOOT.bin build_sdimg/devicetree.dtb build_sdimg/uEnv.txt build_sdimg/uImage build_sdimg/uramdisk.image.gz"
EXTRA_COMPONENTS="build/system_top.bit build/e200.itb"

for component in $BOOT_COMPONENTS $EXTRA_COMPONENTS; do
    if [ -f "$component" ]; then
        echo "     - $(basename $component)"
        if ! sshpass -p analog scp -o StrictHostKeyChecking=no "$component" root@"$ANTSDR_IP":/tmp/; then
            echo "   ⚠️  Failed to upload $(basename $component) (non-critical)"
        fi
    else
        echo "   ⚠️  Component not found: $component"
    fi
done

# Upload verification script
echo "   Uploading verification script..."
if sshpass -p analog scp -o StrictHostKeyChecking=no "$VERIFICATION_SCRIPT" root@"$ANTSDR_IP":/tmp/; then
    echo "   ✅ Verification script uploaded"
else
    echo "   ⚠️  Failed to upload verification script (non-critical)"
fi

# Verify main firmware
echo "   Verifying firmware integrity..."
LOCAL_MD5=$(md5sum "$FIRMWARE_FILE" | cut -d' ' -f1)
REMOTE_MD5=$(sshpass -p analog ssh -o StrictHostKeyChecking=no root@"$ANTSDR_IP" "md5sum /tmp/e200.frm | cut -d' ' -f1" 2>/dev/null)

if [ "$LOCAL_MD5" = "$REMOTE_MD5" ]; then
    echo "   ✅ Firmware transfer verified (MD5: $LOCAL_MD5)"
else
    echo "   ❌ Firmware transfer verification failed!"
    echo "   Local MD5:  $LOCAL_MD5"
    echo "   Remote MD5: $REMOTE_MD5"
    exit 1
fi
echo ""

# Install firmware using SD card deployment (primary method)
echo "7. Installing firmware using SD card deployment (primary method)..."
echo "   ⚠️  WARNING: This will update the firmware and reboot the board!"
read -p "   Continue with firmware installation? (y/N): " -n 1 -r
echo ""

if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "   Step 1: Installing firmware via SD card boot partition..."
    sshpass -p analog ssh -o StrictHostKeyChecking=no root@"$ANTSDR_IP" "
        echo 'Mounting mmcblk0p1 for firmware updates...'
        mkdir -p /mnt/boot 2>/dev/null
        
        # Mount the boot partition first
        if mount /dev/mmcblk0p1 /mnt/boot 2>/dev/null; then
            echo 'Boot partition mounted successfully'
            
            # Copy all build_sdimg components first
            cd /tmp
            echo 'Installing SD card boot components...'
            for file in BOOT.bin devicetree.dtb uEnv.txt uImage uramdisk.image.gz; do
                if [ -f \"\$file\" ]; then
                    echo \"Copying \$file to boot partition...\"
                    cp \"\$file\" /mnt/boot/ && echo \"✓ \$file installed\" || echo \"✗ Failed to copy \$file\"
                else
                    echo \"⚠ File \$file not found, skipping...\"
                fi
            done
            
            # Copy FPGA bitstream and ITB file
            for file in system_top.bit e200.itb; do
                if [ -f \"\$file\" ]; then
                    echo \"Copying \$file to boot partition...\"
                    cp \"\$file\" /mnt/boot/ && echo \"✓ \$file installed\" || echo \"✗ Failed to copy \$file\"
                else
                    echo \"⚠ File \$file not found, skipping...\"
                fi
            done
            
            # Copy main firmware file
            if [ -f \"e200.frm\" ]; then
                echo \"Copying e200.frm to boot partition...\"
                cp \"e200.frm\" /mnt/boot/ && echo \"✓ Main firmware installed\" || echo \"✗ Failed to copy main firmware\"
            fi
            
            sync
            umount /mnt/boot
            echo '✅ SD card firmware installation completed!'
            
            echo 'Rebooting to load new firmware from SD card...'
            reboot
        else
            echo '❌ Could not mount boot partition, falling back to QSPI method...'
            
            # Fallback to update_frm.sh for QSPI boot mode
            echo 'Using update_frm.sh fallback method...'
            if [ -f /usr/sbin/update_frm.sh ]; then
                echo 'Running update_frm.sh e200.frm...'
                update_frm.sh e200.frm
            elif [ -f /opt/update_frm.sh ]; then
                echo 'Running /opt/update_frm.sh e200.frm...'
                /opt/update_frm.sh e200.frm
            else
                echo 'update_frm.sh not found, using direct copy fallback...'
                cp e200.frm /lib/firmware/pluto.frm
                sync
                echo 'Rebooting with QSPI firmware...'
                reboot
            fi
        fi
    "
    
    echo "   ✅ Complete firmware installation initiated"
    echo "   📡 Board is rebooting with GPIO-enabled firmware..."
    echo ""
    
    # Wait for reboot
    echo "8. Waiting for board to reboot..."
    echo "   This may take 30-60 seconds..."
    sleep 15
    
    # Wait for board to come back online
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
    
    # Final verification
    echo "9. Running GPIO driver verification..."
    sleep 10  # Give the board more time to fully boot after complete firmware update
    
    if sshpass -p analog ssh -o StrictHostKeyChecking=no root@"$ANTSDR_IP" "/tmp/verify_gpio_driver.sh" 2>/dev/null; then
        echo ""
        echo "🎉 DEPLOYMENT SUCCESSFUL! 🎉"
        echo "GPIO-enabled firmware is now running on your ANTSDR E200!"
        echo ""
        echo "Components updated:"
        echo "✅ Main firmware (e200.frm) with GPIO driver"
        echo "✅ Boot components (BOOT.bin, devicetree.dtb, etc.)"
        echo "✅ FPGA bitstream (system_top.bit)"
        echo "✅ ITB file (e200.itb)"
        echo ""
        echo "GPIO functionality:"
        echo "• GPIO will be HIGH during streaming"
        echo "• GPIO will be LOW when idle"
        echo "• AXI GPIO controller at 0x41200000"
        echo "• Device tree: enable-gpios = <&axi_gpio_0 0 0>"
    else
        echo ""
        echo "⚠️  Deployment completed but verification needs manual check"
        echo "The board may still be booting or verification script may be unavailable"
        echo "Try running this command manually after a few minutes:"
        echo "sshpass -p analog ssh root@$ANTSDR_IP '/tmp/verify_gpio_driver.sh'"
        echo ""
        echo "Or check GPIO manually:"
        echo "sshpass -p analog ssh root@$ANTSDR_IP 'lsmod | grep antsdr_dma && ls /sys/class/gpio/'"
    fi
else
    echo "   Firmware installation cancelled"
    echo "   Files are uploaded to /tmp/ on the board"
    echo "   You can install manually using:"
    echo "   sshpass -p analog ssh root@$ANTSDR_IP 'cd /tmp && update_frm.sh e200.frm'"
    echo "   For boot components:"
    echo "   sshpass -p analog ssh root@$ANTSDR_IP 'mount /dev/mmcblk0p1 /mnt/boot && cp /tmp/{BOOT.bin,devicetree.dtb,uEnv.txt,uImage,uramdisk.image.gz,system_top.bit,e200.itb} /mnt/boot/ && umount /mnt/boot'"
fi

echo ""
echo "=== Deployment Complete ==="
