/**
 * @file antsdr_dma_direct.c
 * @brief ANTSDR DMA driver with direct register access (no DMA engine)
 * Based on Xilinx AXI DMA IP with direct register control
 */

#include <linux/module.h>
#include <linux/init.h>
#include <linux/platform_device.h>
#include <linux/dma-mapping.h>
#include <linux/miscdevice.h>
#include <linux/fs.h>
#include <linux/uaccess.h>
#include <linux/ioctl.h>
#include <linux/poll.h>
#include <linux/slab.h>
#include <linux/kfifo.h>
#include <linux/workqueue.h>
#include <linux/gpio/consumer.h>
#include <linux/of.h>
#include <linux/completion.h>
#include <linux/net.h>
#include <linux/socket.h>
#include <linux/in.h>
#include <linux/delay.h>
#include <linux/types.h>
#include <linux/errno.h>
#include <linux/interrupt.h>
#include <linux/io.h>
#include <asm/cacheflush.h>
#include <net/sock.h>
#include <linux/crc32.h>

/* Boolean defines for kernel compatibility */
#ifndef bool
#define bool _Bool
#endif
#ifndef true  
#define true 1
#endif
#ifndef false
#define false 0
#endif

/* Debug configuration */
#define ANTSDR_DEBUG_CONSOLE 1  /* Enable for direct register debugging */

/* Debug logging macro */
#define antsdr_debug_log(...) \
    do { \
        if (ANTSDR_DEBUG_CONSOLE) { \
            printk(KERN_INFO "ANTSDR_DIRECT: " __VA_ARGS__); \
        } \
    } while(0)

/* Xilinx AXI DMA Register Definitions (based on custom_uio_dma.c) */
#define MM2S_CONTROL_REGISTER       0x00
#define MM2S_STATUS_REGISTER        0x04
#define MM2S_SRC_ADDRESS_REGISTER   0x18
#define MM2S_TRNSFR_LENGTH_REGISTER 0x28

#define S2MM_CONTROL_REGISTER       0x30
#define S2MM_STATUS_REGISTER        0x34
#define S2MM_DST_ADDRESS_REGISTER   0x48
#define S2MM_BUFF_LENGTH_REGISTER   0x58

/* Status Register Bit Definitions */
#define STATUS_HALTED               0x00000001
#define STATUS_IDLE                 0x00000002
#define STATUS_SG_INCLDED           0x00000008
#define STATUS_DMA_INTERNAL_ERR     0x00000010
#define STATUS_DMA_SLAVE_ERR        0x00000020
#define STATUS_DMA_DECODE_ERR       0x00000040
#define STATUS_SG_INTERNAL_ERR      0x00000100
#define STATUS_SG_SLAVE_ERR         0x00000200
#define STATUS_SG_DECODE_ERR        0x00000400
#define STATUS_IOC_IRQ              0x00001000
#define STATUS_DELAY_IRQ            0x00002000
#define STATUS_ERR_IRQ              0x00004000

/* Control Register Commands */
#define HALT_DMA                    0x00000000
#define RUN_DMA                     0x00000001
#define RESET_DMA                   0x00000004
#define ENABLE_IOC_IRQ              0x00001000
#define ENABLE_DELAY_IRQ            0x00002000
#define ENABLE_ERR_IRQ              0x00004000
#define ENABLE_ALL_IRQ              0x00007000

/* Convenience flags */
#define IOC_IRQ_FLAG                0x00001000
#define IDLE_FLAG                   0x00000002
#define ERROR_FLAGS                 (STATUS_DMA_INTERNAL_ERR | STATUS_DMA_SLAVE_ERR | \
                                     STATUS_DMA_DECODE_ERR | STATUS_SG_INTERNAL_ERR | \
                                     STATUS_SG_SLAVE_ERR | STATUS_SG_DECODE_ERR)

/* ANTSDR packet protocol definitions */
#define ANTSDR_PROTOCOL_VERSION     1
#define ANTSDR_PACKET_START_MARKER  0xABCD1234
#define ANTSDR_PACKET_END_MARKER    0x5678DCBA
#define ANTSDR_MAX_PAYLOAD_SIZE     1360  /* 1400 - header size */

/* Packet header structure (40 bytes total) */
struct antsdr_packet_header {
    uint32_t start_marker;      /* 0xABCD1234 - packet start identifier */
    uint32_t sequence_number;   /* Incremental packet sequence */
    uint32_t total_length;      /* Total length including header */
    uint32_t payload_length;    /* Data payload length only */
    uint32_t frame_id;          /* DMA frame identifier */
    uint32_t fragment_offset;   /* Offset within original DMA frame */
    uint32_t fragment_count;    /* Total fragments for this frame */
    uint32_t fragment_index;    /* Current fragment index (0-based) */
    uint32_t frame_payload_total; /* Total payload bytes for entire frame */
    uint32_t checksum;          /* CRC32 of payload data */
    uint32_t end_marker;        /* 0x5678DCBA - header end identifier */
} __attribute__((packed));

#define ANTSDR_PACKET_HEADER_SIZE   sizeof(struct antsdr_packet_header)

#define DRIVER_NAME "antsdr_dma_direct"
#define DEVICE_NAME DRIVER_NAME
#define NUM_BUFFERS 4
#define LONG_PULSE_TRANSFER_SIZE (403 * 4)   /* Long pulse: 403 words = 1612 bytes */
#define SHORT_PULSE_TRANSFER_SIZE (53 * 4)   /* Short pulse: 53 words = 212 bytes */
#define MAX_S2MM_TRANSFER_SIZE (512 * 4)     /* Maximum S2MM transfer: 512 words = 2048 bytes */
#define DEFAULT_BUFFER_SIZE LONG_PULSE_TRANSFER_SIZE  /* Use larger size as default */
#define UDP_BUFFER_SIZE (1024 * 1024)  /* Increased to 1MB for better buffering */
#define UDP_HIGH_WATER_MARK (UDP_BUFFER_SIZE / 2)  /* Trigger aggressive sending at 50% full */
#define UDP_PACKET_SIZE (ANTSDR_PACKET_HEADER_SIZE + ANTSDR_MAX_PAYLOAD_SIZE)  /* Header + payload = 1400 bytes */

/* IOCTL commands */
#define ANTSDR_IOC_MAGIC 'A'
#define ANTSDR_IOC_START_STREAMING  _IO(ANTSDR_IOC_MAGIC, 1)
#define ANTSDR_IOC_STOP_STREAMING   _IO(ANTSDR_IOC_MAGIC, 2)
#define ANTSDR_IOC_SET_UDP_DEST     _IOW(ANTSDR_IOC_MAGIC, 3, struct antsdr_udp_dest)
#define ANTSDR_IOC_GET_STATS        _IOR(ANTSDR_IOC_MAGIC, 4, struct antsdr_dma_stats)
#define ANTSDR_IOC_SET_BUFFER_SIZE  _IOW(ANTSDR_IOC_MAGIC, 5, unsigned int)
#define ANTSDR_IOC_GET_BUFFER_SIZE  _IOR(ANTSDR_IOC_MAGIC, 6, unsigned int)
#define ANTSDR_IOC_SET_PULSE_MODE   _IOW(ANTSDR_IOC_MAGIC, 7, unsigned int)
#define ANTSDR_IOC_SET_TDD_MODE     _IOW(ANTSDR_IOC_MAGIC, 8, unsigned int)
#define ANTSDR_IOC_GET_PULSE_MODE   _IOR(ANTSDR_IOC_MAGIC, 9, unsigned int)
#define ANTSDR_IOC_GET_TDD_MODE     _IOR(ANTSDR_IOC_MAGIC, 10, unsigned int)
#define ANTSDR_IOC_SET_MODE         _IOW(ANTSDR_IOC_MAGIC, 11, unsigned int)
#define ANTSDR_IOC_GET_MODE         _IOR(ANTSDR_IOC_MAGIC, 12, unsigned int)
#define ANTSDR_IOC_RESET_STATS      _IO(ANTSDR_IOC_MAGIC, 13)

/* Ring buffer configuration */
#define RING_BUFFER_COUNT           64      /* Number of ring buffers */
#define RING_BUFFER_SIZE            1600    /* Size to accommodate largest payload (long pulse = 1600 bytes) */

/* Frame detection buffer configuration */
#define FRAME_DETECTION_BUFFER_SIZE (64 * 1024)  /* 64KB buffer for frame detection */
#define MAX_FRAME_ACCUMULATION      32            /* Maximum frames to accumulate before giving up */

/* Debug and logging configuration */
#define MAX_CONSOLE_LOG_PER_SECOND  10      /* Limit console logs to 10 per second */
#define MAX_EXPORTED_FRAMES         100     /* Maximum frames to export for debugging */

/* FPGA frame format definitions */
#define FPGA_HEADER_MARKER          0xFFFFFFFE  /* Frame header marker (big endian) */
#define FPGA_FOOTER_MARKER          0xFFFFFFFF  /* Frame footer marker */
#define FPGA_LONG_PULSE_WORDS       403         /* Long pulse frame size in 32-bit words */
#define FPGA_SHORT_PULSE_WORDS      53          /* Short pulse frame size in 32-bit words */
#define FPGA_LONG_PULSE_PAYLOAD     400         /* Long pulse payload (excluding header/footer) */
#define FPGA_SHORT_PULSE_PAYLOAD    50          /* Short pulse payload (excluding header/footer) */

/* Data structures */
struct antsdr_udp_dest {
    uint32_t ip_addr;    /* Destination IP address in network byte order */
    uint16_t port;       /* Destination port in host byte order */
    uint16_t reserved;   /* Padding for alignment */
};

struct antsdr_dma_stats {
    uint64_t total_transfers;
    uint64_t successful_transfers;
    uint64_t failed_transfers;
    uint64_t bytes_transferred;
    uint64_t udp_packets_sent;
    uint64_t udp_bytes_sent;
    uint64_t udp_send_failures;
    uint64_t total_frames_processed;
    uint64_t valid_frames_extracted;
    uint64_t invalid_frames_dropped;
    uint32_t current_buffer_size;
    uint32_t current_pulse_mode;
    uint32_t current_tdd_mode;
    uint32_t ring_buffer_overruns;
    uint32_t last_error_code;
};

struct antsdr_ring_buffer {
    void *data[RING_BUFFER_COUNT];
    size_t size[RING_BUFFER_COUNT];
    unsigned int head;
    unsigned int tail;
    unsigned int count;
    spinlock_t lock;
};

/* Main device structure with direct register access */
struct antsdr_dma_dev {
    struct platform_device *pdev;
    struct device *dev;
    struct miscdevice misc_dev;
    
    /* Direct register access */
    void __iomem *regs;          /* Memory-mapped DMA registers */
    resource_size_t reg_base;    /* Physical register base address */
    resource_size_t reg_size;    /* Register space size */
    int mm2s_irq;               /* MM2S interrupt number */
    int s2mm_irq;               /* S2MM interrupt number */
    
    /* DMA buffers */
    void *dma_buffers[NUM_BUFFERS];
    dma_addr_t dma_handles[NUM_BUFFERS];
    size_t buffer_size;
    unsigned int current_buffer;
    
    /* Control flags */
    bool streaming;
    spinlock_t lock;
    
    /* UDP networking */
    struct socket *sock;
    struct sockaddr_in dest_addr;
    bool dest_set;
    bool udp_work_pending;  /* Track if UDP work is already scheduled */
    
    /* Statistics */
    struct antsdr_dma_stats stats;
    
    /* Ring buffer for UDP data */
    struct antsdr_ring_buffer ring;
    
    /* Work queue for UDP transmission */
    struct workqueue_struct *udp_wq;
    struct work_struct udp_work;
    
    /* Configuration */
    unsigned int pulse_mode;     /* 0 = short pulse (53 words), 1 = long pulse (403 words) */
    unsigned int tdd_mode;       /* TDD mode configuration */
    unsigned int mode;           /* General mode setting */
    
    /* Frame detection and processing */
    uint8_t *frame_buffer;       /* Buffer for accumulating partial frames */
    size_t frame_buffer_used;    /* Current bytes used in frame buffer */
    unsigned int frames_accumulated; /* Number of frames accumulated */
    
    /* S2MM specific fields for tracking transfers */
    size_t s2mm_requested_length;
    size_t s2mm_actual_length;
    
    /* Frame counting for debugging */
    uint32_t total_frames_processed;
    uint32_t frame_export_count;
};

/* DMA register access helpers */
static inline void antsdr_dma_write(struct antsdr_dma_dev *dma_dev, u32 offset, u32 value)
{
    writel(value, dma_dev->regs + offset);
}

static inline u32 antsdr_dma_read(struct antsdr_dma_dev *dma_dev, u32 offset)
{
    return readl(dma_dev->regs + offset);
}

/* Forward declarations */
static size_t antsdr_parse_fpga_frame(struct antsdr_dma_dev *dma_dev, const void *data, 
                                     size_t data_len, void *payload_out, size_t *payload_len);
static int antsdr_ring_init(struct antsdr_ring_buffer *ring);
static int antsdr_ring_put(struct antsdr_ring_buffer *ring, const void *data, size_t size);
static int antsdr_ring_get(struct antsdr_ring_buffer *ring, void **data, size_t *size);
static int antsdr_submit_s2mm_transfer(struct antsdr_dma_dev *dma_dev);

/* DMA status check functions */
static void antsdr_dma_s2mm_status(struct antsdr_dma_dev *dma_dev)
{
    u32 status = antsdr_dma_read(dma_dev, S2MM_STATUS_REGISTER);
    
    antsdr_debug_log("S2MM status (0x%08x): ", status);
    
    if (status & STATUS_HALTED) {
        antsdr_debug_log("Halted ");
    } else {
        antsdr_debug_log("Running ");
    }
    
    if (status & STATUS_IDLE) {
        antsdr_debug_log("Idle ");
    }
    
    if (status & ERROR_FLAGS) {
        antsdr_debug_log("ERROR(0x%x) ", status & ERROR_FLAGS);
    }
    
    if (status & STATUS_IOC_IRQ) {
        antsdr_debug_log("IOC_IRQ ");
    }
    
    antsdr_debug_log("\n");
}

static void antsdr_dma_mm2s_status(struct antsdr_dma_dev *dma_dev)
{
    u32 status = antsdr_dma_read(dma_dev, MM2S_STATUS_REGISTER);
    
    antsdr_debug_log("MM2S status (0x%08x): ", status);
    
    if (status & STATUS_HALTED) {
        antsdr_debug_log("Halted ");
    } else {
        antsdr_debug_log("Running ");
    }
    
    if (status & STATUS_IDLE) {
        antsdr_debug_log("Idle ");
    }
    
    if (status & ERROR_FLAGS) {
        antsdr_debug_log("ERROR(0x%x) ", status & ERROR_FLAGS);
    }
    
    if (status & STATUS_IOC_IRQ) {
        antsdr_debug_log("IOC_IRQ ");
    }
    
    antsdr_debug_log("\n");
}

/* DMA reset and initialization */
static int antsdr_dma_reset(struct antsdr_dma_dev *dma_dev)
{
    antsdr_debug_log("Resetting DMA\n");
    
    /* Reset both DMA channels */
    antsdr_dma_write(dma_dev, S2MM_CONTROL_REGISTER, RESET_DMA);
    antsdr_dma_write(dma_dev, MM2S_CONTROL_REGISTER, RESET_DMA);
    
    /* Wait for reset to complete */
    udelay(20);  /* 20μs delay for FIFO flush */
    
    /* Halt DMA */
    antsdr_dma_write(dma_dev, S2MM_CONTROL_REGISTER, HALT_DMA);
    antsdr_dma_write(dma_dev, MM2S_CONTROL_REGISTER, HALT_DMA);
    
    antsdr_dma_s2mm_status(dma_dev);
    antsdr_dma_mm2s_status(dma_dev);
    
    return 0;
}

/* DMA interrupt handlers */
static irqreturn_t antsdr_s2mm_irq_handler(int irq, void *dev_id)
{
    struct antsdr_dma_dev *dma_dev = dev_id;
    u32 status;
    unsigned long flags;
    
    status = antsdr_dma_read(dma_dev, S2MM_STATUS_REGISTER);
    
    antsdr_debug_log("S2MM IRQ: status=0x%08x\n", status);
    
    if (status & STATUS_IOC_IRQ) {
        /* Clear interrupt */
        antsdr_dma_write(dma_dev, S2MM_STATUS_REGISTER, STATUS_IOC_IRQ);
        
        /* Process received data */
        spin_lock_irqsave(&dma_dev->lock, flags);
        
        if (dma_dev->streaming) {
            size_t transfer_size = (dma_dev->pulse_mode == 1) ? LONG_PULSE_TRANSFER_SIZE : SHORT_PULSE_TRANSFER_SIZE;
            void *buffer = dma_dev->dma_buffers[dma_dev->current_buffer];
            uint8_t *payload_buffer;
            size_t payload_len = 0;
            
            /* Allocate payload buffer dynamically to avoid stack overflow */
            payload_buffer = kmalloc(RING_BUFFER_SIZE, GFP_ATOMIC);
            if (!payload_buffer) {
                dev_err(dma_dev->dev, "Failed to allocate payload buffer\n");
                dma_dev->stats.failed_transfers++;
                spin_unlock_irqrestore(&dma_dev->lock, flags);
                return IRQ_HANDLED;
            }
            
            antsdr_debug_log("S2MM transfer complete: %zu bytes\n", transfer_size);
            
            /* Update statistics */
            dma_dev->stats.successful_transfers++;
            dma_dev->stats.bytes_transferred += transfer_size;
            dma_dev->stats.total_frames_processed++;
            
            /* Invalidate cache to ensure fresh data */
            dma_sync_single_for_cpu(dma_dev->dev, 
                                   dma_dev->dma_handles[dma_dev->current_buffer],
                                   transfer_size, DMA_FROM_DEVICE);
            
            /* Process frame data */
            if (antsdr_parse_fpga_frame(dma_dev, buffer, transfer_size, 
                                       payload_buffer, &payload_len) > 0) {
                dma_dev->stats.valid_frames_extracted++;
                
                /* Queue for UDP transmission */
                if (antsdr_ring_put(&dma_dev->ring, payload_buffer, payload_len) == 0) {
                    antsdr_debug_log("Queued %zu payload bytes for UDP\n", payload_len);
                    
                    /* Schedule UDP work if not already pending */
                    if (!dma_dev->udp_work_pending) {
                        dma_dev->udp_work_pending = true;
                        queue_work(dma_dev->udp_wq, &dma_dev->udp_work);
                    }
                } else {
                    dma_dev->stats.ring_buffer_overruns++;
                }
            } else {
                dma_dev->stats.invalid_frames_dropped++;
                antsdr_debug_log("Invalid FPGA frame detected, dropping %zu bytes\n", transfer_size);
            }
            
            kfree(payload_buffer);
            
            /* Move to next buffer */
            dma_dev->current_buffer = (dma_dev->current_buffer + 1) % NUM_BUFFERS;
            
            /* Submit next transfer if still streaming */
            if (dma_dev->streaming) {
                antsdr_submit_s2mm_transfer(dma_dev);
            }
        }
        
        spin_unlock_irqrestore(&dma_dev->lock, flags);
        
        return IRQ_HANDLED;
    }
    
    if (status & STATUS_ERR_IRQ) {
        antsdr_dma_write(dma_dev, S2MM_STATUS_REGISTER, STATUS_ERR_IRQ);
        dev_err(dma_dev->dev, "S2MM DMA error: status=0x%08x\n", status);
        dma_dev->stats.failed_transfers++;
        return IRQ_HANDLED;
    }
    
    return IRQ_NONE;
}

static irqreturn_t antsdr_mm2s_irq_handler(int irq, void *dev_id)
{
    struct antsdr_dma_dev *dma_dev = dev_id;
    u32 status;
    
    status = antsdr_dma_read(dma_dev, MM2S_STATUS_REGISTER);
    
    antsdr_debug_log("MM2S IRQ: status=0x%08x\n", status);
    
    if (status & STATUS_IOC_IRQ) {
        antsdr_dma_write(dma_dev, MM2S_STATUS_REGISTER, STATUS_IOC_IRQ);
        antsdr_debug_log("MM2S transfer complete\n");
        return IRQ_HANDLED;
    }
    
    if (status & STATUS_ERR_IRQ) {
        antsdr_dma_write(dma_dev, MM2S_STATUS_REGISTER, STATUS_ERR_IRQ);
        dev_err(dma_dev->dev, "MM2S DMA error: status=0x%08x\n", status);
        return IRQ_HANDLED;
    }
    
    return IRQ_NONE;
}

/* S2MM DMA transfer submission */
static int antsdr_submit_s2mm_transfer(struct antsdr_dma_dev *dma_dev)
{
    size_t transfer_size;
    dma_addr_t dma_handle;
    void *buffer;
    u32 control;
    
    if (!dma_dev->streaming) {
        return -ENODEV;
    }
    
    /* Get transfer parameters */
    transfer_size = (dma_dev->pulse_mode == 1) ? LONG_PULSE_TRANSFER_SIZE : SHORT_PULSE_TRANSFER_SIZE;
    
    /* Use current buffer size, but ensure it's at least the required transfer size */
    if (dma_dev->buffer_size < transfer_size) {
        dev_warn(dma_dev->dev, "Buffer size %zu too small for transfer %zu\n", 
                 dma_dev->buffer_size, transfer_size);
        transfer_size = dma_dev->buffer_size;
    }
    
    buffer = dma_dev->dma_buffers[dma_dev->current_buffer];
    dma_handle = dma_dev->dma_handles[dma_dev->current_buffer];
    
    antsdr_debug_log("Submitting S2MM transfer: addr=0x%08x, size=%zu\n", 
                     (u32)dma_handle, transfer_size);
    
    /* Ensure cache coherency */
    dma_sync_single_for_device(dma_dev->dev, dma_handle, transfer_size, DMA_FROM_DEVICE);
    
    /* Configure S2MM destination address */
    antsdr_dma_write(dma_dev, S2MM_DST_ADDRESS_REGISTER, (u32)dma_handle);
    
    /* Run S2MM channel with interrupts enabled */
    control = RUN_DMA | ENABLE_ALL_IRQ;
    antsdr_dma_write(dma_dev, S2MM_CONTROL_REGISTER, control);
    
    /* Set buffer length to start transfer */
    antsdr_dma_write(dma_dev, S2MM_BUFF_LENGTH_REGISTER, transfer_size);
    
    antsdr_dma_s2mm_status(dma_dev);
    
    return 0;
}

/* TODO: Implement the rest of the functions (UDP handling, frame processing, etc.) */

/* Frame processing functions */
static size_t antsdr_parse_fpga_frame(struct antsdr_dma_dev *dma_dev, const void *data, 
                                     size_t data_len, void *payload_out, size_t *payload_len)
{
    const uint32_t *frame_words = (const uint32_t *)data;
    size_t frame_word_count = data_len / sizeof(uint32_t);
    int header_offset = -1;
    
    antsdr_debug_log("Parsing frame: %zu bytes (%zu words), pulse_mode=%d\n",
                     data_len, frame_word_count, dma_dev->pulse_mode);
    
    /* Look for FPGA header marker */
    for (size_t i = 0; i < frame_word_count; i++) {
        if (frame_words[i] == FPGA_HEADER_MARKER) {
            header_offset = i;
            antsdr_debug_log("Found header at word offset %d\n", i);
            break;
        }
    }
    
    if (header_offset == -1) {
        antsdr_debug_log("No FPGA header found\n");
        return 0;
    }
    
    /* Validate frame based on pulse mode */
    if (dma_dev->pulse_mode == 0) {
        /* Short pulse: 53 words total (50 payload + header + frame_counter + footer) */
        if (header_offset + FPGA_SHORT_PULSE_WORDS <= frame_word_count) {
            if (frame_words[header_offset + FPGA_SHORT_PULSE_WORDS - 1] == FPGA_FOOTER_MARKER) {
                /* Valid short pulse frame */
                *payload_len = FPGA_SHORT_PULSE_PAYLOAD * sizeof(uint32_t);
                memcpy(payload_out, &frame_words[header_offset + 1], *payload_len);
                antsdr_debug_log("Valid short pulse frame, extracted %zu payload bytes\n", *payload_len);
                return *payload_len;
            }
        }
    } else {
        /* Long pulse: 403 words total (400 payload + header + frame_counter + footer) */
        if (header_offset + FPGA_LONG_PULSE_WORDS <= frame_word_count) {
            if (frame_words[header_offset + FPGA_LONG_PULSE_WORDS - 1] == FPGA_FOOTER_MARKER) {
                /* Valid long pulse frame */
                *payload_len = FPGA_LONG_PULSE_PAYLOAD * sizeof(uint32_t);
                memcpy(payload_out, &frame_words[header_offset + 1], *payload_len);
                antsdr_debug_log("Valid long pulse frame, extracted %zu payload bytes\n", *payload_len);
                return *payload_len;
            }
        }
    }
    
    antsdr_debug_log("Invalid frame format detected\n");
    return 0;
}

/* Ring buffer functions */
static int antsdr_ring_init(struct antsdr_ring_buffer *ring)
{
    memset(ring, 0, sizeof(*ring));
    spin_lock_init(&ring->lock);
    return 0;
}

static int antsdr_ring_put(struct antsdr_ring_buffer *ring, const void *data, size_t size)
{
    unsigned long flags;
    void *buffer;
    
    if (size > RING_BUFFER_SIZE) {
        return -E2BIG;
    }
    
    buffer = kmalloc(size, GFP_ATOMIC);
    if (!buffer) {
        return -ENOMEM;
    }
    
    memcpy(buffer, data, size);
    
    spin_lock_irqsave(&ring->lock, flags);
    
    if (ring->count >= RING_BUFFER_COUNT) {
        /* Ring buffer full, drop oldest */
        if (ring->data[ring->tail]) {
            kfree(ring->data[ring->tail]);
        }
        ring->tail = (ring->tail + 1) % RING_BUFFER_COUNT;
        ring->count--;
    }
    
    ring->data[ring->head] = buffer;
    ring->size[ring->head] = size;
    ring->head = (ring->head + 1) % RING_BUFFER_COUNT;
    ring->count++;
    
    spin_unlock_irqrestore(&ring->lock, flags);
    
    return 0;
}

static int antsdr_ring_get(struct antsdr_ring_buffer *ring, void **data, size_t *size)
{
    unsigned long flags;
    
    spin_lock_irqsave(&ring->lock, flags);
    
    if (ring->count == 0) {
        spin_unlock_irqrestore(&ring->lock, flags);
        return -ENODATA;
    }
    
    *data = ring->data[ring->tail];
    *size = ring->size[ring->tail];
    
    ring->data[ring->tail] = NULL;
    ring->size[ring->tail] = 0;
    ring->tail = (ring->tail + 1) % RING_BUFFER_COUNT;
    ring->count--;
    
    spin_unlock_irqrestore(&ring->lock, flags);
    
    return 0;
}

/* UDP work function */
static void antsdr_udp_work_func(struct work_struct *work)
{
    struct antsdr_dma_dev *dma_dev = container_of(work, struct antsdr_dma_dev, udp_work);
    void *data;
    size_t size;
    
    /* Process all queued data */
    while (antsdr_ring_get(&dma_dev->ring, &data, &size) == 0) {
        /* TODO: Send UDP packet */
        antsdr_debug_log("Processing %zu bytes for UDP transmission\n", size);
        
        /* Free the data buffer */
        kfree(data);
        
        dma_dev->stats.udp_packets_sent++;
        dma_dev->stats.udp_bytes_sent += size;
    }
    
    /* Clear the work pending flag */
    dma_dev->udp_work_pending = false;
}

/* Device file operations */
static long antsdr_dma_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
    struct antsdr_dma_dev *dma_dev = file->private_data;
    int ret = 0;
    unsigned long flags;
    
    switch (cmd) {
    case ANTSDR_IOC_START_STREAMING:
        dev_info(dma_dev->dev, "IOCTL: Starting streaming\n");
        
        spin_lock_irqsave(&dma_dev->lock, flags);
        if (!dma_dev->streaming) {
            dma_dev->streaming = true;
            ret = antsdr_submit_s2mm_transfer(dma_dev);
        }
        spin_unlock_irqrestore(&dma_dev->lock, flags);
        break;
        
    case ANTSDR_IOC_STOP_STREAMING:
        dev_info(dma_dev->dev, "IOCTL: Stopping streaming\n");
        
        spin_lock_irqsave(&dma_dev->lock, flags);
        dma_dev->streaming = false;
        spin_unlock_irqrestore(&dma_dev->lock, flags);
        
        /* Reset DMA to stop any ongoing transfers */
        antsdr_dma_reset(dma_dev);
        break;
        
    case ANTSDR_IOC_SET_PULSE_MODE:
        if (copy_from_user(&dma_dev->pulse_mode, (void __user *)arg, sizeof(dma_dev->pulse_mode))) {
            ret = -EFAULT;
        } else {
            dev_info(dma_dev->dev, "IOCTL: Set pulse mode to %u\n", dma_dev->pulse_mode);
            dma_dev->stats.current_pulse_mode = dma_dev->pulse_mode;
        }
        break;
        
    case ANTSDR_IOC_GET_PULSE_MODE:
        if (copy_to_user((void __user *)arg, &dma_dev->pulse_mode, sizeof(dma_dev->pulse_mode))) {
            ret = -EFAULT;
        }
        break;
        
    case ANTSDR_IOC_GET_STATS:
        if (copy_to_user((void __user *)arg, &dma_dev->stats, sizeof(dma_dev->stats))) {
            ret = -EFAULT;
        }
        break;
        
    default:
        ret = -ENOTTY;
        break;
    }
    
    return ret;
}

static int antsdr_dma_open(struct inode *inode, struct file *file)
{
    struct antsdr_dma_dev *dma_dev = container_of(file->private_data,
                                                  struct antsdr_dma_dev, misc_dev);
    file->private_data = dma_dev;
    return 0;
}

static int antsdr_dma_release(struct inode *inode, struct file *file)
{
    struct antsdr_dma_dev *dma_dev = file->private_data;
    unsigned long flags;
    
    /* Stop streaming if active */
    spin_lock_irqsave(&dma_dev->lock, flags);
    dma_dev->streaming = false;
    spin_unlock_irqrestore(&dma_dev->lock, flags);
    
    antsdr_dma_reset(dma_dev);
    
    return 0;
}

static const struct file_operations antsdr_dma_fops = {
    .owner = THIS_MODULE,
    .open = antsdr_dma_open,
    .release = antsdr_dma_release,
    .unlocked_ioctl = antsdr_dma_ioctl,
};

/* Platform driver probe */
static int antsdr_dma_probe(struct platform_device *pdev)
{
    struct antsdr_dma_dev *dma_dev;
    struct resource *res;
    int ret;
    int i;
    
    dma_dev = devm_kzalloc(&pdev->dev, sizeof(*dma_dev), GFP_KERNEL);
    if (!dma_dev)
        return -ENOMEM;
    
    dma_dev->pdev = pdev;
    dma_dev->dev = &pdev->dev;
    platform_set_drvdata(pdev, dma_dev);
    
    /* Get register memory resource */
    res = platform_get_resource(pdev, IORESOURCE_MEM, 0);
    if (!res) {
        dev_err(&pdev->dev, "No memory resource found\n");
        return -ENODEV;
    }
    
    dma_dev->reg_base = res->start;
    dma_dev->reg_size = resource_size(res);
    
    /* Map DMA registers */
    dma_dev->regs = devm_ioremap_resource(&pdev->dev, res);
    if (IS_ERR(dma_dev->regs)) {
        dev_err(&pdev->dev, "Failed to map DMA registers\n");
        return PTR_ERR(dma_dev->regs);
    }
    
    dev_info(&pdev->dev, "DMA registers mapped at 0x%08x (size 0x%08x)\n",
             (u32)dma_dev->reg_base, (u32)dma_dev->reg_size);
    
    /* Get IRQ resources */
    dma_dev->s2mm_irq = platform_get_irq_byname(pdev, "s2mm_introut");
    if (dma_dev->s2mm_irq < 0) {
        /* Try by index if byname fails */
        dma_dev->s2mm_irq = platform_get_irq(pdev, 1);
        if (dma_dev->s2mm_irq < 0) {
            dev_err(&pdev->dev, "No S2MM IRQ found\n");
            return dma_dev->s2mm_irq;
        }
    }
    
    dma_dev->mm2s_irq = platform_get_irq_byname(pdev, "mm2s_introut");
    if (dma_dev->mm2s_irq < 0) {
        /* Try by index if byname fails */
        dma_dev->mm2s_irq = platform_get_irq(pdev, 0);
        if (dma_dev->mm2s_irq < 0) {
            dev_err(&pdev->dev, "No MM2S IRQ found\n");
            return dma_dev->mm2s_irq;
        }
    }
    
    dev_info(&pdev->dev, "IRQs: MM2S=%d, S2MM=%d\n", dma_dev->mm2s_irq, dma_dev->s2mm_irq);
    
    /* Request IRQs */
    ret = devm_request_irq(&pdev->dev, dma_dev->s2mm_irq, antsdr_s2mm_irq_handler,
                          IRQF_SHARED, "antsdr-s2mm", dma_dev);
    if (ret) {
        dev_err(&pdev->dev, "Failed to request S2MM IRQ: %d\n", ret);
        return ret;
    }
    
    ret = devm_request_irq(&pdev->dev, dma_dev->mm2s_irq, antsdr_mm2s_irq_handler,
                          IRQF_SHARED, "antsdr-mm2s", dma_dev);
    if (ret) {
        dev_err(&pdev->dev, "Failed to request MM2S IRQ: %d\n", ret);
        return ret;
    }
    
    /* Initialize spinlock and ring buffer */
    spin_lock_init(&dma_dev->lock);
    antsdr_ring_init(&dma_dev->ring);
    
    /* Create work queue for UDP transmission */
    dma_dev->udp_wq = create_singlethread_workqueue("antsdr_udp");
    if (!dma_dev->udp_wq) {
        dev_err(&pdev->dev, "Failed to create UDP work queue\n");
        ret = -ENOMEM;
        goto err_free_buffers;
    }
    
    INIT_WORK(&dma_dev->udp_work, antsdr_udp_work_func);
    
    /* Allocate DMA buffers */
    dma_dev->buffer_size = DEFAULT_BUFFER_SIZE;
    for (i = 0; i < NUM_BUFFERS; i++) {
        dma_dev->dma_buffers[i] = dma_alloc_coherent(&pdev->dev, 
                                                    dma_dev->buffer_size,
                                                    &dma_dev->dma_handles[i], 
                                                    GFP_KERNEL);
        if (!dma_dev->dma_buffers[i]) {
            dev_err(&pdev->dev, "Failed to allocate DMA buffer %d\n", i);
            ret = -ENOMEM;
            goto err_free_buffers;
        }
        
        dev_info(&pdev->dev, "DMA buffer %d: virt=%p, phys=0x%08x\n", 
                 i, dma_dev->dma_buffers[i], (u32)dma_dev->dma_handles[i]);
    }
    
    /* Initialize configuration */
    dma_dev->pulse_mode = 1;  /* Default to long pulse */
    dma_dev->current_buffer = 0;
    dma_dev->streaming = false;
    
    /* Reset DMA to known state */
    antsdr_dma_reset(dma_dev);
    
    /* Register misc device */
    dma_dev->misc_dev.minor = MISC_DYNAMIC_MINOR;
    dma_dev->misc_dev.name = DEVICE_NAME;
    dma_dev->misc_dev.fops = &antsdr_dma_fops;
    dma_dev->misc_dev.parent = &pdev->dev;
    
    ret = misc_register(&dma_dev->misc_dev);
    if (ret) {
        dev_err(&pdev->dev, "Failed to register misc device: %d\n", ret);
        goto err_free_buffers;
    }
    
    dev_info(&pdev->dev, "ANTSDR Direct DMA driver probed successfully\n");
    
    return 0;
    
err_free_buffers:
    for (i = 0; i < NUM_BUFFERS; i++) {
        if (dma_dev->dma_buffers[i]) {
            dma_free_coherent(&pdev->dev, dma_dev->buffer_size,
                             dma_dev->dma_buffers[i], dma_dev->dma_handles[i]);
        }
    }
    
    return ret;
}

static int antsdr_dma_remove(struct platform_device *pdev)
{
    struct antsdr_dma_dev *dma_dev = platform_get_drvdata(pdev);
    int i;
    
    /* Stop any ongoing DMA operations */
    antsdr_dma_reset(dma_dev);
    
    /* Cleanup work queue */
    if (dma_dev->udp_wq) {
        flush_workqueue(dma_dev->udp_wq);
        destroy_workqueue(dma_dev->udp_wq);
    }
    
    /* Unregister misc device */
    misc_deregister(&dma_dev->misc_dev);
    
    /* Free DMA buffers */
    for (i = 0; i < NUM_BUFFERS; i++) {
        if (dma_dev->dma_buffers[i]) {
            dma_free_coherent(&pdev->dev, dma_dev->buffer_size,
                             dma_dev->dma_buffers[i], dma_dev->dma_handles[i]);
        }
    }
    
    dev_info(&pdev->dev, "ANTSDR Direct DMA driver removed\n");
    
    return 0;
}

static const struct of_device_id antsdr_dma_of_match[] = {
    { .compatible = "xlnx,axi-dma-1.00.a", },
    { /* end of table */ }
};
MODULE_DEVICE_TABLE(of, antsdr_dma_of_match);

static struct platform_driver antsdr_dma_driver = {
    .driver = {
        .name = DRIVER_NAME,
        .of_match_table = antsdr_dma_of_match,
    },
    .probe = antsdr_dma_probe,
    .remove = antsdr_dma_remove,
};

module_platform_driver(antsdr_dma_driver);

MODULE_AUTHOR("ANTSDR Team");
MODULE_DESCRIPTION("ANTSDR DMA Driver with Direct Register Access");
MODULE_LICENSE("GPL v2");
MODULE_VERSION("1.0");
