#!/usr/bin/env python3
"""
ANTSDR Data Format Analysis Tool
Analyzes the captured frame data to determine correct endianness and format
"""

import struct
import numpy as np

def analyze_data_format():
    print("=== ANTSDR Data Format Analysis ===")
    
    # Sample value from the frame data
    sample_hex = "0x0000016f"
    sample_value = int(sample_hex, 16)
    
    print(f"Sample hex value: {sample_hex}")
    print(f"Decimal value: {sample_value}")
    print(f"Binary: {bin(sample_value)[2:].zfill(32)}")
    print()
    
    # Test different interpretations
    print("=== Different Interpretations ===")
    
    # 1. Single 32-bit value (current interpretation)
    print(f"1. Single 32-bit value: {sample_value}")
    
    # 2. Two 16-bit values (IQ data)
    i_component = (sample_value >> 16) & 0xFFFF
    q_component = sample_value & 0xFFFF
    print(f"2. As 16-bit IQ (big-endian): I={i_component}, Q={q_component}")
    
    # 3. Two 16-bit values (reverse order)
    i_component_le = sample_value & 0xFFFF  
    q_component_le = (sample_value >> 16) & 0xFFFF
    print(f"3. As 16-bit IQ (little-endian): I={i_component_le}, Q={q_component_le}")
    
    # 4. Signed interpretations
    if sample_value & 0x80000000:
        signed_32 = sample_value - (1 << 32)
    else:
        signed_32 = sample_value
    print(f"4. Signed 32-bit: {signed_32}")
    
    # 5. Check if it's actually 12-bit ADC data
    # AD9361 uses 12-bit ADC, often packed in different ways
    adc_12bit = sample_value & 0xFFF
    print(f"5. As 12-bit ADC value: {adc_12bit}")
    
    # 6. Little-endian byte interpretation
    bytes_data = struct.pack('>I', sample_value)  # big-endian pack
    le_value = struct.unpack('<I', bytes_data)[0]  # little-endian unpack
    print(f"6. Little-endian reinterpretation: 0x{le_value:08x} ({le_value})")
    
    print()
    print("=== Analysis ===")
    print(f"The value 0x0000016f = {sample_value} suggests:")
    print("- Upper 16 bits are 0 (likely I component = 0)")
    print("- Lower 16 bits are 367 (likely Q component = 367)")
    print("- This could indicate IQ data with I=0, Q=367")
    print("- Or it could be amplitude data = 367")
    print()
    print("For RF data, we expect:")
    print("- IQ samples should have both I and Q components varying")
    print("- If this is real RF data, both I and Q should be non-zero")
    print("- Constant I=0 suggests either:")
    print("  a) No RF signal (just noise/bias)")
    print("  b) Data format interpretation issue")
    print("  c) Single-channel amplitude data")

if __name__ == "__main__":
    analyze_data_format()
