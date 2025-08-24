# ANTSDR DMA Cache Coherency Fix

## Problem Identified

### 🚨 **Cache Coherency Issue**
The frame data analysis revealed **stale cached data** instead of fresh DMA transfers:

```
Frame Data Analysis:
0000: 0x00000000 0x00000000 0x00000000 0x00000000 0x00000163 0x00000163...
```

**Symptoms:**
- ❌ **No valid FPGA headers** (`0xFFFFFFFE` expected)
- ❌ **Repetitive pattern** (`0x00000163` = I=0, Q=355) 
- ❌ **Missing frame structure** (no header/footer boundaries)
- ❌ **Random footer** appearing mid-frame
- ❌ **Stale data from previous operations**

### 🔍 **Root Cause**
Despite using `dma_alloc_coherent()`, ARM processors with cache can still have coherency issues when:
1. **CPU reads DMA buffer** without cache invalidation
2. **CPU cache contains old data** from previous operations
3. **DMA writes to memory** but CPU reads cached version

## 💡 **Solution Implemented**

### **Cache Synchronization Strategy**

#### **1. Before DMA Transfer (CPU → Device)**
```c
/* Ensure cache coherency before DMA transfer */
dma_sync_single_for_device(dma_dev->rx_chan->device->dev,
                          dma_handle,
                          transfer_size,
                          DMA_FROM_DEVICE);
```

#### **2. After DMA Transfer (Device → CPU)**  
```c
/* CRITICAL: Invalidate CPU cache to ensure we read fresh DMA data */
dma_sync_single_for_cpu(dma_dev->rx_chan->device->dev, 
                       current_handle, 
                       transfer_size, 
                       DMA_FROM_DEVICE);
```

### **Implementation Details**

| **Location** | **Function** | **Purpose** |
|-------------|-------------|-------------|
| `antsdr_submit_dma_transfer()` | `dma_sync_single_for_device()` | Flush CPU cache before DMA writes |
| `antsdr_dma_callback()` | `dma_sync_single_for_cpu()` | Invalidate cache before CPU reads |

### **Cache API Used**

- **`dma_sync_single_for_device()`**: Flushes CPU cache to RAM before DMA access
- **`dma_sync_single_for_cpu()`**: Invalidates CPU cache after DMA completion
- **Direction**: `DMA_FROM_DEVICE` (FPGA → Memory → CPU)

## 🔧 **Code Changes**

### **Added Header**
```c
#include <asm/cacheflush.h>
```

### **DMA Submit Enhancement**
```c
static int antsdr_submit_dma_transfer(struct antsdr_dma_dev *dma_dev)
{
    // ... existing code ...
    
    /* Ensure cache coherency before DMA transfer */
    dma_sync_single_for_device(dma_dev->rx_chan->device->dev,
                              dma_handle,
                              transfer_size,
                              DMA_FROM_DEVICE);
                              
    /* Prepare DMA transfer */
    desc = dmaengine_prep_slave_single(...);
```

### **DMA Callback Enhancement**  
```c
static void antsdr_dma_callback(void *data)
{
    // ... status checks ...
    
    if (dma_dev->dest_set) {
        void *current_buffer = antsdr_get_current_buffer(dma_dev);
        dma_addr_t current_handle = antsdr_get_current_handle(dma_dev);
        
        /* CRITICAL: Invalidate CPU cache to ensure we read fresh DMA data */
        dma_sync_single_for_cpu(dma_dev->rx_chan->device->dev, 
                               current_handle, 
                               transfer_size, 
                               DMA_FROM_DEVICE);
        
        /* Now safely read the DMA data */
        ret = antsdr_parse_fpga_frame(dma_dev, current_buffer, ...);
```

## 📊 **Expected Results**

### **Before Fix:**
```
0000: 0x00000000 0x00000000 0x00000163 0x00000163  # Stale cached data
0008: 0x00000163 0x00000163 0x00000163 0x00000163  # Repetitive pattern
```

### **After Fix:**
```
0000: 0xFFFFFFFE 0x12345678 0x87654321 0xABCDEF01  # Fresh FPGA data
0008: 0x11223344 0x55667788 0x99AABBCC 0xDDEEFF00  # Real payload
```

## 🧪 **Testing Strategy**

1. **Deploy Fixed Driver:**
   ```bash
   make devbuild
   make deploy-firmware
   ```

2. **Capture New Frame Data:**
   ```bash
   # On target, restart driver and capture frames
   ssh root@192.168.1.12 'rmmod antsdr_dma && insmod antsdr_dma.ko'
   scp root@192.168.1.12:/tmp/*.txt Frame_debug/
   ```

3. **Validate Frame Structure:**
   - ✅ **Valid headers** (`0xFFFFFFFE` at word 0)
   - ✅ **Valid footers** (`0xFFFFFFFF` at expected positions)
   - ✅ **Varying data patterns** (not repetitive)
   - ✅ **Proper frame boundaries**

## 🎯 **Cache Coherency Best Practices**

1. **Always sync before CPU reads DMA data**
2. **Always sync before device accesses CPU data**  
3. **Use correct direction flags** (`DMA_FROM_DEVICE` vs `DMA_TO_DEVICE`)
4. **Sync entire transfer size**, not partial buffers
5. **Don't rely on `dma_alloc_coherent()` alone** on ARM with caches

This fix ensures that the ANTSDR DMA driver reads **fresh, valid FPGA data** instead of stale cached values.
