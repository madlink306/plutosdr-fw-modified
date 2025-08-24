# Makefile for ANTSDR DAC Bypass utilities and enhanced DMA test
# 
# This Makefile builds the DAC bypass control utility and the enhanced DMA test
# application with remote control and DAC bypass support.

CC = gcc
CFLAGS = -Wall -Wextra -O2 -std=c99
LDFLAGS = -lpthread

# Source files
DAC_BYPASS_SRC = dac_bypass_control.c
DMA_TEST_SRC = antsdr_dma_test_enhanced.c

# Targets
DAC_BYPASS_TARGET = dac_bypass_control
DMA_TEST_TARGET = antsdr_dma_test_enhanced

# Default target
all: $(DAC_BYPASS_TARGET) $(DMA_TEST_TARGET)

# DAC bypass control utility
$(DAC_BYPASS_TARGET): $(DAC_BYPASS_SRC)
	$(CC) $(CFLAGS) -o $@ $< $(LDFLAGS)

# Enhanced DMA test application
$(DMA_TEST_TARGET): $(DMA_TEST_SRC)
	$(CC) $(CFLAGS) -o $@ $< $(LDFLAGS)

# Install targets to /usr/local/bin (requires sudo)
install: all
	install -m 755 $(DAC_BYPASS_TARGET) /usr/local/bin/
	install -m 755 $(DMA_TEST_TARGET) /usr/local/bin/
	install -m 755 antsdr_remote_client.py /usr/local/bin/
	@echo "Installed utilities to /usr/local/bin/"
	@echo "Usage examples:"
	@echo "  dac_bypass_control enable"
	@echo "  antsdr_dma_test_enhanced -r -D"
	@echo "  antsdr_remote_client.py 192.168.1.12 set_dac_bypass 1"

# Clean build artifacts
clean:
	rm -f $(DAC_BYPASS_TARGET) $(DMA_TEST_TARGET)

# Help target
help:
	@echo "Available targets:"
	@echo "  all        - Build all utilities (default)"
	@echo "  install    - Install utilities to /usr/local/bin (requires sudo)"
	@echo "  clean      - Remove build artifacts"
	@echo "  help       - Show this help message"
	@echo ""
	@echo "Utilities:"
	@echo "  $(DAC_BYPASS_TARGET)  - Standalone DAC bypass control"
	@echo "  $(DMA_TEST_TARGET)    - Enhanced DMA test with remote control"
	@echo "  antsdr_remote_client.py - Python remote control client"

# Test targets for development
test-dac-bypass: $(DAC_BYPASS_TARGET)
	@echo "Testing DAC bypass utility..."
	./$(DAC_BYPASS_TARGET) status
	@echo "Test completed. Check output above for any errors."

test-remote: $(DMA_TEST_TARGET)
	@echo "Testing remote control functionality..."
	@echo "Starting enhanced DMA test in daemon mode..."
	@echo "Use Ctrl+C to stop the test"
	./$(DMA_TEST_TARGET) -D

# Development targets
debug: CFLAGS += -g -DDEBUG
debug: all

# Create build package
package: clean all
	@mkdir -p antsdr_dac_bypass_package
	@cp $(DAC_BYPASS_TARGET) $(DMA_TEST_TARGET) antsdr_remote_client.py antsdr_dac_bypass_package/
	@cp AD9361_DAC_BYPASS_GUIDE.md antsdr_dac_bypass_package/
	@cp Makefile antsdr_dac_bypass_package/
	@echo "#!/bin/bash" > antsdr_dac_bypass_package/install.sh
	@echo "# Installation script for ANTSDR DAC Bypass utilities" >> antsdr_dac_bypass_package/install.sh
	@echo "sudo make install" >> antsdr_dac_bypass_package/install.sh
	@chmod +x antsdr_dac_bypass_package/install.sh
	@tar czf antsdr_dac_bypass_package.tar.gz antsdr_dac_bypass_package/
	@rm -rf antsdr_dac_bypass_package/
	@echo "Package created: antsdr_dac_bypass_package.tar.gz"

.PHONY: all install clean help test-dac-bypass test-remote debug package
