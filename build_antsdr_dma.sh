#!/bin/bash

# ANTSDR DMA Implementation Build and Test Script
# Option 2: Custom Driver for UDP Streaming using Xilinx AXI DMA

set -e

echo "=========================================="
echo "ANTSDR DMA Implementation Build Script"
echo "Option 2: Custom Driver for UDP Streaming"
echo "=========================================="

# Configuration
CROSS_COMPILE=${CROSS_COMPILE:-arm-linux-gnueabihf-}
ARCH=${ARCH:-arm}
BUILD_DIR="$(pwd)"
LINUX_DIR="$BUILD_DIR/linux"

# Functions
print_status() {
    echo -e "\n[INFO] $1"
}

print_error() {
    echo -e "\n[ERROR] $1" >&2
}

print_success() {
    echo -e "\n[SUCCESS] $1"
}

check_prerequisites() {
    print_status "Checking prerequisites..."
    
    # Check cross-compiler
    if ! command -v ${CROSS_COMPILE}gcc &> /dev/null; then
        print_error "Cross-compiler ${CROSS_COMPILE}gcc not found!"
        echo "Please install ARM cross-compilation toolchain"
        exit 1
    fi
    
    # Check source directories
    if [ ! -d "$LINUX_DIR" ]; then
        print_error "Linux source directory not found: $LINUX_DIR"
        exit 1
    fi
    
    print_success "Prerequisites OK"
}

build_kernel_config() {
    print_status "Building kernel configuration..."
    
    cd "$LINUX_DIR"
    
    # Build E200 defconfig
    make ARCH=$ARCH CROSS_COMPILE=$CROSS_COMPILE zynq_e200_defconfig
    
    # Verify ANTSDR DMA configuration
    if grep -q "CONFIG_ANTSDR_DMA=m" .config; then
        print_success "ANTSDR DMA module configuration found"
    else
        print_error "ANTSDR DMA module not configured properly"
        exit 1
    fi
    
    # Verify Xilinx DMA configuration
    if grep -q "CONFIG_XILINX_DMA=y" .config; then
        print_success "Xilinx DMA engine configuration found"
    else
        print_error "Xilinx DMA engine not configured properly"
        exit 1
    fi
}

build_driver() {
    print_status "Building ANTSDR DMA driver..."
    
    cd "$LINUX_DIR"
    
    # Prepare modules build environment
    make ARCH=$ARCH CROSS_COMPILE=$CROSS_COMPILE modules_prepare
    
    # Build the ANTSDR DMA driver
    make ARCH=$ARCH CROSS_COMPILE=$CROSS_COMPILE M=drivers/misc/antsdr_dma modules
    
    if [ -f "drivers/misc/antsdr_dma/antsdr_dma.ko" ]; then
        print_success "ANTSDR DMA driver built successfully"
        cp drivers/misc/antsdr_dma/antsdr_dma.ko "$BUILD_DIR/"
    else
        print_error "Failed to build ANTSDR DMA driver"
        exit 1
    fi
}

build_test_app() {
    print_status "Building test application..."
    
    cd "$BUILD_DIR"
    
    # Build test application
    make -f Makefile.antsdr_test CROSS_COMPILE=$CROSS_COMPILE
    
    if [ -f "antsdr_dma_test" ]; then
        print_success "Test application built successfully"
    else
        print_error "Failed to build test application"
        exit 1
    fi
}

build_device_tree() {
    print_status "Building device tree..."
    
    cd "$LINUX_DIR"
    
    # Build device tree
    make ARCH=$ARCH CROSS_COMPILE=$CROSS_COMPILE dtbs
    
    if [ -f "arch/arm/boot/dts/zynq-e200.dtb" ]; then
        print_success "Device tree built successfully"
        cp arch/arm/boot/dts/zynq-e200.dtb "$BUILD_DIR/"
    else
        print_error "Failed to build device tree"
        exit 1
    fi
}

create_deployment_package() {
    print_status "Creating deployment package..."
    
    cd "$BUILD_DIR"
    
    # Create deployment directory
    DEPLOY_DIR="antsdr_dma_deploy"
    rm -rf "$DEPLOY_DIR"
    mkdir -p "$DEPLOY_DIR"
    
    # Copy files
    cp antsdr_dma.ko "$DEPLOY_DIR/"
    cp antsdr_dma_test "$DEPLOY_DIR/"
    cp udp_receiver.py "$DEPLOY_DIR/"
    cp zynq-e200.dtb "$DEPLOY_DIR/"
    cp ANTSDR_DMA_README.md "$DEPLOY_DIR/"
    
    # Create install script
    cat > "$DEPLOY_DIR/install.sh" << 'EOF'
#!/bin/bash
# ANTSDR DMA Installation Script

echo "Installing ANTSDR DMA driver and test application..."

# Copy device tree (requires reboot)
if [ -f "zynq-e200.dtb" ]; then
    echo "Installing device tree..."
    cp zynq-e200.dtb /boot/
    echo "Device tree installed. Reboot required for changes to take effect."
fi

# Install driver module
if [ -f "antsdr_dma.ko" ]; then
    echo "Installing driver module..."
    cp antsdr_dma.ko /lib/modules/$(uname -r)/extra/
    depmod -a
    echo "Driver module installed"
fi

# Install test application
if [ -f "antsdr_dma_test" ]; then
    echo "Installing test application..."
    cp antsdr_dma_test /usr/local/bin/
    chmod +x /usr/local/bin/antsdr_dma_test
    echo "Test application installed"
fi

# Install UDP receiver
if [ -f "udp_receiver.py" ]; then
    echo "Installing UDP receiver..."
    cp udp_receiver.py /usr/local/bin/
    chmod +x /usr/local/bin/udp_receiver.py
    echo "UDP receiver installed"
fi

echo ""
echo "Installation complete!"
echo ""
echo "Usage:"
echo "1. Reboot the system if device tree was updated"
echo "2. Load driver: modprobe antsdr_dma"
echo "3. Run test: antsdr_dma_test -i <PC_IP> -p <PORT> -s"
echo ""
EOF
    
    chmod +x "$DEPLOY_DIR/install.sh"
    
    # Create usage example
    cat > "$DEPLOY_DIR/usage_example.sh" << 'EOF'
#!/bin/bash
# ANTSDR DMA Usage Example

echo "ANTSDR DMA Usage Example"
echo "========================"

# Load the driver
echo "1. Loading driver module..."
modprobe antsdr_dma

# Check if device is available
if [ -c "/dev/antsdr_dma" ]; then
    echo "   Driver loaded successfully"
else
    echo "   ERROR: Driver failed to load or device not available"
    exit 1
fi

# Example test run
echo ""
echo "2. Running test (replace IP with your PC's IP)..."
echo "   On PC: python3 /usr/local/bin/udp_receiver.py -p 12345 -s"
echo "   On ANTSDR: antsdr_dma_test -i 192.168.1.100 -p 12345 -d 10 -s"
echo ""
echo "   Adjust IP address and port as needed for your network setup"
echo ""
EOF
    
    chmod +x "$DEPLOY_DIR/usage_example.sh"
    
    # Create archive
    tar -czf antsdr_dma_deploy.tar.gz "$DEPLOY_DIR"
    
    print_success "Deployment package created: antsdr_dma_deploy.tar.gz"
}

show_summary() {
    print_status "Build Summary"
    echo "=============="
    echo "Files created:"
    echo "  • antsdr_dma.ko           - Kernel driver module"
    echo "  • antsdr_dma_test         - Test application"  
    echo "  • zynq-e200.dtb          - Device tree blob"
    echo "  • antsdr_dma_deploy.tar.gz - Complete deployment package"
    echo ""
    echo "Implementation details:"
    echo "  • Uses Xilinx AXI DMA at 0x40400000 (following xilinx_axidma patterns)"
    echo "  • AXI GPIO at 0x41200000 for enable control"
    echo "  • S2MM DMA channel with IRQ 61"
    echo "  • Standard Linux DMA engine APIs"
    echo "  • UDP streaming to configurable destination"
    echo ""
    echo "Next steps:"
    echo "  1. Copy antsdr_dma_deploy.tar.gz to ANTSDR E200 board"
    echo "  2. Extract and run install.sh as root"
    echo "  3. Reboot if device tree was updated"
    echo "  4. Load driver and run tests"
    echo ""
    echo "For detailed usage instructions, see ANTSDR_DMA_README.md"
}

# Main execution
main() {
    case "${1:-all}" in
        "check")
            check_prerequisites
            ;;
        "config")
            check_prerequisites
            build_kernel_config
            ;;
        "driver")
            check_prerequisites
            build_kernel_config
            build_driver
            ;;
        "test")
            check_prerequisites
            build_test_app
            ;;
        "dtb")
            check_prerequisites
            build_kernel_config
            build_device_tree
            ;;
        "package")
            create_deployment_package
            ;;
        "all")
            check_prerequisites
            build_kernel_config
            build_driver
            build_test_app
            build_device_tree
            create_deployment_package
            show_summary
            ;;
        "help")
            echo "Usage: $0 [command]"
            echo ""
            echo "Commands:"
            echo "  check    - Check prerequisites only"
            echo "  config   - Build kernel configuration" 
            echo "  driver   - Build driver module"
            echo "  test     - Build test application"
            echo "  dtb      - Build device tree"
            echo "  package  - Create deployment package"
            echo "  all      - Build everything (default)"
            echo "  help     - Show this help"
            echo ""
            echo "Environment variables:"
            echo "  CROSS_COMPILE - Cross-compiler prefix (default: arm-linux-gnueabihf-)"
            echo "  ARCH          - Target architecture (default: arm)"
            ;;
        *)
            print_error "Unknown command: $1"
            echo "Use '$0 help' for usage information"
            exit 1
            ;;
    esac
}

main "$@"
