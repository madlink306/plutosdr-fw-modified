/**
 * @file antsdr_alignment_test.c
 * @brief Test tool for ANTSDR frame alignment detection
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <errno.h>
#include <signal.h>
#include <sys/time.h>

/* IOCTL definitions - must match driver */
#define ANTSDR_IOC_MAGIC 'A'
#define ANTSDR_IOC_START_STREAMING _IO(ANTSDR_IOC_MAGIC, 1)
#define ANTSDR_IOC_STOP_STREAMING _IO(ANTSDR_IOC_MAGIC, 2)
#define ANTSDR_IOC_SET_BUFFER_SIZE _IOW(ANTSDR_IOC_MAGIC, 3, unsigned int)
#define ANTSDR_IOC_GET_STATS _IOR(ANTSDR_IOC_MAGIC, 4, struct antsdr_dma_stats)
#define ANTSDR_IOC_SET_UDP_DEST _IOW(ANTSDR_IOC_MAGIC, 5, struct antsdr_udp_dest)
#define ANTSDR_IOC_RESET_STATS _IO(ANTSDR_IOC_MAGIC, 6)
#define ANTSDR_IOC_SET_PULSE_MODE _IOW(ANTSDR_IOC_MAGIC, 7, unsigned int)
#define ANTSDR_IOC_SET_TDD_MODE _IOW(ANTSDR_IOC_MAGIC, 8, unsigned int)
#define ANTSDR_IOC_FLUSH_FIFO _IO(ANTSDR_IOC_MAGIC, 9)
#define ANTSDR_IOC_GET_ALIGNMENT_INFO _IOR(ANTSDR_IOC_MAGIC, 10, struct antsdr_alignment_info)

/* Statistics structure */
struct antsdr_dma_stats {
    unsigned long transfers_completed;
    unsigned long bytes_transferred;
    unsigned long udp_packets_sent;
    unsigned long errors;
    unsigned long valid_frames;
    unsigned long invalid_frames;
    unsigned long extracted_frames;
};

/* UDP destination structure */
struct antsdr_udp_dest {
    unsigned int ip;
    unsigned short port;
};

/* Alignment information structure */
struct antsdr_alignment_info {
    unsigned long total_buffers_analyzed;
    unsigned long misaligned_buffers;
    unsigned long fifo_flushes;
    unsigned int last_header_position;
    unsigned int last_footer_position;
    unsigned int consecutive_misaligned;
};

static volatile int keep_running = 1;

void signal_handler(int sig) {
    keep_running = 0;
    printf("\nStopping test...\n");
}

void print_stats(struct antsdr_dma_stats *stats) {
    printf("DMA Statistics:\n");
    printf("  Transfers completed: %lu\n", stats->transfers_completed);
    printf("  Bytes transferred: %lu\n", stats->bytes_transferred);
    printf("  UDP packets sent: %lu\n", stats->udp_packets_sent);
    printf("  Errors: %lu\n", stats->errors);
    printf("  Valid frames: %lu\n", stats->valid_frames);
    printf("  Invalid frames: %lu\n", stats->invalid_frames);
    printf("  Extracted frames: %lu\n", stats->extracted_frames);
}

void print_alignment_info(struct antsdr_alignment_info *info) {
    printf("Frame Alignment Analysis:\n");
    printf("  Total buffers analyzed: %lu\n", info->total_buffers_analyzed);
    printf("  Misaligned buffers: %lu\n", info->misaligned_buffers);
    printf("  FIFO flushes: %lu\n", info->fifo_flushes);
    printf("  Last header position: %u words\n", info->last_header_position);
    printf("  Last footer position: %u words\n", info->last_footer_position);
    printf("  Consecutive misaligned: %u\n", info->consecutive_misaligned);
    
    if (info->total_buffers_analyzed > 0) {
        double misalignment_rate = (double)info->misaligned_buffers / info->total_buffers_analyzed * 100.0;
        printf("  Misalignment rate: %.2f%%\n", misalignment_rate);
    }
}

int main(int argc, char *argv[]) {
    int fd;
    int ret;
    struct antsdr_dma_stats stats;
    struct antsdr_alignment_info alignment_info;
    struct antsdr_udp_dest udp_dest;
    unsigned int buffer_size = 2048;
    int test_duration = 30; /* seconds */
    
    if (argc > 1) {
        test_duration = atoi(argv[1]);
    }
    
    printf("ANTSDR Frame Alignment Test\n");
    printf("===========================\n");
    printf("Test duration: %d seconds\n\n", test_duration);
    
    /* Set up signal handler */
    signal(SIGINT, signal_handler);
    signal(SIGTERM, signal_handler);
    
    /* Open device */
    fd = open("/dev/antsdr_dma", O_RDWR);
    if (fd < 0) {
        perror("Failed to open device");
        return 1;
    }
    
    /* Reset statistics */
    ret = ioctl(fd, ANTSDR_IOC_RESET_STATS);
    if (ret < 0) {
        perror("Failed to reset stats");
        close(fd);
        return 1;
    }
    
    /* Set buffer size */
    ret = ioctl(fd, ANTSDR_IOC_SET_BUFFER_SIZE, &buffer_size);
    if (ret < 0) {
        perror("Failed to set buffer size");
        close(fd);
        return 1;
    }
    
    /* Set UDP destination (for streaming test) */
    udp_dest.ip = 0xC0A8010A; /* 192.168.1.10 */
    udp_dest.port = 12345;
    ret = ioctl(fd, ANTSDR_IOC_SET_UDP_DEST, &udp_dest);
    if (ret < 0) {
        perror("Failed to set UDP destination");
        close(fd);
        return 1;
    }
    
    printf("Starting streaming with frame alignment analysis...\n");
    
    /* Start streaming */
    ret = ioctl(fd, ANTSDR_IOC_START_STREAMING);
    if (ret < 0) {
        perror("Failed to start streaming");
        close(fd);
        return 1;
    }
    
    /* Monitor for specified duration */
    int elapsed = 0;
    while (keep_running && elapsed < test_duration) {
        sleep(5);
        elapsed += 5;
        
        /* Get statistics */
        ret = ioctl(fd, ANTSDR_IOC_GET_STATS, &stats);
        if (ret < 0) {
            perror("Failed to get stats");
            break;
        }
        
        /* Get alignment information */
        ret = ioctl(fd, ANTSDR_IOC_GET_ALIGNMENT_INFO, &alignment_info);
        if (ret < 0) {
            perror("Failed to get alignment info");
            break;
        }
        
        printf("\n--- Status at %d seconds ---\n", elapsed);
        print_stats(&stats);
        printf("\n");
        print_alignment_info(&alignment_info);
        
        /* Check if we need to manually flush FIFO */
        if (alignment_info.consecutive_misaligned >= 3) {
            printf("\nWARNING: High consecutive misalignment detected!\n");
            printf("Consider manual FIFO flush if pattern continues.\n");
        }
    }
    
    /* Stop streaming */
    printf("\nStopping streaming...\n");
    ret = ioctl(fd, ANTSDR_IOC_STOP_STREAMING);
    if (ret < 0) {
        perror("Failed to stop streaming");
    }
    
    /* Final statistics */
    printf("\n=== Final Results ===\n");
    ret = ioctl(fd, ANTSDR_IOC_GET_STATS, &stats);
    if (ret == 0) {
        print_stats(&stats);
    }
    
    ret = ioctl(fd, ANTSDR_IOC_GET_ALIGNMENT_INFO, &alignment_info);
    if (ret == 0) {
        printf("\n");
        print_alignment_info(&alignment_info);
        
        /* Analysis and recommendations */
        printf("\n=== Analysis ===\n");
        if (alignment_info.total_buffers_analyzed == 0) {
            printf("No buffers analyzed - check if data is being generated.\n");
        } else if (alignment_info.misaligned_buffers == 0) {
            printf("Perfect alignment! All frames properly positioned.\n");
        } else {
            double misalignment_rate = (double)alignment_info.misaligned_buffers / alignment_info.total_buffers_analyzed * 100.0;
            if (misalignment_rate > 50.0) {
                printf("HIGH misalignment rate (%.2f%%) - FIFO needs attention!\n", misalignment_rate);
                printf("Recommendation: Check FPGA data generation and consider FIFO reset.\n");
            } else if (misalignment_rate > 10.0) {
                printf("Moderate misalignment rate (%.2f%%) - some data loss expected.\n", misalignment_rate);
                printf("Recommendation: Monitor and consider periodic FIFO flush.\n");
            } else {
                printf("Low misalignment rate (%.2f%%) - acceptable performance.\n", misalignment_rate);
            }
        }
        
        if (alignment_info.fifo_flushes > 0) {
            printf("FIFO was automatically flushed %lu times during test.\n", alignment_info.fifo_flushes);
        }
    }
    
    close(fd);
    printf("\nTest completed.\n");
    return 0;
}
