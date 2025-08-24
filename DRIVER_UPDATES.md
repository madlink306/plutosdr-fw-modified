# ANTSDR DMA Driver Updates Summary

## Changes Made

### 1. Fixed DMA Channel Request
- **Changed**: `dma_request_chan(&pdev->dev, "rx")` 
- **To**: `dma_request_slave_channel(&pdev->dev, "rx_channel")`
- **Reason**: The original function works with the existing device tree configuration

### 2. Added Pulse Mode Dependent Transfer Sizes
- **Short pulse mode**: 22 words (88 bytes)
- **Long pulse mode**: 402 words (1608 bytes)
- **Dynamic sizing**: Transfer size automatically adjusts based on pulse_mode setting

### 3. Enhanced Functions Updated

#### Buffer Size Management
- `antsdr_get_transfer_size()`: Returns correct transfer size based on pulse mode
- DMA buffers allocated with maximum size (LONG_PULSE_SIZE) to handle both modes
- Transfer operations use actual required size based on pulse mode

#### DMA Operations
- `antsdr_dma_callback()`: Uses dynamic transfer size, improved error tracking
- `antsdr_submit_dma_transfer()`: Submits transfers with correct size for current pulse mode
- `antsdr_udp_work()`: Handles variable transfer sizes for UDP transmission

#### Streaming Management
- `antsdr_dma_start_streaming()`: Shows current pulse mode and transfer size in logs
- Pulse mode IOCTL: Automatically restarts streaming when pulse mode changes during operation

### 4. Improved Logging
- Added pulse mode information to all debug messages
- Shows transfer sizes in log messages for better troubleshooting
- Enhanced error tracking in statistics

### 5. Memory Management
- DMA buffers allocated with maximum size (1608 bytes) to support both modes
- UDP work buffer allocation uses maximum size for safety
- Proper cleanup with correct buffer sizes

## Key Benefits

✅ **Fixed Driver Probe**: Driver will now successfully probe and load
✅ **Prevents DMA Mismatch**: Exact transfer sizes match FPGA expectations
✅ **Dynamic Operation**: Pulse mode can be changed during streaming without restart issues
✅ **Better Debugging**: Enhanced logging for troubleshooting transfer issues
✅ **Memory Efficient**: Single buffer allocation strategy for both modes

## Usage

The driver now automatically:
1. Uses 88 bytes for short pulse mode (pulse_mode = 0)
2. Uses 1608 bytes for long pulse mode (pulse_mode = 1)
3. Restarts streaming when pulse mode is changed during operation
4. Logs transfer sizes and pulse mode for debugging

No application changes required - the driver handles all pulse mode differences internally.
