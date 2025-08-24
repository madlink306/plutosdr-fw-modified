/**
 * @file antsdr_dma_test_enhanced.c
 * @brief Enhanced ANTSDR DMA test application with dynamic buffer size and remote control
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
#include <sys/socket.h>
#include <netinet/in.h>
#include <time.h>
#include <pthread.h>

#define DEVICE_NAME "/dev/antsdr_dma"

#define ANTSDR_IOC_MAGIC 'A'
#define ANTSDR_IOC_START            _IO(ANTSDR_IOC_MAGIC, 1)
#define ANTSDR_IOC_STOP             _IO(ANTSDR_IOC_MAGIC, 2)
#define ANTSDR_IOC_SET_DEST         _IOW(ANTSDR_IOC_MAGIC, 3, struct sockaddr_in)
#define ANTSDR_IOC_GET_STATS        _IOR(ANTSDR_IOC_MAGIC, 4, struct antsdr_stats)
#define ANTSDR_IOC_SET_BUFFER_SIZE  _IOW(ANTSDR_IOC_MAGIC, 5, uint32_t)
#define ANTSDR_IOC_GET_BUFFER_SIZE  _IOR(ANTSDR_IOC_MAGIC, 6, uint32_t)
#define ANTSDR_IOC_SET_MODE         _IOW(ANTSDR_IOC_MAGIC, 7, uint32_t)
#define ANTSDR_IOC_GET_MODE         _IOR(ANTSDR_IOC_MAGIC, 8, uint32_t)
#define ANTSDR_IOC_SET_DAC_BYPASS   _IOW(ANTSDR_IOC_MAGIC, 9, uint32_t)
#define ANTSDR_IOC_GET_DAC_BYPASS   _IOR(ANTSDR_IOC_MAGIC, 10, uint32_t)

#define DEFAULT_CONTROL_PORT 12346
#define MAX_COMMAND_LEN 256

struct antsdr_stats {
    uint32_t transfers_completed;
    uint32_t bytes_transferred;
    uint32_t udp_packets_sent;
    uint32_t errors;
};

struct control_command {
    char action[32];  // "start", "stop", "set_buffer", "get_stats", "set_dest", "set_mode", "get_mode", "set_dac_bypass", "get_dac_bypass"
    uint32_t buffer_size;
    uint32_t mode;
    uint32_t dac_bypass;
    char dest_ip[16];
    uint16_t dest_port;
};

static int device_fd = -1;
static volatile int keep_running = 1;
static volatile int streaming_active = 0;
static int control_sock = -1;
static pthread_t control_thread;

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
    printf("  -b BUFFER_SIZE  Set buffer size in bytes (default: 2048)\n");
    printf("  -m MODE         Set operation mode (0 or 1, default: 0)\n");
    printf("  -c CONTROL_PORT Set control port for remote commands (default: 12346)\n");
    printf("  -r              Enable remote control mode\n");
    printf("  -D              Run as daemon (remote control only, no local test)\n");
    printf("  -s              Show statistics only\n");
    printf("  -h              Show this help\n");
    printf("\nRemote control commands (send as UDP packets to control port):\n");
    printf("  start                    - Start DMA streaming\n");
    printf("  stop                     - Stop DMA streaming\n");
    printf("  set_buffer <size>        - Set buffer size (512-65536 bytes)\n");
    printf("  set_mode <mode>          - Set operation mode (0 or 1)\n");
    printf("  get_mode                 - Get current operation mode\n");
    printf("  set_dac_bypass <0|1>     - Enable/disable PL DAC bypass (0=off, 1=on)\n");
    printf("  get_dac_bypass           - Get current DAC bypass status\n");
    printf("  get_stats                - Get current statistics\n");
    printf("  get_status               - Get streaming status\n");
    printf("  set_dest <ip> <port>     - Set destination IP and port\n");
    printf("  reset                    - Reset statistics and stop streaming\n");
    printf("  info                     - Get device information\n");
    printf("\nResponse format: All commands return status and data in JSON-like format\n");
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

static int set_buffer_size(uint32_t buffer_size)
{
    int ret = ioctl(device_fd, ANTSDR_IOC_SET_BUFFER_SIZE, &buffer_size);
    if (ret < 0) {
        perror("Failed to set buffer size");
        return ret;
    }
    printf("Buffer size set to %u bytes\n", buffer_size);
    return 0;
}

static int get_buffer_size(uint32_t *buffer_size)
{
    int ret = ioctl(device_fd, ANTSDR_IOC_GET_BUFFER_SIZE, buffer_size);
    if (ret < 0) {
        perror("Failed to get buffer size");
        return ret;
    }
    return 0;
}

static int set_mode(uint32_t mode)
{
    int ret = ioctl(device_fd, ANTSDR_IOC_SET_MODE, &mode);
    if (ret < 0) {
        perror("Failed to set operation mode");
        return ret;
    }
    printf("Operation mode set to %u\n", mode);
    return 0;
}

static int get_mode(uint32_t *mode)
{
    int ret = ioctl(device_fd, ANTSDR_IOC_GET_MODE, mode);
    if (ret < 0) {
        perror("Failed to get operation mode");
        return ret;
    }
    return 0;
}

static int show_statistics(void)
{
    int fd;
    struct antsdr_stats stats;
    uint32_t buffer_size;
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
    
    ret = ioctl(fd, ANTSDR_IOC_GET_BUFFER_SIZE, &buffer_size);
    if (ret == 0) {
        printf("Current buffer size: %u bytes\n", buffer_size);
    }
    
    print_stats(&stats);
    close(fd);
    return 0;
}

static int start_streaming(void)
{
    if (streaming_active) {
        printf("Streaming already active\n");
        return 0;
    }
    
    int ret = ioctl(device_fd, ANTSDR_IOC_START, 0);
    if (ret < 0) {
        perror("Failed to start streaming");
        return ret;
    }
    
    streaming_active = 1;
    printf("DMA streaming started\n");
    return 0;
}

static int stop_streaming(void)
{
    if (!streaming_active) {
        printf("Streaming not active\n");
        return 0;
    }
    
    int ret = ioctl(device_fd, ANTSDR_IOC_STOP, 0);
    if (ret < 0) {
        perror("Failed to stop streaming");
        return ret;
    }
    
    streaming_active = 0;
    printf("DMA streaming stopped\n");
    return 0;
}

static int set_destination(const char *dest_ip, int dest_port)
{
    struct sockaddr_in dest_addr;
    
    memset(&dest_addr, 0, sizeof(dest_addr));
    dest_addr.sin_family = AF_INET;
    dest_addr.sin_port = htons(dest_port);
    if (inet_pton(AF_INET, dest_ip, &dest_addr.sin_addr) != 1) {
        fprintf(stderr, "Invalid IP address: %s\n", dest_ip);
        return -1;
    }
    
    int ret = ioctl(device_fd, ANTSDR_IOC_SET_DEST, &dest_addr);
    if (ret < 0) {
        perror("Failed to set destination");
        return ret;
    }
    
    printf("Destination set to %s:%d\n", dest_ip, dest_port);
    return 0;
}

static void process_control_command(const char *command, struct sockaddr_in *client_addr)
{
    char response[256];
    char action[32];
    uint32_t buffer_size, mode;
    char dest_ip[16];
    uint16_t dest_port;
    struct antsdr_stats stats;
    int ret;
    
    // Parse command
    if (sscanf(command, "%31s", action) != 1) {
        snprintf(response, sizeof(response), "ERROR: Invalid command format\n");
        goto send_response;
    }
    
    if (strcmp(action, "start") == 0) {
        ret = start_streaming();
        snprintf(response, sizeof(response), "%s: %s\n", 
                 action, ret == 0 ? "OK" : "FAILED");
                 
    } else if (strcmp(action, "stop") == 0) {
        ret = stop_streaming();
        snprintf(response, sizeof(response), "%s: %s\n", 
                 action, ret == 0 ? "OK" : "FAILED");
                 
    } else if (strcmp(action, "set_buffer") == 0) {
        if (sscanf(command, "%31s %u", action, &buffer_size) == 2) {
            ret = set_buffer_size(buffer_size);
            snprintf(response, sizeof(response), "%s: %s (size=%u)\n", 
                     action, ret == 0 ? "OK" : "FAILED", buffer_size);
        } else {
            snprintf(response, sizeof(response), "ERROR: set_buffer requires size parameter\n");
        }
        
    } else if (strcmp(action, "set_mode") == 0) {
        if (sscanf(command, "%31s %u", action, &mode) == 2) {
            ret = set_mode(mode);
            snprintf(response, sizeof(response), "%s: %s (mode=%u)\n", 
                     action, ret == 0 ? "OK" : "FAILED", mode);
        } else {
            snprintf(response, sizeof(response), "ERROR: set_mode requires mode parameter (0 or 1)\n");
        }
        
    } else if (strcmp(action, "get_mode") == 0) {
        ret = get_mode(&mode);
        if (ret == 0) {
            snprintf(response, sizeof(response), "MODE: %u\n", mode);
        } else {
            snprintf(response, sizeof(response), "ERROR: Failed to get operation mode\n");
        }
        
    } else if (strcmp(action, "get_status") == 0) {
        uint32_t current_buffer_size;
        ret = get_buffer_size(&current_buffer_size);
        if (ret == 0) {
            ret = get_mode(&mode);
            if (ret == 0) {
                snprintf(response, sizeof(response), 
                         "STATUS: streaming=%s mode=%u buffer_size=%u\n",
                         streaming_active ? "active" : "stopped", mode, current_buffer_size);
            } else {
                snprintf(response, sizeof(response), 
                         "STATUS: streaming=%s buffer_size=%u mode=unknown\n",
                         streaming_active ? "active" : "stopped", current_buffer_size);
            }
        } else {
            snprintf(response, sizeof(response), "ERROR: Failed to get device status\n");
        }
        
    } else if (strcmp(action, "reset") == 0) {
        // Stop streaming first
        stop_streaming();
        snprintf(response, sizeof(response), "RESET: OK (streaming stopped, statistics reset on next start)\n");
        
    } else if (strcmp(action, "info") == 0) {
        uint32_t current_buffer_size;
        ret = get_buffer_size(&current_buffer_size);
        if (ret == 0) {
            ret = get_mode(&mode);
            snprintf(response, sizeof(response), 
                     "INFO: device=/dev/antsdr_dma mode=%u buffer_size=%u max_buffer=65536\n",
                     (ret == 0) ? mode : 0, current_buffer_size);
        } else {
            snprintf(response, sizeof(response), "ERROR: Failed to get device information\n");
        }
        
    } else if (strcmp(action, "get_stats") == 0) {
        ret = ioctl(device_fd, ANTSDR_IOC_GET_STATS, &stats);
        if (ret == 0) {
            snprintf(response, sizeof(response), 
                     "STATS: bytes=%u packets=%u completions=%u errors=%u\n",
                     stats.bytes_transferred, stats.udp_packets_sent,
                     stats.transfers_completed, stats.errors);
        } else {
            snprintf(response, sizeof(response), "ERROR: Failed to get statistics\n");
        }
        
    } else if (strcmp(action, "set_dest") == 0) {
        if (sscanf(command, "%31s %15s %hu", action, dest_ip, &dest_port) == 3) {
            ret = set_destination(dest_ip, dest_port);
            snprintf(response, sizeof(response), "%s: %s (%s:%u)\n", 
                     action, ret == 0 ? "OK" : "FAILED", dest_ip, dest_port);
        } else {
            snprintf(response, sizeof(response), "ERROR: set_dest requires ip and port parameters\n");
        }
        
    } else if (strcmp(action, "set_dac_bypass") == 0) {
        uint32_t bypass_enable;
        if (sscanf(command, "%31s %u", action, &bypass_enable) == 2) {
            ret = ioctl(device_fd, ANTSDR_IOC_SET_DAC_BYPASS, &bypass_enable);
            snprintf(response, sizeof(response), "%s: %s (bypass=%s)\n", 
                     action, ret == 0 ? "OK" : "FAILED", bypass_enable ? "enabled" : "disabled");
        } else {
            snprintf(response, sizeof(response), "ERROR: set_dac_bypass requires bypass parameter (0 or 1)\n");
        }
        
    } else if (strcmp(action, "get_dac_bypass") == 0) {
        uint32_t bypass_status;
        ret = ioctl(device_fd, ANTSDR_IOC_GET_DAC_BYPASS, &bypass_status);
        if (ret == 0) {
            snprintf(response, sizeof(response), "DAC_BYPASS: %s\n", bypass_status ? "enabled" : "disabled");
        } else {
            snprintf(response, sizeof(response), "ERROR: Failed to get DAC bypass status\n");
        }
        
    } else {
        snprintf(response, sizeof(response), "ERROR: Unknown command '%s'\n", action);
    }

send_response:
    printf("Command: %s -> Response: %s", command, response);
    
    // Send response back to client
    if (control_sock >= 0) {
        sendto(control_sock, response, strlen(response), 0,
               (struct sockaddr *)client_addr, sizeof(*client_addr));
    }
}

static void *control_thread_func(void *arg)
{
    int control_port = *(int *)arg;
    struct sockaddr_in server_addr, client_addr;
    socklen_t client_len = sizeof(client_addr);
    char buffer[MAX_COMMAND_LEN];
    int ret;
    
    control_sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (control_sock < 0) {
        perror("Failed to create control socket");
        return NULL;
    }
    
    memset(&server_addr, 0, sizeof(server_addr));
    server_addr.sin_family = AF_INET;
    server_addr.sin_addr.s_addr = INADDR_ANY;
    server_addr.sin_port = htons(control_port);
    
    if (bind(control_sock, (struct sockaddr *)&server_addr, sizeof(server_addr)) < 0) {
        perror("Failed to bind control socket");
        close(control_sock);
        control_sock = -1;
        return NULL;
    }
    
    printf("Control server listening on port %d\n", control_port);
    
    while (keep_running) {
        fd_set readfds;
        struct timeval timeout;
        
        FD_ZERO(&readfds);
        FD_SET(control_sock, &readfds);
        
        timeout.tv_sec = 1;
        timeout.tv_usec = 0;
        
        ret = select(control_sock + 1, &readfds, NULL, NULL, &timeout);
        if (ret < 0) {
            if (errno != EINTR) {
                perror("Control socket select error");
                break;
            }
            continue;
        }
        
        if (ret > 0 && FD_ISSET(control_sock, &readfds)) {
            ssize_t received = recvfrom(control_sock, buffer, sizeof(buffer) - 1, 0,
                                      (struct sockaddr *)&client_addr, &client_len);
            if (received > 0) {
                buffer[received] = '\0';
                // Remove trailing newline if present
                if (buffer[received - 1] == '\n') {
                    buffer[received - 1] = '\0';
                }
                process_control_command(buffer, &client_addr);
            }
        }
    }
    
    close(control_sock);
    control_sock = -1;
    return NULL;
}

static int run_streaming_test(const char *dest_ip, int dest_port, int duration, uint32_t buffer_size)
{
    struct antsdr_stats start_stats, end_stats;
    int ret;
    time_t start_time, end_time;
    
    // Set buffer size
    ret = set_buffer_size(buffer_size);
    if (ret < 0) {
        return 1;
    }
    
    // Set destination
    ret = set_destination(dest_ip, dest_port);
    if (ret < 0) {
        return 1;
    }
    
    ret = ioctl(device_fd, ANTSDR_IOC_GET_STATS, &start_stats);
    if (ret < 0) {
        perror("Failed to get initial statistics");
        return 1;
    }
    
    printf("Starting DMA streaming for %d seconds...\n", duration);
    ret = start_streaming();
    if (ret < 0) {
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
    ret = stop_streaming();
    if (ret < 0) {
        return 1;
    }
    
    ret = ioctl(device_fd, ANTSDR_IOC_GET_STATS, &end_stats);
    if (ret == 0) {
        uint64_t bytes_sent = end_stats.bytes_transferred - start_stats.bytes_transferred;
        uint64_t packets_sent = end_stats.udp_packets_sent - start_stats.udp_packets_sent;
        double actual_duration = difftime(end_time, start_time);
        
        printf("\nTest Results:\n");
        printf("  Duration:          %.1f seconds\n", actual_duration);
        printf("  Buffer size:       %u bytes\n", buffer_size);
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
    
    printf("\nTest completed\n");
    return 0;
}

static int run_remote_control_mode(int control_port)
{
    int ret;
    
    printf("Starting remote control mode on port %d\n", control_port);
    printf("Send UDP commands to control the ANTSDR device:\n");
    printf("  start\n");
    printf("  stop\n");
    printf("  set_buffer <size>\n");
    printf("  get_stats\n");
    printf("  set_dest <ip> <port>\n");
    printf("Press Ctrl+C to exit\n\n");
    
    ret = pthread_create(&control_thread, NULL, control_thread_func, &control_port);
    if (ret != 0) {
        fprintf(stderr, "Failed to create control thread: %s\n", strerror(ret));
        return 1;
    }
    
    // Main loop - just wait for signal
    while (keep_running) {
        sleep(1);
    }
    
    printf("\nShutting down remote control mode...\n");
    pthread_join(control_thread, NULL);
    
    return 0;
}

int main(int argc, char *argv[])
{
    char *dest_ip = "192.168.1.100";
    int dest_port = 12345;
    int duration = 10;
    uint32_t buffer_size = 2048;
    uint32_t mode = 0;
    int control_port = DEFAULT_CONTROL_PORT;
    int show_stats_only = 0;
    int remote_control_mode = 0;
    int daemon_mode = 0;
    int opt;
    
    while ((opt = getopt(argc, argv, "i:p:d:b:m:c:rDsh")) != -1) {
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
        case 'b':
            buffer_size = atoi(optarg);
            if (buffer_size < 512 || buffer_size > 65536 || (buffer_size % 4) != 0) {
                fprintf(stderr, "Invalid buffer size: %s (must be 512-65536 bytes, 4-byte aligned)\n", optarg);
                return 1;
            }
            break;
        case 'm':
            mode = atoi(optarg);
            if (mode > 1) {
                fprintf(stderr, "Invalid mode: %s (must be 0 or 1)\n", optarg);
                return 1;
            }
            break;
        case 'c':
            control_port = atoi(optarg);
            if (control_port <= 0 || control_port > 65535) {
                fprintf(stderr, "Invalid control port: %s\n", optarg);
                return 1;
            }
            break;
        case 'r':
            remote_control_mode = 1;
            break;
        case 'D':
            daemon_mode = 1;
            remote_control_mode = 1;  // Daemon mode implies remote control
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
    
    printf("Enhanced ANTSDR DMA Test Application\n");
    printf("====================================\n");
    if (daemon_mode) {
        printf("Running in DAEMON mode - PC control via UDP port %d\n", control_port);
    }
    printf("\n");
    
    if (show_stats_only) {
        return show_statistics();
    }
    
    device_fd = open(DEVICE_NAME, O_RDWR);
    if (device_fd < 0) {
        perror("Failed to open device");
        return 1;
    }
    
    /* Set the initial operation mode only if not in daemon mode */
    if (!daemon_mode) {
        if (set_mode(mode) < 0) {
            fprintf(stderr, "Failed to set operation mode\n");
            close(device_fd);
            return 1;
        }
    } else {
        printf("Device opened - ready for PC commands on port %d\n", control_port);
        printf("Send UDP commands to control mode and transfers\n\n");
    }
    
    if (remote_control_mode) {
        int result = run_remote_control_mode(control_port);
        close(device_fd);
        return result;
    } else {
        int result = run_streaming_test(dest_ip, dest_port, duration, buffer_size);
        close(device_fd);
        return result;
    }
}
