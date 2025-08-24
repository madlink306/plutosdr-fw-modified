#!/bin/sh

# Simple DMA Register Monitor for ANTSDR
# Works with basic shell (no bash required)

echo "=== ANTSDR DMA Register Monitor ==="
echo "Reading key DMA registers..."
echo ""

echo "S2MM (Stream-to-Memory) Registers:"
echo -n "S2MM_DMACR   [0x40400030] = "
devmem 0x40400030 2>/dev/null || echo "ERROR"

echo -n "S2MM_DMASR   [0x40400034] = "
devmem 0x40400034 2>/dev/null || echo "ERROR"

echo -n "S2MM_DA      [0x40400048] = "
devmem 0x40400048 2>/dev/null || echo "ERROR"

echo -n "S2MM_LENGTH  [0x40400058] = "
S2MM_LEN=$(devmem 0x40400058 2>/dev/null || echo "ERROR")
echo "$S2MM_LEN"

echo ""
echo "Status Analysis:"
if [ "$S2MM_LEN" != "ERROR" ] && [ "$S2MM_LEN" != "0x00000000" ]; then
    echo "✅ S2MM Length configured: $S2MM_LEN"
    echo "   Transfer size: $((S2MM_LEN)) bytes"
else
    echo "⚠️  S2MM Length: No transfer configured (0 or error)"
fi

S2MM_STATUS=$(devmem 0x40400034 2>/dev/null || echo "ERROR")
if [ "$S2MM_STATUS" != "ERROR" ]; then
    echo "📊 S2MM Status: $S2MM_STATUS"
    
    # Simple status check (bit operations in shell)
    case "$S2MM_STATUS" in
        "0x00000001")
            echo "   Status: DMA Halted (idle)"
            ;;
        "0x00000000")
            echo "   Status: DMA Running"
            ;;
        *1000*)
            echo "   Status: Transfer Complete (IOC interrupt)"
            ;;
        *)
            echo "   Status: Other ($S2MM_STATUS)"
            ;;
    esac
else
    echo "❌ Cannot read S2MM status"
fi

echo ""
echo "💡 Manual monitoring commands:"
echo "   devmem 0x40400058  # Read S2MM Length"
echo "   devmem 0x40400034  # Read S2MM Status"
echo "   devmem 0x40400048  # Read destination address"
