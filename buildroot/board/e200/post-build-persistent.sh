#!/bin/sh
# Post-build script for ANTSDR E200 with persistent filesystem
# args from BR2_ROOTFS_POST_SCRIPT_ARGS
# $2    board name
. ${BR2_CONFIG}
set -e

INSTALL=install

# Add a console on tty1
grep -qE '^ttyGS0::' ${TARGET_DIR}/etc/inittab || \
sed -i '/GENERIC_SERIAL/a\
ttyGS0::respawn:/sbin/getty -L ttyGS0 0 vt100 # USB console' ${TARGET_DIR}/etc/inittab

grep -qE '^::sysinit:/bin/mount -t debugfs' ${TARGET_DIR}/etc/inittab || \
sed -i '/hostname/a\
::sysinit:/bin/mount -t debugfs none /sys/kernel/debug/' ${TARGET_DIR}/etc/inittab

sed -i -e '/::sysinit:\/bin\/hostname -F \/etc\/hostname/d' ${TARGET_DIR}/etc/inittab

# For persistent filesystem, remove MTD mount and add SD card mounts
sed -i '/mtd2.*jffs2/d' ${TARGET_DIR}/etc/fstab 2>/dev/null || true
grep -q mmcblk0p1 ${TARGET_DIR}/etc/fstab || echo "/dev/mmcblk0p1 /boot vfat rw,noatime 0 0" >> ${TARGET_DIR}/etc/fstab
grep -q tmpfs ${TARGET_DIR}/etc/fstab || echo "tmpfs /tmp tmpfs rw,nodev,nosuid,size=10M 0 0" >> ${TARGET_DIR}/etc/fstab

# Create boot directory for mounting boot partition
mkdir -p ${TARGET_DIR}/boot

# Set up network configuration for persistent filesystem
cat > ${TARGET_DIR}/etc/network/interfaces << 'EOF'
auto lo
iface lo inet loopback

auto eth0
iface eth0 inet static
    address 192.168.1.12
    netmask 255.255.255.0
    gateway 192.168.1.1

auto usb0
iface usb0 inet static
    address 192.168.2.1
    netmask 255.255.255.0
EOF

# Set hostname
echo "ant" > ${TARGET_DIR}/etc/hostname

# Create a simple startup script to load kernel modules and configure GPIO
cat > ${TARGET_DIR}/etc/init.d/S99antsdr << 'EOF'
#!/bin/sh

case "$1" in
    start)
        echo "Starting ANTSDR services..."
        
        # Load ANTSDR DMA driver if present
        if [ -f /lib/modules/$(uname -r)/extra/antsdr_dma.ko ]; then
            echo "Loading ANTSDR DMA driver..."
            insmod /lib/modules/$(uname -r)/extra/antsdr_dma.ko || true
        fi
        
        # Set up any required GPIO configurations
        echo "ANTSDR services started"
        ;;
    stop)
        echo "Stopping ANTSDR services..."
        rmmod antsdr_dma 2>/dev/null || true
        echo "ANTSDR services stopped"
        ;;
    restart)
        "$0" stop
        "$0" start
        ;;
    *)
        echo "Usage: $0 {start|stop|restart}"
        exit 1
        ;;
esac

exit 0
EOF

chmod +x ${TARGET_DIR}/etc/init.d/S99antsdr

# Remove the mass storage device iiod service since we want persistent operation
rm -f ${TARGET_DIR}/etc/init.d/S99iiod

# Clean up dropbear SSH configuration (will be regenerated on first boot)
rm -Rf ${TARGET_DIR}/etc/dropbear

echo "Post-build script completed for persistent filesystem"
