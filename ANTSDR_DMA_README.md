# ANTSDR DMA Implementation - Option 2: Custom Driver for UDP Streaming

This document describes the implementation of **Option 2** for ANTSDR E200 board - a custom Linux driver that uses Xilinx AXI DMA to stream data from FPGA via interrupt-based transfers, then forwards the data as UDP packets to a PC.

## Implementation Overview

This implementation follows the **xilinx_axidma** driver patterns and uses the standard Linux DMA engine framework to interface with the Xilinx AXI DMA IP core in the FPGA design.

### Key Components

1. **Linux Kernel Driver** (`antsdr_dma.c`)
   - Character device driver for userspace interface
   - Uses Xilinx DMA engine APIs for data transfers
   - Interrupt-driven DMA completion handling
   - UDP socket for network transmission
   - GPIO control for FPGA data generation enable

2. **Device Tree Configuration** (`zynq-e200.dtsi`)
   - Xilinx AXI DMA IP configuration at 0x40400000
   - AXI GPIO IP configuration at 0x41200000
   - ANTSDR driver binding with proper DMA channel references

3. **Test Application** (`antsdr_dma_test.c`)
   - Userspace test program following xilinx_axidma patterns
   - IOCTL interface for driver control
   - Real-time statistics and performance monitoring

4. **UDP Receiver** (`udp_receiver.py`)
   - Python script for PC-side data reception
   - Packet analysis and performance measurement

## Hardware Configuration

### Xilinx AXI DMA Configuration
- **Base Address**: 0x40400000
- **IP Version**: AXI DMA 7.1
- **Data Width**: 32 bits
- **Channel**: S2MM (Stream to Memory Mapped) for RX
- **Interrupt**: IRQ 61 (0 + 61 = SPI 29)
- **Direction**: DEV_TO_MEM (FPGA → ARM memory)

### AXI GPIO Configuration
- **Base Address**: 0x41200000
- **Purpose**: Enable/disable FPGA data generation
- **Width**: 32 bits
- **Direction**: Output from ARM to FPGA

## Driver Architecture

### DMA Flow
```
FPGA Data → AXI DMA S2MM → ARM Memory Buffer → UDP Socket → Network
              ↑
         Interrupt (IRQ 61)
```

### Key Functions

1. **antsdr_submit_dma_transfer()**
   - Configures DMA slave parameters
   - Submits asynchronous DMA transfer
   - Sets up completion callback

2. **antsdr_dma_callback()**
   - Called on DMA completion interrupt
   - Queues data for UDP transmission
   - Resubmits next DMA transfer for continuous streaming

3. **antsdr_udp_work()**
   - Work queue function for UDP transmission
   - Sends DMA data as UDP packets
   - Non-blocking network I/O

### IOCTL Interface

| IOCTL Command | Description |
|---------------|-------------|
| `ANTSDR_DMA_START` | Start DMA streaming |
| `ANTSDR_DMA_STOP` | Stop DMA streaming |
| `ANTSDR_DMA_SET_DEST` | Set UDP destination IP:Port |
| `ANTSDR_DMA_GET_STATS` | Get transfer statistics |

### Statistics Tracking

- **bytes_transferred**: Total bytes received from FPGA
- **packets_sent**: UDP packets transmitted to PC
- **dma_completions**: Number of DMA transfer completions
- **errors**: Error counter

## Kernel Configuration

The following kernel options must be enabled:

```bash
CONFIG_XILINX_DMAENGINES=y
CONFIG_XILINX_DMA=y
CONFIG_DMA_CMA=y
CONFIG_CMA=y
CONFIG_ANTSDR_DMA=m
```

### CMA Configuration
Set appropriate CMA size for DMA buffer allocation:
```bash
# In U-Boot or kernel command line
setenv bootargs "${bootargs} cma=64M"
```

## Device Tree Binding

### AXI DMA Node
```dts
axi_dma_0: axidma@40400000 {
    #dma-cells = <1>;
    compatible = "xlnx,axi-dma-7.1", "xlnx,axi-dma-1.00.a";
    reg = <0x40400000 0x10000>;
    clocks = <&clkc 15>;
    clock-names = "s_axi_lite_aclk";
    xlnx,addrwidth = <32>;

    dma-s2mm-channel@40400000 {
        compatible = "xlnx,axi-dma-s2mm-channel";
        dma-channels = <1>;
        xlnx,datawidth = <32>;
        xlnx,device-id = <0>;
        interrupts = <0 61 IRQ_TYPE_LEVEL_HIGH>;
        xlnx,include-dre;
    };
};
```

### AXI GPIO Node
```dts
axi_gpio_0: axi-gpio@41200000 {
    #gpio-cells = <2>;
    compatible = "xlnx,axi-gpio-2.0", "xlnx,xps-gpio-1.00.a";
    reg = <0x41200000 0x10000>;
    clocks = <&clkc 15>;
    clock-names = "s_axi_aclk";
    gpio-controller;
    xlnx,gpio-width = <32>;
};
```

### ANTSDR Driver Node
```dts
antsdr_dma: antsdr-dma {
    compatible = "antsdr,dma-udp";
    dmas = <&axi_dma_0 0>;
    dma-names = "rx_channel";
    enable-gpios = <&axi_gpio_0 0 0>;
};
```

## Compilation and Installation

### Driver Compilation
```bash
cd plutosdr-fw/linux
make ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- zynq_e200_defconfig
make ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- modules_prepare
make ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- drivers/misc/antsdr_dma/
```

### Test Application Compilation
```bash
cd plutosdr-fw
make -f Makefile.antsdr_test CROSS_COMPILE=arm-linux-gnueabihf-
```

## Usage Instructions

### 1. Load Driver Module
```bash
# On ANTSDR E200 board
insmod antsdr_dma.ko
# Check if device node is created
ls -l /dev/antsdr_dma
```

### 2. Start UDP Receiver on PC
```bash
# On PC (adjust IP and port as needed)
python3 udp_receiver.py -p 12345 -s
```

### 3. Run Test Application on ANTSDR
```bash
# On ANTSDR E200 board
./antsdr_dma_test -i 192.168.1.100 -p 12345 -d 30 -s
```

### 4. Monitor Performance
The test application will display real-time statistics:
```
Time:  10 s | Bytes:  1048576 | Packets:   1024 | Rate:   1.00 MB/s | PPS:   102
```

## Design Differences from ADI DMAC

This implementation specifically uses **Xilinx AXI DMA** instead of ADI's DMA controller:

| Aspect | ADI DMAC | Xilinx AXI DMA (This Implementation) |
|--------|----------|--------------------------------------|
| Purpose | AD9361 data streaming | Custom FPGA data streaming |
| Base Address | rx_dma channel | 0x40400000 (axi_dma_0) |
| API | ADI-specific APIs | Standard Linux DMA engine |
| Device Tree | `&rx_dma` reference | Custom AXI DMA node |
| Interrupt | ADI DMAC interrupt | IRQ 61 for S2MM channel |

## Troubleshooting

### Common Issues

1. **Device node not created**
   - Check if driver module loaded: `lsmod | grep antsdr_dma`
   - Verify device tree compatibility string
   - Check kernel logs: `dmesg | grep antsdr`

2. **DMA channel request fails**
   - Verify AXI DMA device tree configuration
   - Check if `dma-names = "rx_channel"` matches driver code
   - Ensure XILINX_DMA is enabled in kernel

3. **No UDP packets received**
   - Check network connectivity between ANTSDR and PC
   - Verify IP address and port configuration
   - Monitor with tcpdump: `tcpdump -i eth0 udp port 12345`

4. **DMA transfer errors**
   - Check CMA allocation: `cat /proc/meminfo | grep Cma`
   - Verify interrupt configuration in device tree
   - Check FPGA clock domains and reset signals

### Debug Commands

```bash
# Check DMA status
cat /proc/interrupts | grep dma

# Monitor CMA usage
cat /proc/meminfo | grep Cma

# Check driver statistics
./antsdr_dma_test -i 192.168.1.100 -p 12345 -d 1 -s

# Kernel debugging
echo 8 > /proc/sys/kernel/printk
dmesg -w
```

## Performance Considerations

### Expected Performance
- **Throughput**: Up to 100 MB/s (limited by Ethernet and processing)
- **Latency**: < 1ms interrupt response time
- **Packet Rate**: 10K-100K packets/second depending on packet size

### Optimization Tips
1. Increase CMA size for larger DMA buffers
2. Use CPU affinity to dedicate cores for DMA handling
3. Adjust network buffer sizes for high-throughput scenarios
4. Consider NAPI polling for very high packet rates

## Integration with xilinx_axidma

This implementation follows the patterns established by the **xilinx_axidma** project:
- Standard Linux DMA engine API usage
- Device tree binding conventions
- Interrupt-driven transfer completion
- Userspace character device interface

The main difference is the addition of UDP networking functionality for remote data streaming, making it suitable for ANTSDR's wireless applications.

## Future Enhancements

1. **Multi-channel support**: Support for both TX and RX DMA channels
2. **VDMA integration**: Support for video/image data streaming
3. **Scatter-gather DMA**: Improved performance for large transfers
4. **TCP support**: Reliable data delivery option
5. **Compression**: Real-time data compression before UDP transmission

---

**References:**
- [Xilinx AXI DMA Documentation](https://github.com/Xilinx/linux-xlnx/blob/master/Documentation/devicetree/bindings/dma/xilinx/xilinx_dma.txt)
- [xilinx_axidma GitHub Repository](https://github.com/bperez77/xilinx_axidma)
- [Linux DMA Engine Documentation](https://www.kernel.org/doc/html/latest/driver-api/dmaengine/provider.html)
```bash
cd plutosdr-fw
make -f Makefile.antsdr_test CROSS_COMPILE=arm-linux-gnueabihf-
```

## Usage

### 1. Load the Driver

The driver should automatically load when the device tree is present. Verify with:

```bash
ls -l /dev/antsdr_dma
dmesg | grep antsdr
```

### 2. Basic UDP Streaming

On the ANTSDR E200:
```bash
# Stream to PC at 192.168.1.100 port 8080
./antsdr_dma_test -i 192.168.1.100 -p 8080
```

On the PC:
```bash
# Receive UDP packets
python3 udp_receiver.py -p 8080
```

### 3. Read Data Directly

Instead of UDP streaming, you can read data directly:
```bash
./antsdr_dma_test -r
```

### 4. Monitor Statistics

```bash
./antsdr_dma_test -s
```

## Driver API

### IOCTL Commands

- `ANTSDR_IOC_START`: Start DMA streaming
- `ANTSDR_IOC_STOP`: Stop DMA streaming  
- `ANTSDR_IOC_SET_DEST`: Set UDP destination (struct sockaddr_in)
- `ANTSDR_IOC_GET_STATS`: Get transfer statistics

### File Operations

- `open()`: Open device, creates UDP socket
- `close()`: Close device, stops streaming, closes socket
- `read()`: Read data directly from DMA buffer
- `poll()`: Wait for data availability

## Performance

The driver uses:
- 4 x 4KB DMA buffers for zero-copy transfers
- Interrupt-driven completion callbacks
- Kernel work queues for UDP transmission
- FIFO buffering for data queueing

Expected performance:
- **DMA Transfer Rate**: ~100 MB/s (limited by ARM processing)
- **UDP Throughput**: ~50-80 Mbps (depends on network and packet size)
- **Latency**: ~1ms (interrupt + processing)

## Hardware Integration

### PL Design Requirements

Your FPGA design should:

1. **Data Source**: Generate data as AXI Stream
2. **Enable Control**: Use AXI GPIO output to enable/disable data generation
3. **AXI DMA**: Configure for 32-bit S2MM transfers
4. **Interrupts**: Connect DMA interrupt to ARM

### Example PL Block Design

```
[Data Generator] -> [AXI Stream] -> [AXI DMA S2MM] -> DDR Memory
       ^                                    |
[AXI GPIO Enable]                    [Interrupt] -> ARM
```

## Troubleshooting

### Driver Not Loading
- Check device tree node is present
- Verify GPIO number mapping
- Check kernel config has `CONFIG_ANTSDR_DMA=y`

### No Data Received
- Verify PL design is generating data
- Check GPIO enable signal is working
- Use direct read mode (`-r`) to test DMA

### UDP Packets Not Received
- Check firewall settings on PC
- Verify IP address and port
- Use Wireshark to monitor network traffic

### Performance Issues
- Increase CMA size: `cma=64M` in bootargs
- Check for DMA errors in dmesg
- Monitor CPU usage during transfers

## Example Output

### Successful Streaming
```bash
# ./antsdr_dma_test -i 192.168.1.100 -p 8080
Set UDP destination to 192.168.1.100:8080
Streaming to 192.168.1.100:8080 (press Ctrl+C to stop)...
Transfers: 1234, Bytes: 5054464, Packets: 1234, Errors: 0
```

### PC Receiver
```bash
# python3 udp_receiver.py -p 8080
UDP receiver listening on port 8080
Waiting for data from ANTSDR DMA driver...

First packet received from 192.168.1.10:12345
Packet size: 4096 bytes
First 16 bytes: deadbeefcafebabe1234567890abcdef

Packets:    100 | Bytes:   409600 | Rate:  100.0 pkt/s | Throughput:   3.28 Mbps
```

## Integration with PlutoSDR Firmware

The driver integrates seamlessly with the existing PlutoSDR firmware build system:

1. **Kernel**: Automatically built with `zynq_e200_defconfig`
2. **Device Tree**: Included in `zynq-e200.dtsi`  
3. **Userspace**: Test application can be added to buildroot

## Source Files

- `drivers/misc/antsdr_dma/antsdr_dma.c` - Main driver
- `drivers/misc/antsdr_dma/Kconfig` - Kernel configuration
- `drivers/misc/antsdr_dma/Makefile` - Build configuration
- `antsdr_dma_test.c` - Userspace test application
- `udp_receiver.py` - PC-side UDP receiver script
- `arch/arm/boot/dts/zynq-e200.dtsi` - Device tree configuration

## License

GPL v2 - Same as Linux kernel
