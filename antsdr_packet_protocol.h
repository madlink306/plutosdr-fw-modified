/**
 * ANTSDR Packet Protocol Header Definition
 * =======================================
 * 
 * This header is prepended to all UDP data packets to enable:
 * - Packet identification and validation
 * - Sequence tracking and reordering  
 * - Fragmentation handling
 * - Data integrity checking
 * - Frame boundary detection
 */

#ifndef ANTSDR_PACKET_PROTOCOL_H
#define ANTSDR_PACKET_PROTOCOL_H

#include <stdint.h>

/* Protocol version and constants */
#define ANTSDR_PROTOCOL_VERSION     1
#define ANTSDR_PACKET_START_MARKER  0xABCD1234
#define ANTSDR_PACKET_END_MARKER    0x5678DCBA
#define ANTSDR_MAX_PAYLOAD_SIZE     1360  /* 1400 - header size */

/* Packet header structure (40 bytes total) */
struct antsdr_packet_header {
    uint32_t start_marker;      /* 0xABCD1234 - packet start identifier */
    uint32_t sequence_number;   /* Incremental packet sequence */
    uint32_t total_length;      /* Total length including header */
    uint32_t payload_length;    /* Data payload length only */
    uint32_t frame_id;          /* DMA frame identifier */
    uint32_t fragment_offset;   /* Offset within original DMA frame */
    uint32_t fragment_count;    /* Total fragments for this frame */
    uint32_t fragment_index;    /* Current fragment index (0-based) */
    uint32_t checksum;          /* CRC32 of payload data */
    uint32_t end_marker;        /* 0x5678DCBA - header end identifier */
} __attribute__((packed));

/* Packet validation flags */
#define ANTSDR_PACKET_FLAG_COMPLETE    0x01  /* Single complete frame */
#define ANTSDR_PACKET_FLAG_FIRST       0x02  /* First fragment */
#define ANTSDR_PACKET_FLAG_LAST        0x04  /* Last fragment */
#define ANTSDR_PACKET_FLAG_MIDDLE      0x08  /* Middle fragment */

/* Helper macros */
#define ANTSDR_PACKET_HEADER_SIZE   sizeof(struct antsdr_packet_header)
#define ANTSDR_MAX_PACKET_SIZE      (ANTSDR_PACKET_HEADER_SIZE + ANTSDR_MAX_PAYLOAD_SIZE)

/* CRC32 calculation for packet validation */
uint32_t antsdr_calculate_crc32(const uint8_t *data, size_t length);

/* Packet validation functions */
int antsdr_validate_packet_header(const struct antsdr_packet_header *header);
int antsdr_is_packet_complete(const struct antsdr_packet_header *header);

#endif /* ANTSDR_PACKET_PROTOCOL_H */
