#!/bin/bash

# Script to remove all printk console logging from antsdr_dma.c
# Keeps only file exports for debugging

DRIVER_FILE="/home/madlink306/Desktop/antsdr_e200/antsdr-fw-patch/plutosdr-fw/linux/drivers/misc/antsdr_dma/antsdr_dma.c"

echo "Creating backup of driver file..."
cp "$DRIVER_FILE" "${DRIVER_FILE}.backup"

echo "Removing printk statements from driver..."

# Remove printk lines but keep essential dev_info/dev_err for critical errors
sed -i '/printk(KERN_INFO "ANTSDR:/d' "$DRIVER_FILE"

# Remove individual printk lines that were found in the grep search
sed -i '/printk.*ANTSDR.*Word\[/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*Frame too small/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*Header found/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*Misaligned header/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*No valid header/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*Found footer/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*Adding.*detection buffer/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*Processing accumulated/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*Short pulse mode/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*Invalid.*footer/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*Long pulse mode/d' "$DRIVER_FILE"
sed -i '/printk.*ANTSDR.*Valid.*pulse frame/d' "$DRIVER_FILE"

echo "Removed printk console logging statements."
echo "Backup saved as: ${DRIVER_FILE}.backup"
echo "File exports for debugging are preserved."
