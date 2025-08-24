#!/usr/bin/env python3
"""
Debug script to analyze ANTSDR frame data and simulate driver logic
"""

def analyze_frame_from_hex_dump(filepath):
    print(f"Analyzing frame data from {filepath}")
    
    # Read the file and extract hex values
    with open(filepath, 'r') as f:
        content = f.read()
    
    # Parse hex dump to extract 32-bit words
    words = []
    lines = content.split('\n')
    
    for line in lines:
        if line.startswith('0') and ': 0x' in line:
            # Extract hex values from lines like "0000: 0xfffffffe 0x00000001 ..."
            hex_part = line.split(': ')[1]
            hex_values = hex_part.split()
            for hex_val in hex_values:
                if hex_val.startswith('0x'):
                    words.append(int(hex_val, 16))
    
    if not words:
        print("No hex data found in file")
        return
    
    print(f"Total words parsed: {len(words)}")
    
    # Look for headers and footers
    FPGA_HEADER_MARKER_1 = 0xFEFFFFFF  # little-endian
    FPGA_HEADER_MARKER_2 = 0xFFFFFFFE  # direct
    FPGA_FOOTER_MARKER = 0xFFFFFFFF
    
    header_positions = []
    footer_positions = []
    
    for i, word in enumerate(words):
        if word == FPGA_HEADER_MARKER_1 or word == FPGA_HEADER_MARKER_2:
            header_positions.append(i)
            print(f"Header found at word {i}: 0x{word:08x}")
        elif word == FPGA_FOOTER_MARKER:
            footer_positions.append(i)
            print(f"Footer found at word {i}: 0x{word:08x}")
    
    # Analyze frame structure
    for header_pos in header_positions:
        print(f"\nAnalyzing frame starting at word {header_pos}:")
        
        # Look for the next footer after this header
        next_footer = None
        for footer_pos in footer_positions:
            if footer_pos > header_pos:
                next_footer = footer_pos
                break
        
        if next_footer is not None:
            frame_length = next_footer - header_pos + 1
            print(f"  Frame length: {frame_length} words ({frame_length * 4} bytes)")
            print(f"  Header at: {header_pos}, Footer at: {next_footer}")
            
            if frame_length == 403:
                print("  ✓ Valid long pulse frame (403 words)")
                # Check frame counter (should be at position next_footer - 1)
                if next_footer > 0:
                    frame_counter_pos = next_footer - 1
                    frame_counter = words[frame_counter_pos]
                    print(f"  Frame counter at word {frame_counter_pos}: 0x{frame_counter:08x}")
                    
                    # Extract payload (words 1 to 400 after header)
                    payload_start = header_pos + 1
                    payload_end = payload_start + 400
                    if payload_end <= len(words):
                        payload_words = words[payload_start:payload_end]
                        print(f"  Payload: {len(payload_words)} words")
                        print(f"  First few payload words: {[f'0x{w:08x}' for w in payload_words[:5]]}")
                        print(f"  Last few payload words: {[f'0x{w:08x}' for w in payload_words[-5:]]}")
                    
            elif frame_length == 53:
                print("  ✓ Valid short pulse frame (53 words)")
            else:
                print(f"  ⚠ Unexpected frame length: {frame_length} words")
        else:
            print("  ❌ No footer found after this header")

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        analyze_frame_from_hex_dump(sys.argv[1])
    else:
        # Default to the pulse1 debug file
        analyze_frame_from_hex_dump("/home/madlink306/Desktop/antsdr_e200/antsdr-fw-patch/plutosdr-fw/Frame_debug/antsdr_frames_000_pulse1.txt")
