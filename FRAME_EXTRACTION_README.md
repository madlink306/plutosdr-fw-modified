# ANTSDR Frame Extraction Feature

## Overview
The ANTSDR DMA driver now includes an intelligent frame extraction mechanism that can detect and extract valid frames from a data stream even when the header (0xFFFFFFFE) and footer (0xFFFFFFFF) are not at the expected buffer positions.

## Key Features

### 1. Frame Extraction Buffer
- **Size**: 8KB extraction buffer (`FRAME_EXTRACTION_BUFFER_SIZE`)
- **Purpose**: Accumulates incoming data to search for embedded frames
- **Management**: Automatically compacts buffer by removing processed data

### 2. Pulse Mode Dependent Frame Sizes
- **Pulse Mode 0**: 40 words (160 bytes) of data + header + footer = 168 bytes total
- **Pulse Mode 1**: 400 words (1600 bytes) of data + header + footer = 1608 bytes total
- **Dynamic Detection**: Automatically reads current pulse mode from GPIO

### 3. Enhanced Statistics
New statistics counters added:
- `extracted_frames`: Count of successfully extracted frames
- `valid_frames`: Count of frames that passed direct validation
- `invalid_frames`: Count of frames that failed validation

### 4. Processing Flow
1. **Direct Validation**: First tries to validate the entire DMA buffer
2. **Frame Extraction**: If validation fails, searches for embedded frames
3. **Pattern Matching**: Scans for header 0xFFFFFFFE followed by correct payload size and footer 0xFFFFFFFF
4. **Data Extraction**: Extracts only the payload data (without header/footer) for UDP transmission

## Driver Changes

### Data Structures
```c
struct antsdr_dma_dev {
    // ... existing fields ...
    uint8_t *extraction_buffer;      // Frame extraction buffer
    size_t extraction_buffer_pos;    // Current position in buffer
    // ... existing fields ...
};
```

### New Constants
```c
#define PULSE_MODE_0_FRAME_SIZE 40    // 40 words = 160 bytes
#define PULSE_MODE_1_FRAME_SIZE 400   // 400 words = 1600 bytes
#define FRAME_EXTRACTION_BUFFER_SIZE 8192  // 8KB extraction buffer
```

### New Function
- `antsdr_extract_frames()`: Core frame extraction logic that searches for valid frames in the data stream

## Application Updates

### C Application (antsdr_dma_remote_control)
- **Statistics Display**: Updated to show extracted_frames, valid_frames, invalid_frames
- **Enhanced Reporting**: More detailed frame processing statistics

### Python GUI (antsdr_control_RF.py)
- **Pulse Mode Display**: Shows current pulse mode and expected frame size
- **Status Updates**: Real-time pulse mode information in the GUI
- **Mode Feedback**: Visual confirmation when pulse mode changes

## Usage

### Setting Pulse Mode
```bash
# Set pulse mode 0 (40 words frames)
echo "set_pulse_mode 0" | nc 192.168.1.12 12345

# Set pulse mode 1 (400 words frames)  
echo "set_pulse_mode 1" | nc 192.168.1.12 12345
```

### Checking Statistics
```bash
echo "get_stats" | nc 192.168.1.12 12345
# Response: STATS: bytes=X packets=Y completions=Z errors=A valid=B invalid=C extracted=D
```

### GUI Usage
1. **Pulse Mode Control**: Use checkbox in GUI to set pulse mode
2. **Status Display**: Monitor "Mode:" field to see current pulse mode and frame size
3. **Statistics**: View frame extraction statistics in real-time

## Benefits

### 1. Improved Reliability
- Can extract valid frames even from non-aligned data streams
- Handles cases where DMA buffer boundaries don't align with frame boundaries

### 2. Flexible Frame Sizes
- Automatically adapts to different pulse modes
- Validates frame structure based on current hardware configuration

### 3. Enhanced Debugging
- Detailed statistics help identify frame processing issues
- Clear separation between direct validation and extracted frames

### 4. Robust Data Processing
- Continues processing even when some frames are corrupted
- Extracts valid data from partially corrupted buffers

## Implementation Details

### Buffer Management
- Uses circular buffer approach to handle overflow
- Efficiently searches for frame patterns using 4-byte alignment
- Removes processed data to prevent buffer overflow

### Error Handling
- Graceful degradation when frames cannot be extracted
- Maintains statistics for troubleshooting
- Logs detailed information about frame validation failures

### Performance Optimization
- Word-aligned searches for better performance
- Minimal memory copying during extraction
- Efficient buffer compaction

## Future Enhancements
- Dynamic frame size detection
- CRC validation for frame integrity
- Adaptive buffer sizing based on frame patterns
- Enhanced error recovery mechanisms
