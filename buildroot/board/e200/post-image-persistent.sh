#!/bin/bash
# Post-image script for ANTSDR E200 persistent filesystem SD card creation

set -e

BOARD_DIR="$(dirname $0)"
BOARD_NAME="$(basename ${BOARD_DIR})"
GENIMAGE_CFG="${BOARD_DIR}/genimage-sdcard.cfg"
GENIMAGE_TMP="${BUILD_DIR}/genimage.tmp"

# Create the images directory if it doesn't exist
mkdir -p "${BINARIES_DIR}"

# Copy the persistent U-Boot environment file
cp "${BOARD_DIR}/uEnv-persistent.txt" "${BINARIES_DIR}/uEnv.txt"

echo "Preparing SD card image with persistent filesystem..."

# Ensure we have all required files
required_files="BOOT.bin uImage devicetree.dtb rootfs.ext4"
for file in $required_files; do
    if [ ! -f "${BINARIES_DIR}/${file}" ]; then
        echo "Error: Required file ${file} not found in ${BINARIES_DIR}"
        echo "Available files:"
        ls -la "${BINARIES_DIR}/" || true
        exit 1
    fi
done

# Remove any previous genimage temporary directory
rm -rf "${GENIMAGE_TMP}"

# Generate the SD card image
echo "Creating SD card image..."
genimage \
    --rootpath "${TARGET_DIR}" \
    --tmppath "${GENIMAGE_TMP}" \
    --inputpath "${BINARIES_DIR}" \
    --outputpath "${BINARIES_DIR}" \
    --config "${GENIMAGE_CFG}"

# Check if the image was created successfully
if [ -f "${BINARIES_DIR}/sdcard.img" ]; then
    echo "Success: SD card image created at ${BINARIES_DIR}/sdcard.img"
    echo "Image size: $(du -h ${BINARIES_DIR}/sdcard.img | cut -f1)"
else
    echo "Error: Failed to create SD card image"
    exit 1
fi

# Clean up temporary files
rm -rf "${GENIMAGE_TMP}"

echo "SD card image creation completed successfully"
echo ""
echo "To use this image:"
echo "1. Flash sdcard.img to an SD card using dd or similar tool"
echo "2. Insert SD card into ANTSDR E200"
echo "3. The device will boot with persistent filesystem"
echo "4. All changes will be saved across reboots"
