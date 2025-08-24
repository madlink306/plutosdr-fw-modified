
VIVADO_VERSION ?= 2023.2

# Use Buildroot External Linaro GCC 7.3-2018.05 arm-linux-gnueabihf Toolchain
CROSS_COMPILE = arm-linux-gnueabihf-
TOOLS_PATH = PATH="$(CURDIR)/buildroot/output/host/bin:$(CURDIR)/buildroot/output/host/sbin:$(PATH)"
TOOLCHAIN = $(CURDIR)/buildroot/output/host/bin/$(CROSS_COMPILE)gcc

NCORES = $(shell grep -c ^processor /proc/cpuinfo)
VIVADO_SETTINGS ?= /tools/Xilinx/Vivado/$(VIVADO_VERSION)/settings64.sh
VSUBDIRS = hdl buildroot linux u-boot-xlnx

VERSION=$(shell git describe --abbrev=4 --dirty --always --tags)
LATEST_TAG=$(shell git describe --abbrev=0 --tags)
UBOOT_VERSION=$(shell echo -n "PlutoSDR " && cd u-boot-xlnx && git describe --abbrev=0 --dirty --always --tags)
HAVE_VIVADO= $(shell bash -c "source $(VIVADO_SETTINGS) > /dev/null 2>&1 && vivado -version > /dev/null 2>&1 && echo 1 || echo 0")
XSA_URL ?= http://github.com/analogdevicesinc/plutosdr-fw/releases/download/${LATEST_TAG}/system_top.xsa

ifeq (1, ${HAVE_VIVADO})
	VIVADO_INSTALL= $(shell bash -c "source $(VIVADO_SETTINGS) > /dev/null 2>&1 && vivado -version | head -1 | awk '{print $2}'")
	ifeq (, $(findstring $(VIVADO_VERSION), $(VIVADO_INSTALL)))
$(warning *** This repository has only been tested with $(VIVADO_VERSION),)
$(warning *** and you have $(VIVADO_INSTALL))
$(warning *** Please 1] set the path to Vivado $(VIVADO_VERSION) OR)
$(warning ***        2] remove $(VIVADO_INSTALL) from the path OR)
$(error "      3] export VIVADO_VERSION=v20xx.x")
	endif
endif

TARGET ?= e200
SUPPORTED_TARGETS:=pluto sidekiqz2 ant e200 e310v2

# Include target specific constants
include scripts/$(TARGET).mk

ifeq (, $(shell which dfu-suffix))
$(warning "No dfu-utils in PATH consider doing: sudo apt-get install dfu-util")
TARGETS = build/$(TARGET).frm build/antsdr_dma.ko
ifeq (1, ${HAVE_VIVADO})
TARGETS += build/boot.frm jtag-bootstrap
endif
else
TARGETS = build/$(TARGET).dfu build/uboot-env.dfu build/$(TARGET).frm build/antsdr_dma.ko
ifeq (1, ${HAVE_VIVADO})
TARGETS += build/boot.dfu build/boot.frm jtag-bootstrap
endif
endif

ifeq ($(findstring $(TARGET),$(SUPPORTED_TARGETS)),)
all:
	@echo "Invalid TARGET variable; valid values are: $(SUPPORTED_TARGETS)" && \
	exit 1
else
all: clean-build $(TARGETS) zip-all legal-info
endif

.NOTPARALLEL: all

BUILD_TARGET_DTS_FILES:=$(foreach dts,$(TARGET_DTS_FILES),build/$(dts))

TOOLCHAIN:
	make -C buildroot ARCH=arm zynq_e200_defconfig
	make -C buildroot toolchain

build:
	mkdir -p $@
	mkdir -p $@/timestamps

build/timestamps:
	mkdir -p $@

# Timestamp tracking for incremental builds
build/timestamps/dma-sources.ts: $(shell find linux/drivers/misc/antsdr_dma -name "*.c" -o -name "*.h" -o -name "Makefile" -o -name "Kconfig" 2>/dev/null) | build/timestamps
	@touch $@

build/timestamps/xsa-hw.ts: hw/system_top.xsa | build/timestamps
	@touch $@

build/timestamps/dts-sources.ts: $(shell find linux/arch/arm/boot/dts -name "zynq-*.dtsi" -o -name "zynq-*.dts" 2>/dev/null) | build/timestamps
	@touch $@

%: build/%
	cp $< $@


### u-boot ###

u-boot-xlnx/u-boot u-boot-xlnx/tools/mkimage: TOOLCHAIN
	$(TOOLS_PATH) make -C u-boot-xlnx ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) zynq_$(TARGET)_defconfig
	$(TOOLS_PATH) make -C u-boot-xlnx ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) UBOOTVERSION="$(UBOOT_VERSION)"

.PHONY: u-boot-xlnx/u-boot

build/u-boot.elf: u-boot-xlnx/u-boot | build
	cp $< $@

build/uboot-env.txt: u-boot-xlnx/u-boot TOOLCHAIN | build
	$(TOOLS_PATH) CROSS_COMPILE=$(CROSS_COMPILE) scripts/get_default_envs.sh > $@

build/uboot-env.bin: build/uboot-env.txt
	u-boot-xlnx/tools/mkenvimage -s 0x20000 -o $@ $<

### Linux ###

# Linux kernel configuration (now builds ANTSDR driver as module)
linux/.config-dma-ready: TOOLCHAIN
	$(TOOLS_PATH) make -C linux ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) zynq_e200_defconfig
	@# Check if ANTSDR_DMA config is already enabled
	@if ! grep -q "CONFIG_ANTSDR_DMA" linux/.config; then \
		echo "CONFIG_ANTSDR_DMA=m" >> linux/.config; \
		echo "ANTSDR DMA driver configuration added as module"; \
	else \
		sed -i 's/CONFIG_ANTSDR_DMA=y/CONFIG_ANTSDR_DMA=m/' linux/.config; \
		echo "ANTSDR DMA driver changed to module for loadable deployment"; \
	fi
	@touch $@

linux/arch/arm/boot/zImage: linux/.config-dma-ready
	$(TOOLS_PATH) make -C linux -j $(NCORES) ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) zImage UIMAGE_LOADADDR=0x8000
	$(TOOLS_PATH) make -C linux -j $(NCORES) ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) uImage UIMAGE_LOADADDR=0x8000

# Build ANTSDR DMA driver module
linux/drivers/misc/antsdr_dma/antsdr_dma.ko: linux/.config-dma-ready
	@if grep -q "CONFIG_ANTSDR_DMA=m" linux/.config; then \
		$(TOOLS_PATH) make -C linux ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) modules_prepare; \
		$(TOOLS_PATH) make -C linux -j $(NCORES) ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) M=drivers/misc/antsdr_dma modules; \
	else \
		echo "ANTSDR DMA driver is built-in, no module to build"; \
		touch $@; \
	fi

# Build ANTSDR DMA Direct Register driver module
linux/drivers/misc/antsdr_dma/antsdr_dma_direct.ko: linux/.config-dma-ready
	@if grep -q "CONFIG_ANTSDR_DMA_DIRECT=m" linux/.config; then \
		$(TOOLS_PATH) make -C linux ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) modules_prepare; \
		$(TOOLS_PATH) make -C linux -j $(NCORES) ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) M=drivers/misc/antsdr_dma modules; \
	else \
		echo "ANTSDR DMA Direct driver not configured as module"; \
		touch $@; \
	fi

build/antsdr_dma.ko: linux/drivers/misc/antsdr_dma/antsdr_dma.ko | build
	@if grep -q "CONFIG_ANTSDR_DMA=m" linux/.config && [ -f $< ]; then \
		cp $< $@; \
		echo "ANTSDR DMA driver module built: $@"; \
	else \
		echo "ANTSDR DMA driver is built into kernel, creating placeholder"; \
		echo "# ANTSDR DMA driver built into kernel" > $@; \
	fi

build/antsdr_dma_direct.ko: linux/drivers/misc/antsdr_dma/antsdr_dma_direct.ko | build
	@if grep -q "CONFIG_ANTSDR_DMA_DIRECT=m" linux/.config && [ -f $< ]; then \
		cp $< $@; \
		echo "ANTSDR DMA Direct driver module built: $@"; \
	else \
		echo "ANTSDR DMA Direct driver not configured as module"; \
		echo "# ANTSDR DMA Direct driver not configured" > $@; \
	fi

.PHONY: linux/arch/arm/boot/zImage
.PHONY: linux/arch/arm/boot/uImage

build/zImage: linux/arch/arm/boot/zImage | build
	cp $< $@
build/uImage: linux/arch/arm/boot/uImage | build
	cp $< $@
### Device Tree ###

linux/arch/arm/boot/dts/%.dtb: TOOLCHAIN linux/arch/arm/boot/dts/%.dts linux/arch/arm/boot/dts/zynq-pluto-sdr.dtsi
	$(TOOLS_PATH) DTC_FLAGS=-@ make -C linux -j $(NCORES) ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) $(notdir $@)

build/%.dtb: linux/arch/arm/boot/dts/%.dtb | build
	dtc -q -@ -I dtb -O dts $< | sed 's/axi {/amba {/g' | dtc -q -@ -I dts -O dtb -o $@
	@echo "Device tree built: $@"

### Buildroot ###

buildroot/output/images/rootfs.cpio.gz: build/antsdr_dma.ko build/antsdr_dma_remote_control
	@echo device-fw $(VERSION)> $(CURDIR)/buildroot/board/$(TARGET)/VERSIONS
	@$(foreach dir,$(VSUBDIRS),echo $(dir) $(shell cd $(dir) && git describe --abbrev=4 --dirty --always --tags) >> $(CURDIR)/buildroot/board/$(TARGET)/VERSIONS;)
	make -C buildroot ARCH=arm zynq_e200_defconfig

ifneq (1, ${SKIP_LEGAL})
	make -C buildroot legal-info
	scripts/legal_info_html.sh "$(COMPLETE_NAME)" "$(CURDIR)/buildroot/board/$(TARGET)/VERSIONS"
	cp build/LICENSE.html buildroot/board/$(TARGET)/msd/LICENSE.html
endif

	make -C buildroot BUSYBOX_CONFIG_FILE=$(CURDIR)/buildroot/board/$(TARGET)/busybox-1.25.0.config all

### Kernel Modules Installation for overlay support ###

.PHONY: modules-install
modules-install: TOOLCHAIN linux/.config build/antsdr_dma.ko
	@echo "Installing kernel modules to buildroot target for overlay support..."
	@echo "Cleaning up old kernel module directories..."
	@rm -rf $(CURDIR)/buildroot/output/target/lib/modules/6.1.0-*
	@if [ -f linux/modules.order ]; then \
		$(TOOLS_PATH) make -C linux ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE) \
			INSTALL_MOD_PATH=$(CURDIR)/buildroot/output/target modules_install; \
		echo "Kernel modules installed to /lib/modules"; \
	else \
		echo "No kernel modules were built via standard build, creating directory structure"; \
		mkdir -p $(CURDIR)/buildroot/output/target/lib/modules/$(shell cd linux && $(TOOLS_PATH) make -s kernelrelease ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE))/extra; \
	fi
	@# Install ANTSDR DMA module if it was built as module
	@if grep -q "CONFIG_ANTSDR_DMA=m" linux/.config && [ -f build/antsdr_dma.ko ] && [ "$$(cat build/antsdr_dma.ko | head -c 30)" != "# ANTSDR DMA driver built into" ]; then \
		KERNEL_RELEASE=$$(cd linux && $(TOOLS_PATH) make -s kernelrelease ARCH=arm CROSS_COMPILE=$(CROSS_COMPILE)); \
		mkdir -p $(CURDIR)/buildroot/output/target/lib/modules/$$KERNEL_RELEASE/extra; \
		cp build/antsdr_dma.ko $(CURDIR)/buildroot/output/target/lib/modules/$$KERNEL_RELEASE/extra/; \
		echo "ANTSDR DMA module installed to /lib/modules/$$KERNEL_RELEASE/extra/"; \
		$(TOOLS_PATH) linux/scripts/depmod.sh $(CURDIR)/buildroot/output/target/lib/modules/$$KERNEL_RELEASE $(CURDIR)/buildroot/output/host/sbin/depmod $$KERNEL_RELEASE; \
		echo "Module dependencies updated"; \
	fi
	@# Install module loading configuration and init script
	@mkdir -p $(CURDIR)/buildroot/output/target/etc/modules-load.d
	@cp buildroot/board/e200/modules.conf $(CURDIR)/buildroot/output/target/etc/modules-load.d/antsdr.conf
	@mkdir -p $(CURDIR)/buildroot/output/target/etc/init.d
	@cp buildroot/board/e200/S15antsdr_dma $(CURDIR)/buildroot/output/target/etc/init.d/
	@chmod +x $(CURDIR)/buildroot/output/target/etc/init.d/S15antsdr_dma
	@echo "ANTSDR module loading configuration installed"
	@echo "Current kernel module directories:"
	@ls -la $(CURDIR)/buildroot/output/target/lib/modules/ | grep "^d" || echo "No module directories found"

buildroot/output/images/rootfs.cpio.gz: modules-install

.PHONY: buildroot/output/images/rootfs.cpio.gz

build/rootfs.cpio.gz: buildroot/output/images/rootfs.cpio.gz | build
	cp $< $@

build/$(TARGET).itb: u-boot-xlnx/tools/mkimage build/zImage build/rootfs.cpio.gz $(BUILD_TARGET_DTS_FILES) build/system_top.bit
	u-boot-xlnx/tools/mkimage -f scripts/$(TARGET).its $@

build/system_top.xsa: | build
ifneq (, $(wildcard hw/system_top.xsa))
	@echo "Using existing system_top.xsa from hw folder"
	cp hw/system_top.xsa $@
else ifeq (1, ${HAVE_VIVADO})
	bash -c "source $(VIVADO_SETTINGS) && make -C hdl/projects/$(TARGET) && cp hdl/projects/$(TARGET)/$(TARGET).sdk/system_top.xsa $@"
	unzip -l $@ | grep -q ps7_init || cp hdl/projects/$(TARGET)/$(TARGET).srcs/sources_1/bd/system/ip/system_sys_ps7_0/ps7_init* build/
else ifneq ($(XSA_FILE),)
	cp $(XSA_FILE) $@
else ifneq ($(XSA_URL),)
	wget -T 3 -t 1 -N --directory-prefix build $(XSA_URL)
endif

### TODO: Build system_top.xsa from src if dl fails ...

build/sdk/fsbl/Release/fsbl.elf build/system_top.bit : build/system_top.xsa
	rm -Rf build/sdk
ifeq (1, ${HAVE_VIVADO})
	bash -c "source $(VIVADO_SETTINGS) && xsct scripts/create_fsbl_project.tcl"
else
	unzip -o build/system_top.xsa system_top.bit -d build
endif

build/boot.bin: build/sdk/fsbl/Release/fsbl.elf build/u-boot.elf
	@echo img:{[bootloader] $^ } > build/boot.bif
	bash -c "source $(VIVADO_SETTINGS) && bootgen -image build/boot.bif -w -o $@"

### MSD update firmware file ###

build/$(TARGET).frm: build/$(TARGET).itb
	md5sum $< | cut -d ' ' -f 1 > $@.md5
	cat $< $@.md5 > $@

build/boot.frm: build/boot.bin build/uboot-env.bin scripts/target_mtd_info.key
	cat $^ | tee $@ | md5sum | cut -d ' ' -f1 | tee -a $@

### DFU update firmware file ###

build/%.dfu: build/%.bin
	cp $< $<.tmp
	dfu-suffix -a $<.tmp -v $(DEVICE_VID) -p $(DEVICE_PID)
	mv $<.tmp $@

build/$(TARGET).dfu: build/$(TARGET).itb
	cp $< $<.tmp
	dfu-suffix -a $<.tmp -v $(DEVICE_VID) -p $(DEVICE_PID)
	mv $<.tmp $@

clean-build:
	rm -f $(notdir $(wildcard build/*))
	rm -rf build/*

clean-dma:
	rm -f linux/drivers/misc/antsdr_dma/antsdr_dma.ko
	rm -f linux/drivers/misc/antsdr_dma/*.o
	rm -f linux/drivers/misc/antsdr_dma/*.mod*
	rm -f build/antsdr_dma.ko build/antsdr_dma_test
	rm -f build/timestamps/dma-sources.ts
	@echo "DMA driver build artifacts cleaned"

clean-timestamps:
	rm -rf build/timestamps
	@echo "Build timestamps cleared - next build will be full rebuild"

clean:
	make -C u-boot-xlnx clean
	make -C linux clean
	make -C buildroot clean
#	make -C hdl clean
	rm -f $(notdir $(wildcard build/*))
	rm -rf build/*

SDIMGDIR = $(CURDIR)/build_sdimg
sdimg: build/
	mkdir -p $(SDIMGDIR)
	@echo "Building SD card image files..."
	@# Copy essential files
	cp build/sdk/fsbl/Release/fsbl.elf 	$(SDIMGDIR)/fsbl.elf  
	cp build/system_top.bit 	$(SDIMGDIR)/system_top.bit
	cp build/u-boot.elf 		$(SDIMGDIR)/u-boot.elf
	cp $(CURDIR)/linux/arch/arm/boot/uImage	$(SDIMGDIR)/uImage
	cp build/zynq-e200.dtb 		$(SDIMGDIR)/devicetree.dtb
	cp build/uboot-env.txt  	$(SDIMGDIR)/uEnv.txt
	cp build/rootfs.cpio.gz  	$(SDIMGDIR)/ramdisk.image.gz
	@# Create compressed ramdisk
	mkimage -A arm -T ramdisk -C gzip -d $(SDIMGDIR)/ramdisk.image.gz $(SDIMGDIR)/uramdisk.image.gz
	@# Create BOOT.bin
	touch 	$(SDIMGDIR)/boot.bif
	echo "img : {[bootloader] $(SDIMGDIR)/fsbl.elf  $(SDIMGDIR)/system_top.bit  $(SDIMGDIR)/u-boot.elf}" >  $(SDIMGDIR)/boot.bif
ifeq (1, ${HAVE_VIVADO})
	bash -c "source $(VIVADO_SETTINGS) && bootgen -image $(SDIMGDIR)/boot.bif -w -o $(SDIMGDIR)/BOOT.bin"
else
	@echo "⚠️  Vivado not available, BOOT.bin cannot be generated"
	touch $(SDIMGDIR)/BOOT.bin
endif
	@# Clean up intermediate files
	rm -f $(SDIMGDIR)/fsbl.elf
	rm -f $(SDIMGDIR)/system_top.bit
	rm -f $(SDIMGDIR)/u-boot.elf
	rm -f $(SDIMGDIR)/ramdisk.image.gz 
	rm -f $(SDIMGDIR)/boot.bif
	@echo "✅ SD card image files ready in $(SDIMGDIR)/"

zip-all: $(TARGETS)
	zip -j build/$(ZIP_ARCHIVE_PREFIX)-fw-$(VERSION).zip $^

dfu-$(TARGET): build/$(TARGET).dfu
	dfu-util -D build/$(TARGET).dfu -a firmware.dfu
	dfu-util -e

dfu-sf-uboot: build/boot.dfu build/uboot-env.dfu
	echo "Erasing u-boot be careful - Press Return to continue... " && read key  && \
		dfu-util -D build/boot.dfu -a boot.dfu && \
		dfu-util -D build/uboot-env.dfu -a uboot-env.dfu
	dfu-util -e

dfu-all: build/$(TARGET).dfu build/boot.dfu build/uboot-env.dfu
	echo "Erasing u-boot be careful - Press Return to continue... " && read key && \
		dfu-util -D build/$(TARGET).dfu -a firmware.dfu && \
		dfu-util -D build/boot.dfu -a boot.dfu  && \
		dfu-util -D build/uboot-env.dfu -a uboot-env.dfu
	dfu-util -e

# E200 uses different update mechanism - copy .frm file and run update script
ifeq ($(TARGET),e200)
# E200 firmware update using .frm file and update script
dfu-ram: build/$(TARGET).frm
	@echo "E200 doesn't support DFU - use firmware-update instead"
	@echo "Use 'make firmware-update' for E200 boards"

dfu-flash: build/$(TARGET).frm
	@echo "E200 doesn't support DFU - use firmware-update instead" 
	@echo "Use 'make firmware-update' for E200 boards"

dfu-persistent: build/$(TARGET).frm
	@echo "E200 doesn't support DFU - use firmware-update instead"
	@echo "Use 'make firmware-update' for E200 boards"

# E200 firmware update method - build everything first to ensure driver is included
firmware-update: build/$(TARGET).frm build/antsdr_dma.ko build/antsdr_dma_remote_control
	@echo "Deploying persistent firmware to E200 board at 192.168.1.12..."
	@if grep -q "CONFIG_ANTSDR_DMA=y" linux/.config; then \
		echo "This firmware includes the ANTSDR driver built into the kernel."; \
	else \
		echo "This firmware includes the ANTSDR driver as a loadable module."; \
	fi
	@echo "Warning: This will update the firmware on the E200 board!"
	@echo "Press Ctrl+C to cancel, or Enter to continue..."
	@read confirm
	scp build/$(TARGET).frm root@192.168.1.12:/tmp/
	ssh root@192.168.1.12 "cd /tmp && update_frm.sh $(TARGET).frm"
	@echo "Firmware update completed!"
	@echo "Board will reboot with new firmware including ANTSDR driver"
	@if grep -q "CONFIG_ANTSDR_DMA=y" linux/.config; then \
		echo "The ANTSDR driver is built into the kernel and will auto-load on boot"; \
	else \
		echo "After reboot, the ANTSDR driver will auto-load on boot"; \
	fi

else
# Standard DFU targets for other boards (pluto, etc.)
dfu-ram: build/$(TARGET).dfu
	sshpass -p analog ssh root@192.168.1.12 '/usr/sbin/device_reboot ram;'
	sleep 7
	dfu-util -D build/$(TARGET).dfu -a firmware.dfu
	dfu-util -e

# Deploy to persistent flash storage (survives reboots)
dfu-flash: build/$(TARGET).dfu
	@echo "Warning: This will overwrite persistent flash storage!"
	@echo "Press Ctrl+C to cancel, or Enter to continue..."
	@read confirm
	sshpass -p analog ssh root@192.168.1.12 '/usr/sbin/device_reboot sf;'
	sleep 7
	dfu-util -D build/$(TARGET).dfu -a firmware.dfu
	dfu-util -e
	@echo "Firmware deployed to persistent flash storage"
	@echo "The device will now boot from flash on every reboot"

# Deploy complete firmware including bootloader to flash (most persistent)
dfu-persistent: build/$(TARGET).dfu build/boot.dfu build/uboot-env.dfu
	@echo "Warning: This will completely reflash the device with persistent firmware!"
	@echo "This includes bootloader, environment, and main firmware"
	@echo "Press Ctrl+C to cancel, or Enter to continue..."
	@read confirm
	sshpass -p analog ssh root@192.168.1.12 '/usr/sbin/device_reboot sf;'
	sleep 7
	dfu-util -D build/boot.dfu -a boot.dfu
	dfu-util -D build/uboot-env.dfu -a uboot-env.dfu  
	dfu-util -D build/$(TARGET).dfu -a firmware.dfu
	dfu-util -e
	@echo "Complete persistent firmware deployed!"
	@echo "Device will boot from flash with your custom firmware"
endif

# Quick deploy driver and apps to running system (requires rebuild on reboot)
deploy-driver: build/antsdr_dma.ko build/antsdr_dma_remote_control
	@echo "Deploying driver and applications to running system..."
	scp build/antsdr_dma.ko build/antsdr_dma_remote_control root@192.168.1.12:/tmp/
	ssh root@192.168.1.12 "rmmod antsdr_dma 2>/dev/null || true; insmod /tmp/antsdr_dma.ko"
	@echo "Driver and applications deployed to /tmp/"
	@echo "Note: This deployment is temporary and will be lost on reboot"
ifeq ($(TARGET),e200)
	@echo "Use 'make firmware-update' for permanent deployment on E200"
else
	@echo "Use 'make dfu-persistent' for permanent deployment"
endif

jtag-bootstrap: build/u-boot.elf build/ps7_init.tcl build/system_top.bit scripts/run.tcl scripts/run-xsdb.tcl
	$(TOOLS_PATH) $(CROSS_COMPILE)strip build/u-boot.elf
	zip -j build/$(ZIP_ARCHIVE_PREFIX)-$@-$(VERSION).zip $^

sysroot: buildroot/output/images/rootfs.cpio.gz
	tar czfh build/sysroot-$(VERSION).tar.gz --hard-dereference --exclude=usr/share/man --exclude=dev --exclude=etc -C buildroot/output staging

legal-info: buildroot/output/images/rootfs.cpio.gz
ifneq (1, ${SKIP_LEGAL})
	tar czvf build/legal-info-$(VERSION).tar.gz -C buildroot/output legal-info
endif

build/antsdr_dma_remote_control: antsdr_app/antsdr_dma_remote_control.c TOOLCHAIN | build
	$(TOOLS_PATH) $(CROSS_COMPILE)gcc -Wall -Wextra -O2 -std=gnu99 -o $@ $< -lpthread
	@echo "ANTSDR DMA remote control application built: $@"

build/antsdr_dma_test: antsdr_dma_test_enhanced.c TOOLCHAIN | build
	$(TOOLS_PATH) $(CROSS_COMPILE)gcc -Wall -Wextra -O2 -std=gnu99 -o $@ $< -lpthread
	@echo "ANTSDR DMA test application built: $@"

antsdr-test: build/antsdr_dma_test
	@echo "ANTSDR test application ready: build/antsdr_dma_test"

### Quick Build Targets for Development ###

# Quick build when only DMA driver or XSA changes
quickbuild-dma: build/antsdr_dma.ko build/antsdr_dma_remote_control
	@echo "Quick DMA driver build completed"

# Quick build when only XSA file changes
quickbuild-xsa: build/system_top.bit build/$(TARGET).itb
	@echo "Quick XSA build completed"

# Quick build for both DMA and XSA changes
quickbuild: build/antsdr_dma.ko build/antsdr_dma_test build/antsdr_dma_remote_control build/system_top.bit build/$(TARGET).itb
	@echo "Quick build completed - DMA driver and firmware updated"

# Force rebuild of DMA driver only
rebuild-dma:
	rm -f linux/drivers/misc/antsdr_dma/antsdr_dma.ko build/antsdr_dma.ko
	$(MAKE) build/antsdr_dma.ko

# Force rebuild when XSA changes
rebuild-xsa:
	rm -f build/system_top.xsa build/system_top.bit build/$(TARGET).itb
	$(MAKE) build/$(TARGET).itb

# Development build - lightweight for testing driver changes
devbuild: build/antsdr_dma.ko build/antsdr_dma_test build/antsdr_dma_remote_control
	@echo "Development build completed"
	@echo "Driver module: build/antsdr_dma.ko"
	@echo "Test app: build/antsdr_dma_test"
	@echo "Remote control app: build/antsdr_dma_remote_control"
	@echo ""
	@echo "To deploy on target:"
	@echo "  scp build/antsdr_dma.ko build/antsdr_dma_test build/antsdr_dma_remote_control root@$(TARGET):"
	@echo "  ssh root@$(TARGET) 'insmod antsdr_dma.ko && ./antsdr_dma_remote_control -h'"

# Show build status and what needs rebuilding
status:
	@echo "=== ANTSDR Build Status ==="
	@echo "Target: $(TARGET)"
	@echo "Cross-compile: $(CROSS_COMPILE)"
	@echo "Vivado available: $(HAVE_VIVADO)"
	@echo ""
	@echo "=== File Status ==="
	@[ -f hw/system_top.xsa ] && echo "✓ hw/system_top.xsa (ready)" || echo "✗ hw/system_top.xsa (missing)"
	@[ -f build/system_top.xsa ] && echo "✓ build/system_top.xsa" || echo "✗ build/system_top.xsa (needs build)"
	@[ -f build/antsdr_dma.ko ] && echo "✓ build/antsdr_dma.ko" || echo "✗ build/antsdr_dma.ko (needs build)"
	@[ -f build/antsdr_dma_test ] && echo "✓ build/antsdr_dma_test" || echo "✗ build/antsdr_dma_test (needs build)"
	@[ -f build/$(TARGET).itb ] && echo "✓ build/$(TARGET).itb" || echo "✗ build/$(TARGET).itb (needs build)"
	@echo ""
	@echo "=== Suggested Build Commands ==="
	@echo "Full build:       make all"
	@echo "DMA only:         make devbuild"
	@echo "Quick rebuild:    make quickbuild"
	@echo "Clean DMA:        make clean-dma"

# Help target
help:
	@echo "=== ANTSDR Build System Help ==="
	@echo ""
	@echo "Main targets:"
	@echo "  all              - Full firmware build (includes DMA driver)"
	@echo "  devbuild         - Build DMA driver and test app only"
	@echo "  quickbuild       - Quick rebuild when DMA/XSA changes"
	@echo "  quickbuild-dma   - Quick rebuild DMA driver only"  
	@echo "  quickbuild-xsa   - Quick rebuild when XSA changes"
	@echo ""
	@echo "Development targets:"
	@echo "  build/antsdr_dma.ko    - Build DMA driver module"
	@echo "  build/antsdr_dma_test  - Build test application"
	@echo "  rebuild-dma            - Force rebuild DMA driver"
	@echo "  rebuild-xsa            - Force rebuild XSA components"
	@echo ""
	@echo "Deployment targets:"
ifeq ($(TARGET),e200)
	@echo "  firmware-update  - Deploy firmware to E200 using .frm file"
	@echo "  deploy-driver    - Quick deploy driver to running system (temporary)"
else
	@echo "  dfu-ram          - Deploy to RAM (temporary, lost on reboot)"
	@echo "  dfu-flash        - Deploy to persistent flash storage"
	@echo "  dfu-persistent   - Deploy complete firmware to flash (most persistent)"
	@echo "  deploy-driver    - Quick deploy driver to running system (temporary)"
endif
	@echo ""
	@echo "Clean targets:"
	@echo "  clean-dma        - Clean DMA driver build artifacts"
	@echo "  clean-timestamps - Reset build timestamps (forces full rebuild)"
	@echo "  clean-build      - Clean build directory"
	@echo "  clean            - Full clean"
	@echo ""
	@echo "Info targets:"
	@echo "  status           - Show build status"
	@echo "  help             - Show this help"
	@echo ""
ifeq ($(TARGET),e200)
	@echo "E200 Notes:"
	@echo "  - E200 boards use .frm files for firmware updates"
	@echo "  - Use 'make firmware-update' to deploy firmware to E200"
	@echo "  - Driver will be included in firmware after firmware-update"
else
	@echo "Persistence Notes:"
	@echo "  - dfu-ram: Loads firmware to RAM, lost on reboot (fastest for testing)"
	@echo "  - dfu-flash: Writes firmware to flash, survives reboots"
	@echo "  - dfu-persistent: Complete reflash including bootloader (most permanent)"
	@echo "  - After dfu-persistent, your ANTSDR driver will auto-load on every boot"
endif

.PHONY: antsdr-test quickbuild-dma quickbuild-xsa quickbuild rebuild-dma rebuild-xsa devbuild status help clean-dma clean-timestamps dfu-flash dfu-persistent deploy-driver firmware-update

git-update-all:
	git submodule update --recursive --remote

git-pull:
	git pull --recurse-submodules
