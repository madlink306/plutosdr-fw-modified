# ANTSDR UDP Streaming Fix Summary

## Issue Resolution

### Problem Identified
The ANTSDR DMA driver was successfully detecting and parsing 403-word frames with the new frame counter format, but **no UDP packets were being sent** because the UDP destination address was never configured.

### Root Cause Analysis
1. ✅ **Frame Detection**: Working correctly - frames detected at proper 403-word boundaries
2. ✅ **Frame Parsing**: Working correctly - payload extracted properly (400 words)  
3. ✅ **Frame Queuing**: Working correctly - frames queued to ring buffer
4. ✅ **UDP Work Scheduling**: Working correctly - UDP work scheduled
5. ✅ **UDP Socket Creation**: Working correctly - socket created in probe function
6. ❌ **UDP Destination Setup**: **MISSING** - `dest_set` flag was never set to true

### Solution Implemented
Added default UDP destination configuration in the driver probe function:

```c
/* Set default UDP destination: 192.168.1.125:12288 */
dma_dev->dest_addr.sin_family = AF_INET;
dma_dev->dest_addr.sin_addr.s_addr = htonl((192 << 24) | (168 << 16) | (1 << 8) | 125); /* 192.168.1.125 */
dma_dev->dest_addr.sin_port = htons(12288); /* Port 12288 */
dma_dev->dest_set = true;
```

## Frame Format Updates (Previously Completed)

### Changes Made
Updated both DMA drivers to handle the new FPGA frame format with frame counter:

**Old Format:**
- Long pulse: Header (1) + Payload (400) + Footer (1) = **402 words** (1608 bytes)
- Short pulse: Header (1) + Payload (50) + Footer (1) = **52 words** (208 bytes)

**New Format:**
- Long pulse: Header (1) + Payload (400) + Frame Counter (1) + Footer (1) = **403 words** (1612 bytes)
- Short pulse: Header (1) + Payload (50) + Frame Counter (1) + Footer (1) = **53 words** (212 bytes)

### Files Updated
1. `linux/drivers/misc/antsdr_dma/antsdr_dma.c` - Original DMA driver
2. `linux/drivers/misc/antsdr_dma/antsdr_dma_direct.c` - Direct register driver
3. `FPGA_DATA_FORMAT.md` - Documentation
4. `PROJECT_CONTEXT.MD` - Project documentation

## Network Configuration

### Default Settings
- **Destination IP**: 192.168.1.125
- **Destination Port**: 12288
- **Protocol**: UDP
- **Packet Size**: 1400 bytes maximum (MTU limitation)
- **Fragmentation**: Long frames (1600 bytes payload) split into 2 UDP packets

### IOCTL Interface
The driver still supports dynamic UDP destination configuration via IOCTL:
- `ANTSDR_IOC_SET_UDP_DEST` - Set custom UDP destination
- Applications can override the default destination if needed

## Testing Tools Created

### 1. UDP Configuration Tool (`antsdr_udp_config.py`)
```bash
python3 antsdr_udp_config.py <dest_ip> <dest_port> <pulse_mode>
```
- Configures UDP destination via IOCTL
- Sets pulse mode (0=short, 1=long)
- Starts streaming

### 2. UDP Receiver Tool (`antsdr_udp_receiver.py`)
```bash
python3 antsdr_udp_receiver.py <listen_port>
```
- Receives and analyzes ANTSDR UDP packets
- Validates packet headers and structure
- Provides real-time statistics

### 3. Quick Test Script (`test_udp_streaming.sh`)
```bash
./test_udp_streaming.sh
```
- Simple test for default UDP configuration
- Listens on port 12288 for incoming packets

## Expected Results

### After Driver Load
1. Driver automatically creates UDP socket
2. Sets default destination to 192.168.1.125:12288
3. Ready to stream when DMA is started

### During Streaming
1. FPGA generates 403-word frames (long pulse) or 53-word frames (short pulse)
2. Driver detects frame boundaries using header/footer markers
3. Extracts 400-word or 50-word payload data
4. Fragments large payloads into 1400-byte UDP packets
5. Sends UDP packets to configured destination

### Network Traffic
- **Long pulse mode**: ~2 UDP packets per frame (1600 bytes payload)
- **Short pulse mode**: ~1 UDP packet per frame (200 bytes payload)
- Packet rate depends on FPGA frame generation rate

## Verification Steps

1. **Load the updated driver**:
   ```bash
   insmod build/antsdr_dma.ko
   ```

2. **Check driver logs**:
   ```bash
   dmesg | tail -20
   ```
   Should show: "Default UDP destination set to 192.168.1.125:12288"

3. **Start UDP receiver** (on PC with IP 192.168.1.125):
   ```bash
   python3 antsdr_udp_receiver.py 12288
   ```

4. **Start DMA streaming** (triggers frame processing and UDP sending):
   ```bash
   echo 1 > /sys/class/gpio/gpio*/value  # Enable FPGA
   # Or use application to start streaming via IOCTL
   ```

5. **Verify packets** are received on the PC

## Notes

- The default IP 192.168.1.125 should match the PC's IP address where data will be received
- Port 12288 can be changed by modifying the driver source or using IOCTL
- Frame format is now correctly handled with the new frame counter
- Both DMA engine and direct register drivers are updated consistently
