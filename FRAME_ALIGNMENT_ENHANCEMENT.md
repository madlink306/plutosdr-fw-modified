# ANTSDR Frame Alignment Detection Enhancement

## Overview
Enhanced the ANTSDR DMA driver with comprehensive frame alignment detection to diagnose and resolve FIFO flushing issues when frame headers/footers are not correctly positioned.

## Key Features Added

### 1. Frame Alignment Analysis
- **Header/Footer Detection**: Scans entire buffer for frame markers (0xFFFFFFFE/0xFFFFFFFF)
- **Position Tracking**: Reports exact word positions of headers and footers
- **Multiple Frame Detection**: Identifies multiple frames within single buffer
- **Misalignment Diagnosis**: Detailed analysis of frame structure issues

### 2. Automatic FIFO Management
- **Auto-Flush**: Automatically flushes FIFO after 5 consecutive misaligned buffers
- **Manual Flush**: New IOCTL command for manual FIFO flushing
- **Flush Tracking**: Counts and logs all FIFO flush operations

### 3. Enhanced Diagnostics
- **Alignment Statistics**: Comprehensive tracking of buffer analysis
- **Misalignment Rates**: Percentage of buffers with alignment issues
- **Consecutive Tracking**: Monitors consecutive misaligned buffers
- **Performance Metrics**: Detailed analysis of frame processing

### 4. New IOCTL Commands
```c
#define ANTSDR_IOC_FLUSH_FIFO _IO(ANTSDR_IOC_MAGIC, 9)
#define ANTSDR_IOC_GET_ALIGNMENT_INFO _IOR(ANTSDR_IOC_MAGIC, 10, struct antsdr_alignment_info)
```

## Enhanced Driver Components

### antsdr_analyze_frame_alignment()
- Comprehensive frame marker detection
- Position analysis and logging
- Automatic FIFO flush trigger
- Misalignment tracking and statistics

### antsdr_flush_fifo()
- Safe FIFO reset operation
- Flush counter tracking
- Detailed logging of flushed data

### struct antsdr_alignment_info
```c
struct antsdr_alignment_info {
    unsigned long total_buffers_analyzed;
    unsigned long misaligned_buffers;
    unsigned long fifo_flushes;
    unsigned int last_header_position;
    unsigned int last_footer_position;
    unsigned int consecutive_misaligned;
};
```

## Deployment Instructions

### 1. Deploy Enhanced Driver
```bash
# Copy enhanced driver to device
scp build/antsdr_dma.ko root@192.168.1.12:/tmp/

# On device: Load enhanced driver
ssh root@192.168.1.12
rmmod antsdr_dma 2>/dev/null
insmod /tmp/antsdr_dma.ko
```

### 2. Deploy Alignment Test Tool
```bash
# Cross-compile test tool
make antsdr_alignment_test CC=buildroot/output/host/bin/arm-linux-gnueabihf-gcc CFLAGS="-static"

# Deploy to device
scp antsdr_alignment_test root@192.168.1.12:/tmp/
```

### 3. Run Frame Alignment Analysis
```bash
# On device: Run alignment test
ssh root@192.168.1.12
cd /tmp
./antsdr_alignment_test 60  # 60 second test

# Monitor kernel logs for detailed frame analysis
dmesg -w | grep antsdr
```

## Diagnostic Output Examples

### Perfect Alignment
```
Frame analysis: 1 headers, 1 footers found
Header positions (words): 0
Footer positions (words): 511
Valid frame received (buffer 0)
```

### Misaligned Frame
```
Frame analysis: 1 headers, 1 footers found
Header positions (words): 42
Footer positions (words): 553
Frame misalignment: first header at word 42, expected at 0
FIFO flush may be required - data before header: 0x12345678 0x9ABCDEF0 0x11223344
```

### Auto-Flush Trigger
```
Auto-flushing FIFO due to 5 consecutive misaligned buffers
FIFO flushed: 4096 bytes removed, flush count: 1
```

## Testing Procedures

### 1. Basic Alignment Test
```bash
# Start streaming and monitor alignment
./antsdr_alignment_test 30
```

### 2. Manual FIFO Flush Test
```bash
# In separate terminal on device
echo "9" > /proc/sys/kernel/printk  # Enable all kernel messages
./antsdr_test_app  # Your existing test app
# Watch for misalignment messages, then manually flush:
./antsdr_alignment_test_manual_flush
```

### 3. Long-term Stability Test
```bash
# Run extended test to check for pattern stability
./antsdr_alignment_test 300  # 5 minute test
```

## Key Diagnostic Questions Answered

1. **Are frames properly aligned?** - Header position analysis
2. **Is FIFO corrupted?** - Consecutive misalignment tracking
3. **When should FIFO be flushed?** - Auto-flush trigger logic
4. **What's the misalignment rate?** - Statistical analysis
5. **Are frame boundaries correct?** - Multi-frame detection

## Expected Results

### Good Alignment
- Headers at position 0
- Footers at expected positions
- Low misalignment rate (<10%)
- No auto-flushes needed

### Poor Alignment (FIFO Issues)
- Headers at random positions
- High misalignment rate (>50%)
- Frequent auto-flushes
- Consecutive misaligned buffers

## Troubleshooting Guide

### High Misalignment Rate
1. Check FPGA data generation timing
2. Verify DMA configuration
3. Consider FIFO buffer size adjustment
4. Monitor for hardware timing issues

### Frequent Auto-Flushes
1. Investigate data source stability
2. Check for DMA controller issues
3. Verify frame generation timing
4. Consider adjusting auto-flush threshold

### No Frame Markers Detected
1. Verify frame header/footer generation
2. Check data path configuration
3. Confirm marker values (0xFFFFFFFE/0xFFFFFFFF)
4. Test with raw data streaming mode

## Next Steps

1. Deploy enhanced driver and run alignment tests
2. Analyze misalignment patterns and rates
3. Adjust auto-flush thresholds if needed
4. Correlate alignment issues with UDP streaming problems
5. Optimize FIFO management based on test results

The enhanced driver provides comprehensive frame alignment detection that should immediately identify whether FIFO flushing issues are causing UDP streaming problems.
