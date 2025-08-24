# ANTSDR DMA Direct Register Driver

This is an alternative implementation of the ANTSDR DMA driver that uses direct register access instead of the Linux DMA engine framework. It provides the same functionality as the original driver but with more direct control over the Xilinx AXI DMA hardware.

## Features

- **Direct Register Control**: Bypasses the DMA engine framework and controls the Xilinx AXI DMA IP directly
- **Interrupt-driven**: Uses dedicated IRQ handlers for MM2S and S2MM channels
- **Frame Processing**: Maintains the same FPGA frame detection and parsing logic
- **UDP Streaming**: Same UDP packet transmission capability
- **Ring Buffer**: Efficient data buffering system
- **Cache Coherency**: Proper cache management for ARM processors
- **Statistics**: Comprehensive transfer and error statistics

## Architecture

### Key Differences from Original Driver

1. **No DMA Engine Dependency**: Removes dependency on `XILINX_DMA` and `DMA_ENGINE`
2. **Direct Memory Mapping**: Maps DMA registers directly using `ioremap`
3. **Custom Interrupt Handlers**: Dedicated handlers for S2MM and MM2S interrupts
4. **Register-level Control**: Uses Xilinx AXI DMA register definitions from `custom_uio_dma.c`

### Register Map (Xilinx AXI DMA)

- **MM2S Control**: `0x00` - Memory to Stream control
- **MM2S Status**: `0x04` - Memory to Stream status  
- **MM2S Source Address**: `0x18` - Source buffer address
- **MM2S Transfer Length**: `0x28` - Transfer length

- **S2MM Control**: `0x30` - Stream to Memory control
- **S2MM Status**: `0x34` - Stream to Memory status
- **S2MM Destination Address**: `0x48` - Destination buffer address
- **S2MM Buffer Length**: `0x58` - Buffer length

## Building

### Requirements

- ARM cross-compiler toolchain
- Linux kernel source configured for Zynq E200
- Device tree with AXI DMA entry

### Build Steps

1. **Enable Configuration**:
   ```bash
   # Add to linux/arch/arm/configs/zynq_e200_defconfig
   CONFIG_ANTSDR_DMA_DIRECT=m
   ```

2. **Build Module**:
   ```bash
   make build/antsdr_dma_direct.ko
   ```

3. **Alternative Build**:
   ```bash
   ./build_antsdr_dma_direct.sh
   ```

## Device Tree Configuration

The driver requires the following device tree entry:

```dts
axi_dma_0: axidma@40400000 {
    compatible = "xlnx,axi-dma-1.00.a";
    reg = <0x40400000 0x10000>;
    interrupts = <0 28 IRQ_TYPE_LEVEL_HIGH>,  /* MM2S */
                 <0 29 IRQ_TYPE_LEVEL_HIGH>;  /* S2MM */
    interrupt-names = "mm2s_introut", "s2mm_introut";
    xlnx,include-sg;
    xlnx,addrwidth = <32>;
    clocks = <&clkc 15>;
};
```

## Usage

### Loading the Driver

```bash
# Load the module
insmod antsdr_dma_direct.ko

# Check device creation
ls -l /dev/antsdr_dma_direct

# View kernel messages
dmesg | tail
```

### Testing

Use the provided test script:

```bash
./test_antsdr_direct.py
```

### IOCTL Interface

The driver provides the same IOCTL interface as the original:

- `ANTSDR_IOC_START_STREAMING` - Start DMA streaming
- `ANTSDR_IOC_STOP_STREAMING` - Stop DMA streaming  
- `ANTSDR_IOC_SET_PULSE_MODE` - Set pulse mode (0=short, 1=long)
- `ANTSDR_IOC_GET_PULSE_MODE` - Get current pulse mode
- `ANTSDR_IOC_GET_STATS` - Get transfer statistics

## DMA Flow Control

### S2MM (Stream to Memory) Flow

1. **IRQ Handler**: `antsdr_s2mm_irq_handler()`
   - Triggered when S2MM transfer completes
   - Processes received FPGA frame data
   - Queues valid frames for UDP transmission
   - Submits next transfer if streaming continues

2. **Transfer Submission**: `antsdr_submit_s2mm_transfer()`
   - Configures destination address
   - Sets transfer length based on pulse mode
   - Enables interrupts and starts transfer

3. **Frame Processing**: `antsdr_parse_fpga_frame()`
   - Detects FPGA header (0xFFFFFFFE) and footer (0xFFFFFFFF)
   - Extracts payload based on pulse mode
   - Validates frame integrity

### Register Control Sequence

1. **Reset DMA**: Write `RESET_DMA` to control registers
2. **Configure Address**: Set destination address register
3. **Enable DMA**: Write `RUN_DMA | ENABLE_ALL_IRQ` to control
4. **Start Transfer**: Write length to buffer length register
5. **Wait for IRQ**: Interrupt indicates completion
6. **Check Status**: Read status register for errors

## Error Handling

- **Hardware Errors**: DMA internal/slave/decode errors detected via status registers
- **Frame Validation**: Invalid FPGA frames are dropped and counted
- **Buffer Management**: Ring buffer overflow protection
- **Cache Coherency**: Proper cache invalidation before data access

## Performance Benefits

### Compared to DMA Engine Framework

1. **Reduced Latency**: No framework overhead
2. **Better Control**: Direct register access allows fine-tuning
3. **Simplified Debugging**: Clear register state visibility
4. **Hardware-specific Optimizations**: Xilinx AXI DMA specific optimizations

### Cache Management

- Uses `dma_sync_single_for_cpu()` after transfer completion
- Uses `dma_sync_single_for_device()` before transfer start
- Ensures data consistency on ARM architecture

## Debugging

### Enable Debug Logging

Set `ANTSDR_DEBUG_CONSOLE = 1` in the driver source and rebuild.

### Useful Debug Commands

```bash
# Check interrupts
cat /proc/interrupts | grep antsdr

# Monitor DMA registers (if using devmem)
devmem 0x40400034  # S2MM Status
devmem 0x40400004  # MM2S Status

# Check device statistics
./test_antsdr_direct.py

# Kernel logs
dmesg -w
```

## Troubleshooting

### Common Issues

1. **No Device Created**:
   - Check device tree compatibility string
   - Verify register base address
   - Check interrupt numbers

2. **IRQ Not Firing**:
   - Verify interrupt configuration in device tree
   - Check DMA IP interrupt connections in FPGA
   - Ensure interrupts are enabled in control register

3. **Invalid Frame Data**:
   - Check FPGA frame format (header/footer markers)
   - Verify pulse mode setting matches FPGA output
   - Check cache coherency settings

4. **DMA Errors**:
   - Check AXI bus connectivity
   - Verify memory addresses are accessible
   - Check transfer lengths are valid

### Register Debugging

```c
// Read DMA status
u32 s2mm_status = antsdr_dma_read(dma_dev, S2MM_STATUS_REGISTER);
u32 mm2s_status = antsdr_dma_read(dma_dev, MM2S_STATUS_REGISTER);

// Check for errors
if (s2mm_status & ERROR_FLAGS) {
    printk("S2MM Error: 0x%08x\n", s2mm_status & ERROR_FLAGS);
}
```

## Comparison with Original Driver

| Feature | Original (DMA Engine) | Direct Register |
|---------|----------------------|-----------------|
| Dependencies | DMA_ENGINE, XILINX_DMA | None (basic kernel) |
| Control Method | dmaengine_* API | Direct register access |
| Interrupt Handling | DMA engine callback | Custom IRQ handlers |
| Performance | Framework overhead | Direct hardware control |
| Debugging | Limited visibility | Full register access |
| Code Complexity | Higher abstraction | Lower level control |

## Future Enhancements

1. **SG-DMA Support**: Add scatter-gather DMA capability
2. **Multi-channel**: Support multiple DMA channels
3. **Power Management**: Add suspend/resume support
4. **Error Recovery**: Enhanced error recovery mechanisms
5. **Performance Metrics**: Detailed timing measurements

## References

- Xilinx AXI DMA v7.1 LogiCORE IP Product Guide (PG021)
- `custom_uio_dma.c` - Reference implementation
- Linux Device Driver Development (kernel.org)
- ARM Cache Coherency Documentation
