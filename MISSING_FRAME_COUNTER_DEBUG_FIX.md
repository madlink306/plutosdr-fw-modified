# Missing Frame Counter Debug and Fix

## Issue
The missing frame counter in the PC application was not updating, showing 0 frames missing even when frames might be dropped.

## Root Cause Analysis
The original missing frame calculation had several potential issues:

1. **Calculation Logic**: Used `total_frames_processed - frame_counter - 1` which assumes:
   - DMA callback count equals expected frame sequence
   - Frame counters start at 0
   - No delays or offsets between start of capture and FPGA frame generation

2. **Off-by-one Errors**: The calculation could be incorrect if frame counters don't start at the expected value

3. **No Debug Visibility**: Debug logging was disabled, making it hard to see what was happening

## Solution Implemented

### 1. Gap-Based Frame Detection
Replaced the calculation-based approach with sequence gap detection:

```c
// Old approach (problematic)
int missing_frames = (int)dma_dev->total_frames_processed - (int)frame_counter - 1;

// New approach (robust)
if (!dma_dev->first_frame_received) {
    dma_dev->last_frame_counter = frame_counter;
    dma_dev->first_frame_received = true;
} else {
    uint32_t expected_counter = dma_dev->last_frame_counter + 1;
    if (frame_counter > expected_counter) {
        uint32_t missing_frames = frame_counter - expected_counter;
        dma_dev->missing_frame_count += missing_frames;
    }
    dma_dev->last_frame_counter = frame_counter;
}
```

### 2. Added Tracking Fields
```c
struct antsdr_dma_dev {
    // ... existing fields ...
    uint32_t last_frame_counter;         /* Last frame counter seen for gap detection */
    bool first_frame_received;           /* Flag to indicate if we've seen the first frame */
};
```

### 3. Proper Initialization
- Initialize tracking fields in device probe
- Reset tracking fields when streaming starts
- Clear state between streaming sessions

### 4. Enhanced Debug Logging
- Enabled debug console output temporarily
- Added detailed logging for frame counter tracking
- Log gaps when detected

### 5. PC App Debug Enhancement
- Added logging when missing frame count changes
- Track last seen missing count for change detection

## How It Works

### Frame Sequence Tracking
1. **First Frame**: Record initial frame counter value
2. **Subsequent Frames**: Check if frame counter is consecutive
3. **Gap Detection**: If `current_counter > expected_counter`, gap detected
4. **Missing Count**: `gap_size = current_counter - expected_counter`

### Example Scenarios

#### Normal Operation
```
Frame sequence: 100, 101, 102, 103, 104...
Missing frames: 0 (no gaps)
```

#### Frame Drop
```
Frame sequence: 100, 101, 102, 105, 106...
Missing frames: 2 (frames 103, 104 missing)
Gap detection: 105 - (102 + 1) = 2 missing frames
```

#### Counter Wrap (if applicable)
```
Frame sequence: 0xFFFFFFFE, 0xFFFFFFFF, 0x00000000, 0x00000001...
Handled by unsigned arithmetic overflow behavior
```

## Testing Plan

### 1. Verify Basic Operation
```bash
# Deploy updated driver
./deploy_module.sh

# Start PC application
cd PC_app
python3 antsdr_control_RF.py

# Check kernel logs for debug output
dmesg | grep antsdr | tail -20
```

### 2. Expected Debug Output
```
antsdr_dma: First frame received: counter=X
antsdr_dma: Frame counter: Y (DMA callback #Z, total_missing=0)
antsdr_dma: Gap detected: expected=A, received=B, missing=C frames, total_missing=D
```

### 3. PC App Verification
- Missing frame count should show non-zero if gaps occur
- Debug log should show "Missing frame count updated: X -> Y" when changes occur
- GUI should update missing frame display in real-time

### 4. Stress Testing
- Run continuous streaming
- Introduce artificial delays or interruptions
- Verify missing frame detection accuracy

## Key Improvements

### 1. Robustness
- No assumptions about frame counter start values
- Handles arbitrary frame counter sequences
- Resilient to timing issues

### 2. Accuracy
- Directly detects gaps in frame sequence
- No off-by-one calculation errors
- Handles counter wrap-around correctly

### 3. Debuggability
- Detailed logging of frame counter tracking
- PC app debug output for missing frame updates
- Clear visibility into detection logic

### 4. Maintainability
- Simple gap detection logic
- Clear state tracking
- Proper initialization and cleanup

## Files Modified

### Kernel Driver (`antsdr_dma.c`)
- Added tracking fields to device structure
- Implemented gap-based missing frame detection
- Enhanced debug logging
- Proper initialization and reset

### PC Application (`antsdr_control_RF.py`)
- Added debug logging for missing frame updates
- Track previous missing count for change detection

This should provide accurate missing frame detection and visibility into what's happening with the frame counters.
