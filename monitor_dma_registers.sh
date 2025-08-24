#!/bin/bash

# ANTSDR DMA Register Monitor
# Reads AXI DMA registers to monitor transfer status

# DMA Base Address
DMA_BASE="0x40400000"

# S2MM Channel registers (base + 0x30)
S2MM_DMACR="0x40400030"     # DMA Control Register
S2MM_DMASR="0x40400034"     # DMA Status Register  
S2MM_CURDESC="0x40400038"   # Current Descriptor Pointer
S2MM_TAILDESC="0x40400040"  # Tail Descriptor Pointer
S2MM_DA="0x40400048"        # Destination Address
S2MM_LENGTH="0x40400058"    # Transfer Length

# MM2S Channel registers (base + 0x00)
MM2S_DMACR="0x40400000"     # DMA Control Register
MM2S_DMASR="0x40400004"     # DMA Status Register
MM2S_CURDESC="0x40400008"   # Current Descriptor Pointer
MM2S_TAILDESC="0x40400010"  # Tail Descriptor Pointer
MM2S_SA="0x40400018"        # Source Address
MM2S_LENGTH="0x40400028"    # Transfer Length

echo "=== ANTSDR AXI DMA Register Monitor ==="
echo "DMA Base Address: $DMA_BASE"
echo "Date: $(date)"
echo ""

# Function to read register via devmem
read_reg() {
    local addr=$1
    local name=$2
    local value=$(devmem $addr 2>/dev/null || echo "ERROR")
    printf "%-20s [%s] = %s\n" "$name" "$addr" "$value"
}

echo "📡 S2MM (Stream-to-Memory) Channel Registers:"
read_reg $S2MM_DMACR "S2MM_DMACR"
read_reg $S2MM_DMASR "S2MM_DMASR"
read_reg $S2MM_CURDESC "S2MM_CURDESC"
read_reg $S2MM_TAILDESC "S2MM_TAILDESC"
read_reg $S2MM_DA "S2MM_DA"
read_reg $S2MM_LENGTH "S2MM_LENGTH"

echo ""
echo "📤 MM2S (Memory-to-Stream) Channel Registers:"
read_reg $MM2S_DMACR "MM2S_DMACR"
read_reg $MM2S_DMASR "MM2S_DMASR"
read_reg $MM2S_CURDESC "MM2S_CURDESC"
read_reg $MM2S_TAILDESC "MM2S_TAILDESC"
read_reg $MM2S_SA "MM2S_SA"
read_reg $MM2S_LENGTH "MM2S_LENGTH"

echo ""
echo "🔍 Status Analysis:"

# Parse S2MM status
S2MM_STATUS=$(devmem $S2MM_DMASR 2>/dev/null || echo "0x00000000")
S2MM_LENGTH_VAL=$(devmem $S2MM_LENGTH 2>/dev/null || echo "0x00000000")

if [ "$S2MM_STATUS" != "ERROR" ] && [ "$S2MM_STATUS" != "0x00000000" ]; then
    echo "S2MM Status: $S2MM_STATUS"
    
    # Decode status bits
    status_int=$((S2MM_STATUS))
    
    if [ $((status_int & 0x1)) -eq 1 ]; then
        echo "  ✅ Halted bit (0) = 1 (DMA halted)"
    else
        echo "  🔄 Halted bit (0) = 0 (DMA running)"
    fi
    
    if [ $((status_int & 0x2)) -eq 2 ]; then
        echo "  ✅ Idle bit (1) = 1 (DMA idle)"
    else
        echo "  🔄 Idle bit (1) = 0 (DMA busy)"
    fi
    
    if [ $((status_int & 0x1000)) -eq 4096 ]; then
        echo "  ✅ IOC_Irq bit (12) = 1 (Transfer complete)"
    else
        echo "  ⏳ IOC_Irq bit (12) = 0 (Transfer ongoing/not started)"
    fi
    
    if [ $((status_int & 0x2000)) -eq 8192 ]; then
        echo "  ⚠️  Dly_Irq bit (13) = 1 (Delay interrupt)"
    fi
    
    if [ $((status_int & 0x4000)) -eq 16384 ]; then
        echo "  ❌ Err_Irq bit (14) = 1 (Error occurred)"
    fi
else
    echo "S2MM Status: Not available or zero"
fi

if [ "$S2MM_LENGTH_VAL" != "ERROR" ] && [ "$S2MM_LENGTH_VAL" != "0x00000000" ]; then
    echo "S2MM Length: $S2MM_LENGTH_VAL ($((S2MM_LENGTH_VAL)) bytes)"
    
    if [ $((S2MM_LENGTH_VAL)) -gt 0 ]; then
        echo "  ✅ Transfer configured for $((S2MM_LENGTH_VAL)) bytes"
    else
        echo "  ⚠️  No transfer configured"
    fi
else
    echo "S2MM Length: Not set or not available"
fi

echo ""
echo "💡 Usage Tips:"
echo "  - S2MM_LENGTH shows the requested transfer size"
echo "  - S2MM_DMASR bit 12 (IOC_Irq) indicates transfer completion"
echo "  - S2MM_DA shows the destination buffer address"
echo "  - Run this script before/during/after DMA operations to monitor progress"
echo ""
echo "🔧 Monitor transfer in real-time:"
echo "  watch -n 0.5 'devmem $S2MM_LENGTH && devmem $S2MM_DMASR'"
