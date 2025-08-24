/**
 * @file antsdr_dma_test.c
 * @brief ANTSDR DMA to UDP streaming test application
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <sys/ioctl.h>
#include <arpa/inet.h>
#include <time.h>

#define DEVICE_NAME "/dev/antsdr_dma"

#define ANTSDR_IOC_MAGIC 'A'
#define ANTSDR_IOC_START        _IO(ANTSDR_IOC_MAGIC, 1)
#define ANTSDR_IOC_STOP         _IO(ANTSDR_IOC_MAGIC, 2)
#define ANTSDR_IOC_SET_DEST     _IOW(ANTSDR_IOC_MAGIC, 3, struct sockaddr_in)
#define ANTSDR_IOC_GET_STATS    _IOR(ANTSDR_IOC_MAGIC, 4, struct antsdr_stats)

struct antsdr_stats {
    uint32_t transfers_completed;
    uint32_t bytes_transferred;
    uint32_t udp_packets_sent;
    uint32_t errors;
};

static int device_fd = -1;
static volatile int keep_running = 1;

static void signal_handler(int signo)
{
    printf("\nReceived signal %d, stopping...\n", signo);
    keep_running = 0;
    
    if (device_fd >= 0) {
        ioctl(device_fd, ANTSDR_IOC_STOP, 0);
    }
}

static void print_usage(const char *progname)
{
    printf("Usage: %s [options]\n", progname);
    printf("Options:\n");
    printf("  -i IP_ADDR      Set destination IP address (default: 192.168.1.100)\n");
    printf("  -p PORT         Set destination port (default: 12345)\n");
    printf("  -d DURATION     Set test duration in seconds (default: 10)\n");
    printf("  -s              Show statistics only\n");
    printf("  -h              Show this help\n");
}

static void print_stats(const struct antsdr_stats *stats)
{
    printf("Statistics:\n");
    printf("  Bytes transferred: %llu\n", (unsigned long long)stats->bytes_transferred);
    printf("  Packets sent:      %llu\n", (unsigned long long)stats->udp_packets_sent);
    printf("  DMA completions:   %llu\n", (unsigned long long)stats->transfers_completed);
    printf("  Errors:            %llu\n", (unsigned long long)stats->errors);
    
    if (stats->udp_packets_sent > 0) {
        double avg_packet_size = (double)stats->bytes_transferred / stats->udp_packets_sent;
        printf("  Avg packet size:   %.2f bytes\n", avg_packet_size);
    }
}

static int show_statistics(void)
{
    int fd;
    struct antsdr_stats stats;
    int ret;
    
    fd = open(DEVICE_NAME, O_RDWR);
    if (fd < 0) {
        perror("Failed to open device");
        return 1;
    }
    
    ret = ioctl(fd, ANTSDR_IOC_GET_STATS, &stats);
    if (ret < 0) {
        perror("Failed to get statistics");
        close(fd);
        return 1;
    }
    
    print_stats(&stats);
    close(fd);
    return 0;
}

static int run_streaming_test(const char *dest_ip, int dest_port, int duration)
{
    struct sockaddr_in dest_addr;
    struct antsdr_stats start_stats, end_stats;
    int ret;
    time_t start_time, end_time;
    
    memset(&dest_addr, 0, sizeof(dest_addr));
    dest_addr.sin_family = AF_INET;
    dest_addr.sin_port = htons(dest_port);
    if (inet_pton(AF_INET, dest_ip, &dest_addr.sin_addr) != 1) {
        fprintf(stderr, "Invalid IP address: %s\n", dest_ip);
        return 1;
    }
    
    device_fd = open(DEVICE_NAME, O_RDWR);
    if (device_fd < 0) {
        perror("Failed to open device");
        return 1;
    }
    
    printf("Setting destination to %s:%d\n", dest_ip, dest_port);
    ret = ioctl(device_fd, ANTSDR_IOC_SET_DEST, &dest_addr);
    if (ret < 0) {
        perror("Failed to set destination");
        close(device_fd);
        return 1;
    }
    
    ret = ioctl(device_fd, ANTSDR_IOC_GET_STATS, &start_stats);
    if (ret < 0) {
        perror("Failed to get initial statistics");
        close(device_fd);
        return 1;
    }
    
    printf("Starting DMA streaming for %d seconds...\n", duration);
    ret = ioctl(device_fd, ANTSDR_IOC_START, 0);
    if (ret < 0) {
        perror("Failed to start streaming");
        close(device_fd);
        return 1;
    }
    
    start_time = time(NULL);
    
    int elapsed = 0;
    while (keep_running && elapsed < duration) {
        sleep(1);
        elapsed++;
        
        if (elapsed % 5 == 0) {
            struct antsdr_stats current_stats;
            ret = ioctl(device_fd, ANTSDR_IOC_GET_STATS, &current_stats);
            if (ret == 0) {
                uint64_t bytes = current_stats.bytes_transferred - start_stats.bytes_transferred;
                uint64_t packets = current_stats.udp_packets_sent - start_stats.udp_packets_sent;
                printf("  %d seconds: %llu bytes, %llu packets sent\n", 
                       elapsed, (unsigned long long)bytes, (unsigned long long)packets);
            }
        }
    }
    
    end_time = time(NULL);
    
    printf("\nStopping DMA streaming...\n");
    ret = ioctl(device_fd, ANTSDR_IOC_STOP, 0);
    if (ret < 0) {
        perror("Failed to stop streaming");
    }
    
    ret = ioctl(device_fd, ANTSDR_IOC_GET_STATS, &end_stats);
    if (ret == 0) {
        uint64_t bytes_sent = end_stats.bytes_transferred - start_stats.bytes_transferred;
        uint64_t packets_sent = end_stats.udp_packets_sent - start_stats.udp_packets_sent;
        double actual_duration = difftime(end_time, start_time);
        
        printf("\nTest Results:\n");
        printf("  Duration:          %.1f seconds\n", actual_duration);
        printf("  Bytes transferred: %llu\n", (unsigned long long)bytes_sent);
        printf("  Packets sent:      %llu\n", (unsigned long long)packets_sent);
        printf("  Errors:            %llu\n", 
               (unsigned long long)(end_stats.errors - start_stats.errors));
        
        if (actual_duration > 0) {
            double throughput = bytes_sent / (1024.0 * 1024.0) / actual_duration;
            double packet_rate = packets_sent / actual_duration;
            printf("  Average throughput: %.2f MB/s\n", throughput);
            printf("  Average packet rate: %.1f packets/s\n", packet_rate);
        }
    }
    
    close(device_fd);
    device_fd = -1;
    printf("\nTest completed\n");
    return 0;
}

int main(int argc, char *argv[])
{
    char *dest_ip = "192.168.1.100";
    int dest_port = 12345;
    int duration = 10;
    int show_stats_only = 0;
    int opt;
    
    while ((opt = getopt(argc, argv, "i:p:d:sh")) != -1) {
        switch (opt) {
        case 'i':
            dest_ip = optarg;
            break;
        case 'p':
            dest_port = atoi(optarg);
            if (dest_port <= 0 || dest_port > 65535) {
                fprintf(stderr, "Invalid port number: %s\n", optarg);
                return 1;
            }
            break;
        case 'd':
            duration = atoi(optarg);
            if (duration <= 0) {
                fprintf(stderr, "Invalid duration: %s\n", optarg);
                return 1;
            }
            break;
        case 's':
            show_stats_only = 1;
            break;
        case 'h':
            print_usage(argv[0]);
            return 0;
        default:
            print_usage(argv[0]);
            return 1;
        }
    }
    
    signal(SIGINT, signal_handler);
    signal(SIGTERM, signal_handler);
    
    printf("ANTSDR DMA Test Application\n");
    printf("============================\n\n");
    
    if (show_stats_only) {
        return show_statistics();
    } else {
        return run_streaming_test(dest_ip, dest_port, duration);
    }
}
