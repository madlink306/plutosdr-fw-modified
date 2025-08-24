/**
 * @file dac_bypass_control.c
 * @brief Standalone utility for controlling AD9361 DAC bypass functionality
 * 
 * This utility provides command-line control of the PL DAC bypass feature,
 * allowing users to enable/disable bypass mode and check current status.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <stdint.h>
#include <sys/ioctl.h>

#define DEVICE_NAME "/dev/antsdr_dma"

#define ANTSDR_IOC_MAGIC 'A'
#define ANTSDR_IOC_SET_DAC_BYPASS   _IOW(ANTSDR_IOC_MAGIC, 9, uint32_t)
#define ANTSDR_IOC_GET_DAC_BYPASS   _IOR(ANTSDR_IOC_MAGIC, 10, uint32_t)

static void print_usage(const char *progname)
{
    printf("AD9361 DAC Bypass Control Utility\n");
    printf("Usage: %s [command]\n\n", progname);
    printf("Commands:\n");
    printf("  enable    - Enable PL DAC bypass mode\n");
    printf("  disable   - Disable PL DAC bypass mode (return to normal TX)\n");
    printf("  status    - Show current DAC bypass status\n");
    printf("  help      - Show this help message\n");
    printf("\nDescription:\n");
    printf("  DAC bypass mode allows PL-generated I/Q signals to be fed directly\n");
    printf("  to the AD9361 DAC, bypassing the normal transmit path. This is useful\n");
    printf("  for applications that need to generate custom waveforms in the FPGA.\n");
    printf("\nExamples:\n");
    printf("  %s enable     # Enable PL DAC bypass\n", progname);
    printf("  %s disable    # Return to normal TX mode\n", progname);
    printf("  %s status     # Check current status\n", progname);
}

static int set_dac_bypass(int enable)
{
    int fd, ret;
    uint32_t bypass_value = enable ? 1 : 0;
    
    fd = open(DEVICE_NAME, O_RDWR);
    if (fd < 0) {
        perror("Failed to open device");
        printf("Make sure the ANTSDR DMA driver is loaded and the device exists.\n");
        return -1;
    }
    
    ret = ioctl(fd, ANTSDR_IOC_SET_DAC_BYPASS, &bypass_value);
    if (ret < 0) {
        perror("Failed to set DAC bypass mode");
        printf("This may indicate:\n");
        printf("  - Driver doesn't support DAC bypass functionality\n");
        printf("  - GPIO controllers are not properly configured\n");
        printf("  - AD9361 device is not available\n");
        close(fd);
        return -1;
    }
    
    printf("DAC bypass %s successfully\n", enable ? "enabled" : "disabled");
    
    close(fd);
    return 0;
}

static int get_dac_bypass_status(void)
{
    int fd, ret;
    uint32_t bypass_status;
    
    fd = open(DEVICE_NAME, O_RDWR);
    if (fd < 0) {
        perror("Failed to open device");
        printf("Make sure the ANTSDR DMA driver is loaded and the device exists.\n");
        return -1;
    }
    
    ret = ioctl(fd, ANTSDR_IOC_GET_DAC_BYPASS, &bypass_status);
    if (ret < 0) {
        perror("Failed to get DAC bypass status");
        printf("This may indicate the driver doesn't support DAC bypass functionality.\n");
        close(fd);
        return -1;
    }
    
    printf("DAC bypass status: %s\n", bypass_status ? "ENABLED" : "DISABLED");
    
    if (bypass_status) {
        printf("  → PL-generated I/Q signals are being fed to AD9361 DAC\n");
        printf("  → Normal transmit path is bypassed\n");
    } else {
        printf("  → Normal transmit path is active\n");
        printf("  → Standard DMA-driven TX data is being used\n");
    }
    
    close(fd);
    return 0;
}

int main(int argc, char *argv[])
{
    if (argc < 2) {
        print_usage(argv[0]);
        return 1;
    }
    
    const char *command = argv[1];
    
    if (strcmp(command, "enable") == 0) {
        printf("Enabling PL DAC bypass mode...\n");
        return set_dac_bypass(1);
        
    } else if (strcmp(command, "disable") == 0) {
        printf("Disabling PL DAC bypass mode...\n");
        return set_dac_bypass(0);
        
    } else if (strcmp(command, "status") == 0) {
        return get_dac_bypass_status();
        
    } else if (strcmp(command, "help") == 0 || strcmp(command, "-h") == 0 || strcmp(command, "--help") == 0) {
        print_usage(argv[0]);
        return 0;
        
    } else {
        printf("Error: Unknown command '%s'\n\n", command);
        print_usage(argv[0]);
        return 1;
    }
    
    return 0;
}
