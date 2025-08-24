/**
 * @file verify_data_pattern.c
 * @brief ANTSDR DMA Data Pattern Verification Tool
 * 
 * This tool captures data from the ANTSDR DMA driver and verifies
 * that it matches the expected pattern: 32-bit words counting from 0 to 511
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
#include <stdint.h>

#define DEVICE_NAME "/dev/antsdr_dma"
#define BUFFER_SIZE 2048  /* Match driver: 512 words * 4 bytes = 2048 bytes */
#define EXPECTED_PATTERN_SIZE 512
#define WORDS_PER_BUFFER (BUFFER_SIZE / sizeof(uint32_t))

#define ANTSDR_IOC_MAGIC 'A'
#define ANTSDR_IOC_START            _IO(ANTSDR_IOC_MAGIC, 1)
#define ANTSDR_IOC_STOP             _IO(ANTSDR_IOC_MAGIC, 2)
#define ANTSDR_IOC_SET_DEST         _IOW(ANTSDR_IOC_MAGIC, 3, struct sockaddr_in)
#define ANTSDR_IOC_GET_STATS        _IOR(ANTSDR_IOC_MAGIC, 4, struct antsdr_stats)
#define ANTSDR_IOC_SET_BUFFER_SIZE  _IOW(ANTSDR_IOC_MAGIC, 5, uint32_t)
#define ANTSDR_IOC_GET_BUFFER_SIZE  _IOR(ANTSDR_IOC_MAGIC, 6, uint32_t)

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
    printf("  -n NUM_BUFFERS  Number of buffers to capture (default: 10)\n");
    printf("  -v              Verbose output (show all packet details)\n");
    printf("  -d              Dump hex data for failed buffers\n");
    printf("  -h              Show this help\n");
}

static int verify_data_pattern(const uint32_t *data, size_t num_words, 
                              int verbose, int dump_hex, 
                              uint32_t *expected_start_value)
{
    int errors = 0;
    uint32_t expected = *expected_start_value;
    
    printf("Verifying %zu words starting from expected value %u...\n", 
           num_words, expected);
    
    for (size_t i = 0; i < num_words; i++) {
        uint32_t received = data[i];
        
        if (dump_hex) {
            printf("Word %zu: 0x%08X (expected: 0x%08X)\n", i, received, expected);
        }
        
        if (received != expected) {
            errors++;
            if (verbose) {
                printf("MISMATCH at word %zu: received 0x%08X, expected 0x%08X\n", 
                       i, received, expected);
            }
        }
        
        // Increment expected value, wrapping at 512
        expected = (expected + 1) % EXPECTED_PATTERN_SIZE;
    }
    
    *expected_start_value = expected;
    return errors;
}

static void print_buffer_summary(const uint32_t *data, size_t num_words)
{
    printf("Buffer summary (%zu words):\n", num_words);
    printf("  First word:  0x%08X (%u)\n", data[0], data[0]);
    printf("  Second word: 0x%08X (%u)\n", data[1], data[1]);
    printf("  Third word:  0x%08X (%u)\n", data[2], data[2]);
    printf("  ...\n");
    printf("  Last-2 word: 0x%08X (%u)\n", data[num_words-3], data[num_words-3]);
    printf("  Last-1 word: 0x%08X (%u)\n", data[num_words-2], data[num_words-2]);
    printf("  Last word:   0x%08X (%u)\n", data[num_words-1], data[num_words-1]);
}

static int run_verification_test(int num_buffers, int verbose, int dump_hex)
{
    uint8_t buffer[BUFFER_SIZE];
    uint32_t *word_buffer = (uint32_t *)buffer;
    uint32_t expected_value = 0;
    int total_errors = 0;
    int buffers_read = 0;
    
    device_fd = open(DEVICE_NAME, O_RDONLY);
    if (device_fd < 0) {
        perror("Failed to open device");
        return 1;
    }
    
    printf("ANTSDR DMA Data Pattern Verification\n");
    printf("====================================\n\n");
    printf("Expected pattern: 32-bit words 0, 1, 2, ..., 511, 0, 1, 2, ...\n");
    printf("Buffer size: %d bytes (%d words)\n", BUFFER_SIZE, WORDS_PER_BUFFER);
    printf("Capturing %d buffers...\n\n", num_buffers);
    
    // Start DMA streaming (without UDP destination)
    printf("Starting DMA capture...\n");
    if (ioctl(device_fd, ANTSDR_IOC_START, 0) < 0) {
        perror("Failed to start DMA");
        close(device_fd);
        return 1;
    }
    
    while (keep_running && buffers_read < num_buffers) {
        ssize_t bytes_read = read(device_fd, buffer, BUFFER_SIZE);
        
        if (bytes_read < 0) {
            if (errno == EAGAIN || errno == EINTR) {
                continue;
            }
            perror("Failed to read data");
            break;
        }
        
        if (bytes_read == 0) {
            printf("No data available, retrying...\n");
            usleep(100000);  // 100ms
            continue;
        }
        
        if (bytes_read != BUFFER_SIZE) {
            printf("Warning: partial read (%zd bytes)\n", bytes_read);
            continue;
        }
        
        buffers_read++;
        size_t words_in_buffer = bytes_read / sizeof(uint32_t);
        
        printf("\n--- Buffer %d ---\n", buffers_read);
        
        if (verbose || dump_hex) {
            print_buffer_summary(word_buffer, words_in_buffer);
        }
        
        int buffer_errors = verify_data_pattern(word_buffer, words_in_buffer, 
                                               verbose, dump_hex, &expected_value);
        total_errors += buffer_errors;
        
        if (buffer_errors == 0) {
            printf("✅ Buffer %d: PASS (all %zu words correct)\n", 
                   buffers_read, words_in_buffer);
        } else {
            printf("❌ Buffer %d: FAIL (%d/%zu words incorrect)\n", 
                   buffers_read, buffer_errors, words_in_buffer);
        }
        
        printf("   Next expected value: %u\n", expected_value);
    }
    
    printf("\nStopping DMA capture...\n");
    ioctl(device_fd, ANTSDR_IOC_STOP, 0);
    
    printf("\n=== VERIFICATION RESULTS ===\n");
    printf("Buffers analyzed: %d\n", buffers_read);
    printf("Total words checked: %d\n", buffers_read * WORDS_PER_BUFFER);
    printf("Total errors: %d\n", total_errors);
    
    if (total_errors == 0) {
        printf("🎉 SUCCESS: All data matches expected pattern!\n");
    } else {
        printf("❌ FAILURE: %d words did not match expected pattern\n", total_errors);
        printf("Error rate: %.2f%%\n", 
               (double)total_errors / (buffers_read * WORDS_PER_BUFFER) * 100.0);
    }
    
    close(device_fd);
    device_fd = -1;
    
    return (total_errors == 0) ? 0 : 1;
}

int main(int argc, char *argv[])
{
    int num_buffers = 10;
    int verbose = 0;
    int dump_hex = 0;
    int opt;
    
    while ((opt = getopt(argc, argv, "n:vdh")) != -1) {
        switch (opt) {
        case 'n':
            num_buffers = atoi(optarg);
            if (num_buffers <= 0) {
                fprintf(stderr, "Invalid number of buffers: %s\n", optarg);
                return 1;
            }
            break;
        case 'v':
            verbose = 1;
            break;
        case 'd':
            dump_hex = 1;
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
    
    return run_verification_test(num_buffers, verbose, dump_hex);
}
