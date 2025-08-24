# FIFO Overflow Fix - Data Reader Thread

## Problem Identified
The ANTSDR driver was experiencing FIFO overflow issues with messages like:
```
UDP still send: 208 bytes: FIFO full, dropping data
```

## Root Cause Analysis
The issue was that the driver has TWO mechanisms for draining the FIFO:

1. **UDP transmission** via `antsdr_udp_work()` - removes data with `kfifo_out()` and sends via UDP
2. **User space reads** via `antsdr_dma_read()` - removes data with `kfifo_out()` when app calls `read()`

**The problem:** The remote control app never calls `read()` on the device file descriptor!

- DMA transfers complete → data added to FIFO via `kfifo_in()`
- UDP worker sends some data via `kfifo_out()` 
- **But if UDP fails or gets backed up, FIFO fills up completely**
- No other mechanism was draining the FIFO since app never called `read()`

## Solution Implemented
Added a **data reader thread** to the remote control app that:

1. **Continuously reads data** from the device file descriptor via `read()`
2. **Drains the FIFO** to prevent overflow even if UDP transmission fails
3. **Runs in parallel** with UDP transmission for maximum throughput
4. **Logs activity** every 100 reads to show it's working

## Key Changes Made

### 1. Added Data Reader Thread (`antsdr_dma_remote_control.c`)
```c
static pthread_t data_reader_thread;
static bool data_reader_active = false;

static void* data_reader_thread_func(void* arg)
{
    while (data_reader_active && keep_running) {
        bytes_read = read(device_fd, buffer, FIXED_TRANSFER_SIZE * 4);
        if (bytes_read > 0) {
            // Successfully drained data from FIFO
            total_bytes += bytes_read;
            read_count++;
        }
        // Handle errors and delays...
    }
}
```

### 2. Integrated with Streaming Control
- **start_streaming()** now starts both UDP streaming AND data reader thread
- **stop_streaming()** stops both UDP streaming AND data reader thread  
- **Cleanup** ensures data reader thread is properly terminated

## How It Works

1. **DMA transfers complete** → data goes into FIFO via `kfifo_in()`
2. **UDP worker** removes some data via `kfifo_out()` and sends UDP packets
3. **Data reader thread** removes remaining data via `kfifo_out()` through device `read()`
4. **FIFO never fills up** because there are now two consumers draining it

## Expected Results

- **No more FIFO overflow** messages
- **Continuous streaming** without dropping data
- **UDP packets** still sent (if network is working)
- **Data reader logs** show FIFO drain activity every 100 reads

## Testing

1. Deploy updated remote control app: `antsdr_dma_remote_control_with_fifo_drain`
2. Start streaming as usual
3. Look for "Data reader thread started" message
4. Monitor for "Data reader: drained X bytes" periodic logs
5. Verify no more "FIFO full, dropping data" errors

## Deployment

The fixed app is in: `/home/madlink306/Desktop/antsdr_e200/antsdr-fw-patch/plutosdr-fw/build/antsdr_dma_remote_control_fixed`

Copy to device: `scp build/antsdr_dma_remote_control_fixed root@192.168.1.12:~/`
