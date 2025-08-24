#!/bin/sh

# DMA Register Monitor during Transfer
# This script monitors DMA registers before, during, and after a transfer

echo "=== DMA Register Monitoring Test ==="
echo "This will start the remote control app and monitor DMA registers"
echo ""

# Function to read and display key DMA registers
show_dma_status() {
    echo "--- DMA Status at $(date) ---"
    echo -n "S2MM_LENGTH  [0x40400058] = "
    devmem 0x40400058 2>/dev/null || echo "ERROR"
    echo -n "S2MM_DMASR   [0x40400034] = "
    devmem 0x40400034 2>/dev/null || echo "ERROR"
    echo -n "S2MM_DA      [0x40400048] = "
    devmem 0x40400048 2>/dev/null || echo "ERROR"
    echo ""
}

echo "Step 1: Initial DMA Status (before any transfers)"
show_dma_status

echo "Step 2: Starting antsdr_dma_remote_control in background..."
echo "   The app will listen for UDP commands on port 8080"

# Start the remote control app in background with minimal output
cd /root
nohup ./antsdr_dma_remote_control -p 1 -d /dev/antsdr_dma 2>&1 | tee /tmp/dma_app.log &
APP_PID=$!

echo "   Remote control app started with PID: $APP_PID"
echo "   Logs are being saved to /tmp/dma_app.log"

# Give the app time to initialize
sleep 2

echo ""
echo "Step 3: DMA Status after app initialization"
show_dma_status

echo "Step 4: The app is now running and ready for UDP commands"
echo ""
echo "💡 To monitor DMA registers during actual transfers:"
echo "   1. Send UDP commands from PC to start/stop streaming"
echo "   2. Run: watch -n 0.5 'devmem 0x40400058 && devmem 0x40400034'"
echo "   3. Or run: sh /tmp/simple_dma_monitor.sh"
echo ""
echo "📡 App status:"
echo "   - Listening on UDP port 8080"
echo "   - Device: /dev/antsdr_dma"
echo "   - Pulse mode: 1 (enabled)"
echo "   - Logs: /tmp/dma_app.log"
echo ""
echo "🔧 Manual register monitoring commands:"
echo "   devmem 0x40400058    # S2MM Length (shows transfer size when active)"
echo "   devmem 0x40400034    # S2MM Status (bit 12 = transfer complete)"
echo "   devmem 0x40400048    # S2MM Destination Address"
echo ""
echo "⚠️  Note: The app is running in background. Kill with: kill $APP_PID"

# Keep monitoring for a short while to show any immediate activity
echo "Monitoring for 10 seconds to show any immediate DMA activity..."
for i in 1 2 3 4 5; do
    sleep 2
    echo -n "Monitor $i: "
    LENGTH=$(devmem 0x40400058 2>/dev/null)
    STATUS=$(devmem 0x40400034 2>/dev/null)
    echo "LENGTH=$LENGTH STATUS=$STATUS"
done

echo ""
echo "📋 Monitoring complete. App continues running in background."
echo "   Use 'kill $APP_PID' when done testing."
