#!/bin/bash
#
# ANTSDR Remote Control Script
# ===========================
#
# Simple bash script for controlling ANTSDR device remotely.
# Uses netcat (nc) to send UDP commands.
#
# Usage: ./antsdr_control.sh <board_ip> <command> [args...]
#

BOARD_IP=${1:-192.168.1.12}
CONTROL_PORT=12346
TIMEOUT=5

if [ $# -lt 2 ]; then
    echo "ANTSDR Remote Control Script"
    echo "Usage: $0 <board_ip> <command> [args...]"
    echo ""
    echo "Commands:"
    echo "  info                    - Get device information"
    echo "  status                  - Get current status"
    echo "  set_mode <0|1>          - Set operation mode"
    echo "  get_mode                - Get current mode"
    echo "  set_buffer <size>       - Set buffer size"
    echo "  set_dest <ip> <port>    - Set destination"
    echo "  start                   - Start streaming"
    echo "  stop                    - Stop streaming"
    echo "  stats                   - Get statistics" 
    echo "  reset                   - Reset and stop"
    echo ""
    echo "Examples:"
    echo "  $0 192.168.1.12 info"
    echo "  $0 192.168.1.12 set_mode 1"
    echo "  $0 192.168.1.12 start"
    echo "  $0 192.168.1.12 stats"
    exit 1
fi

shift  # Remove board_ip from arguments
COMMAND="$*"

echo "Sending command to $BOARD_IP:$CONTROL_PORT: $COMMAND"

# Send command and get response using netcat
if command -v nc >/dev/null 2>&1; then
    # Try GNU netcat first
    echo "$COMMAND" | timeout $TIMEOUT nc -u -w1 $BOARD_IP $CONTROL_PORT
elif command -v ncat >/dev/null 2>&1; then
    # Try ncat (nmap version)
    echo "$COMMAND" | timeout $TIMEOUT ncat -u --send-only $BOARD_IP $CONTROL_PORT
else
    echo "ERROR: netcat (nc) or ncat is required but not installed"
    echo "Please install netcat: sudo apt-get install netcat-openbsd"
    exit 1
fi

# Check if command was successful
if [ $? -eq 0 ]; then
    echo ""  # Add newline after response
else
    echo "ERROR: Failed to communicate with $BOARD_IP:$CONTROL_PORT"
    echo "Check if:"
    echo "  1. Board IP is correct"
    echo "  2. Board is running with remote control enabled"
    echo "  3. Network connectivity is working"
fi
