# Missing Frame Counter Implementation

## Overview
Added DMA missing frame counter to UDP protocol and PC application for real-time monitoring of dropped frames in ANTSDR E200 system.

## Changes Made

### 1. Kernel Driver (antsdr_dma.c)

#### Device Structure
- Added `missing_frame_count` field to `struct antsdr_dma_device`
- Tracks total number of missing frames detected since driver start

#### Frame Parsing Logic (antsdr_parse_fpga_frame)
- Calculates missing frames: `(int)dma_dev->total_frames_processed - (int)frame_counter - 1`
- Updates device's missing frame counter
- Logs missing frame events when `ANTSDR_DEBUG_CONSOLE = 1`

#### UDP Packet Protocol
- Expanded packet header from 44 to 48 bytes (11 to 12 fields)
- Added `missing_frame_count` as field 12 in UDP packet header
- Updated packet creation in `antsdr_send_udp_packet()` function

### 2. PC Application (antsdr_control_RF.py)

#### Protocol Constants
- Updated `ANTSDR_PACKET_HEADER_SIZE = 48` bytes
- Modified `PacketHeader` class to parse 12 fields instead of 11

#### GUI Enhancement
- Added `missing_frames_var` display in status frame
- Shows "Missing Frames: X" in device status panel

#### Statistics Tracking
- Added `missing_frames_total` to stats dictionary
- Real-time extraction from UDP packet headers
- Display updates every second in status loop

## Protocol Specification

### UDP Packet Header (48 bytes)
```c
struct {
    uint32_t magic;              // 0xABCDEF01
    uint32_t sequence_num;       // Packet sequence number
    uint32_t total_fragments;    // Total fragments in frame
    uint32_t fragment_num;       // Current fragment number (0-based)
    uint32_t payload_length;     // Payload bytes in this packet
    uint32_t frame_payload_total; // Total frame payload bytes
    uint32_t frame_counter;      // FPGA frame counter
    uint32_t payload_words;      // Number of 32-bit words in frame
    uint32_t checksum;           // CRC32 of payload
    uint32_t reserved1;          // Future use
    uint32_t reserved2;          // Future use
    uint32_t missing_frame_count; // Total missing frames detected
}
```

### Frame Detection Algorithm
1. Search for header pattern (0xFFFFFFFE)
2. Find matching footer pattern (0xFFFFFFFF)
3. Calculate frame length based on pattern positions
4. Extract frame counter from position before footer
5. Calculate missing frames: `processed_count - frame_counter - 1`

## Testing

### Compilation Verification
- ✅ Kernel module compiles successfully
- ✅ Python application syntax validated
- ✅ No compilation errors

### Expected Behavior
1. **Normal Operation**: Missing frame count should remain 0 or low
2. **Frame Drops**: Counter increments when FPGA skips frame numbers
3. **GUI Display**: Real-time missing frame count in status panel
4. **Debug Logging**: Missing frame events logged to kernel messages

## Usage

### Deployment
```bash
# Build and deploy kernel module
make antsdr_dma.ko
./deploy_firmware.sh

# Run PC application
cd PC_app
python3 antsdr_control_RF.py
```

### Monitoring
- Watch "Missing Frames" field in PC application status panel
- Check kernel logs for debug messages: `dmesg | grep antsdr`
- Missing frame rate indicates system performance

## Benefits
- Real-time frame drop detection
- Performance monitoring capability  
- Network protocol integrity validation
- System health assessment
