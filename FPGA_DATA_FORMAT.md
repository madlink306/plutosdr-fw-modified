/* FPGA Data Format Analysis
 * ========================
 * 
 * Based on user observations:
 * 
 * Long Pulse Mode (pulse_mode = 1):
 * - Header: 0xFFFFFFFE (1 word = 4 bytes)
 * - Payload: 400 words = 1600 bytes  
 * - Frame Counter: 1 word = 4 bytes
 * - Footer: 0xFFFFFFFF (1 word = 4 bytes)
 * - Total: 403 words = 1612 bytes
 * 
 * Short Pulse Mode (pulse_mode = 0):
 * - Header: 0xFFFFFFFE (1 word = 4 bytes)
 * - Payload: 50 words = 200 bytes
 * - Frame Counter: 1 word = 4 bytes
 * - Footer: 0xFFFFFFFF (1 word = 4 bytes)  
 * - Total: 53 words = 212 bytes
 * 
 * Endianness Note:
 * - FPGA sends 0xFFFFFFFE but appears as 0xfeffffff in little-endian
 * - FPGA sends 0xFFFFFFFF but appears as 0xffffffff in little-endian
 * 
 * Current Problem:
 * - Driver configured for fixed 512 words (2048 bytes)
 * - But FPGA actually sends 403 words (long) or 53 words (short)
 * - Need to detect actual FPGA frame boundaries
 * - Extract payload and apply our packet protocol
 */
