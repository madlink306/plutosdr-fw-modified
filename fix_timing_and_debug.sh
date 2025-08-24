#!/bin/bash

# Remove timing issues and debug prints from ANTSDR DMA driver

DRIVER_FILE="linux/drivers/misc/antsdr_dma/antsdr_dma.c"

echo "Removing problematic timing and debug output from ANTSDR DMA driver..."

# Replace problematic msleep calls in hot paths
# 1. Remove 50ms sleep in start function (way too long for 500μs intervals)
sed -i 's/msleep(50);.*$/\/\* Removed - too slow for 500μs packet intervals \*\//' "$DRIVER_FILE"

# 2. Remove 10ms sleep (still too long)
sed -i 's/msleep(10);.*$/\/\* Removed - too slow for 500μs packet intervals \*\//' "$DRIVER_FILE"

# 3. Replace 1ms sleep with microsecond delay
sed -i 's/msleep(1);/udelay(100); \/\* Short hardware settling time \*\//' "$DRIVER_FILE"

# Replace dev_info calls with debug macros
sed -i 's/dev_info(dma_dev->dev,/antsdr_debug_log(/g' "$DRIVER_FILE"

# Replace remaining debug messages that should be quiet
sed -i 's/dev_warn_ratelimited(dma_dev->dev,/antsdr_debug_log(/g' "$DRIVER_FILE"

# Keep only critical error messages, replace info/warn with debug
sed -i 's/dev_warn(dma_dev->dev, "Frame buffer overflow/antsdr_debug_log("Frame buffer overflow/g' "$DRIVER_FILE"
sed -i 's/dev_warn(dma_dev->dev, "Data size/antsdr_debug_log("Data size/g' "$DRIVER_FILE"
sed -i 's/dev_warn(dma_dev->dev, "No data generation/antsdr_debug_log("No data generation/g' "$DRIVER_FILE"

echo "Driver timing and debug output cleanup completed"
echo "Removed:"
echo "  - 50ms sleeps (100x too slow for 500μs intervals)"
echo "  - 10ms sleeps (20x too slow)"
echo "  - Converted dev_info/dev_warn to debug macros"
echo "  - Reduced 1ms sleep to 100μs delay"
