#!/bin/bash

# Build script for ANTSDR DMA Direct Register Driver

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUTOSDR_DIR="$SCRIPT_DIR"

echo "Building ANTSDR DMA Direct Register Driver..."

# Check if we're in the right directory
if [ ! -f "linux/drivers/misc/antsdr_dma/antsdr_dma_direct.c" ]; then
    echo "Error: antsdr_dma_direct.c not found. Please run this script from the plutosdr-fw directory."
    exit 1
fi

# Enable the direct driver configuration
echo "Configuring kernel for direct DMA driver..."
cd linux

# Set up the configuration
make ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- zynq_e200_defconfig

# Enable ANTSDR_DMA_DIRECT
if grep -q "CONFIG_ANTSDR_DMA_DIRECT" .config; then
    sed -i 's/# CONFIG_ANTSDR_DMA_DIRECT is not set/CONFIG_ANTSDR_DMA_DIRECT=m/' .config
else
    echo "CONFIG_ANTSDR_DMA_DIRECT=m" >> .config
fi

# Disable original ANTSDR_DMA to avoid conflicts
sed -i 's/CONFIG_ANTSDR_DMA=m/# CONFIG_ANTSDR_DMA is not set/' .config

echo "Building ANTSDR DMA Direct module..."

# Build the module
PATH="$PLUTOSDR_DIR/buildroot/output/host/bin:$PATH" \
make -C . M=drivers/misc/antsdr_dma modules ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf-

if [ $? -eq 0 ]; then
    echo "Build successful!"
    
    # Copy the module to the build directory
    mkdir -p ../build
    cp drivers/misc/antsdr_dma/antsdr_dma_direct.ko ../build/
    
    echo "Module built: build/antsdr_dma_direct.ko"
    
    # Show module info
    echo ""
    echo "Module information:"
    arm-linux-gnueabihf-modinfo ../build/antsdr_dma_direct.ko
    
else
    echo "Build failed!"
    exit 1
fi

cd ..

echo ""
echo "To deploy the direct register driver:"
echo "1. Copy build/antsdr_dma_direct.ko to the target system"
echo "2. Load with: insmod antsdr_dma_direct.ko"
echo "3. Check with: dmesg | tail"
echo "4. Device should appear as: /dev/antsdr_dma_direct"
