/* Pure HFI3xx ring bounds planner. No DMA access/publication, MMIO or firmware. */
#ifndef RIVER_VENUS_RING_PLAN_H
#define RIVER_VENUS_RING_PLAN_H
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
enum vr_result { VR_OK, VR_EMPTY, VR_NO_SPACE, VR_BAD_INDEX, VR_BAD_PACKET, VR_BAD_BUFFER };
struct vr_plan {
 uint32_t first_offset, first_bytes, second_bytes, next_index, packet_bytes;
};
/* Validate the first-word location BEFORE a caller inspects packet length.
 * This returns offsets only. No memory is accessed or firmware index advanced. */
static inline enum vr_result
vr_ring_peek(uint32_t ring_words, size_t ring_bytes, uint32_t read_index,
 uint32_t write_index, uint32_t *byte_offset, uint32_t *available_bytes)
{
 if (!byte_offset || !available_bytes) return VR_BAD_BUFFER;
 if (ring_words<2 || ring_words>UINT32_MAX/4 ||
     (uint64_t)ring_words*4>ring_bytes || read_index>=ring_words || write_index>=ring_words)
  return VR_BAD_INDEX;
 uint32_t used=write_index>=read_index ? write_index-read_index : ring_words-(read_index-write_index);
 if (!used) return VR_EMPTY;
 *byte_offset=read_index*4;
 *available_bytes=used*4;
 return VR_OK;
}
/* Header/index values must be copied under the future transport's ownership
 * and acquire/coherency contract. This planner cannot supply that contract.
 * ring_bytes is the actual mapped allocation extent, not a firmware claim.
 * buffer_bytes is the source extent for writes or destination extent for reads.
 * Packet length is its little-endian first u32, in BYTES; indexes are WORDS.
 * An unsuccessful plan leaves the caller's output untouched. */
static inline enum vr_result
vr_ring_plan(bool writing, uint32_t ring_words, size_t ring_bytes,
 uint32_t read_index, uint32_t write_index, uint32_t packet_bytes,
 size_t buffer_bytes, uint32_t packet_cap_bytes, struct vr_plan *out)
{
 if (!out) return VR_BAD_BUFFER;
 if (ring_words<2 || ring_words>UINT32_MAX/4 ||
     (uint64_t)ring_words*4>ring_bytes || read_index>=ring_words || write_index>=ring_words)
  return VR_BAD_INDEX;
 if (!packet_bytes || (packet_bytes&3) || packet_bytes>packet_cap_bytes ||
     packet_bytes/4>=ring_words) return VR_BAD_PACKET;
 if (packet_bytes>buffer_bytes) return VR_BAD_BUFFER;
 uint32_t used=write_index>=read_index ? write_index-read_index : ring_words-(read_index-write_index);
 uint32_t words=packet_bytes/4;
 if (writing) {if (words>ring_words-used-1) return VR_NO_SPACE;}
 else {if (!used) return VR_EMPTY;if (words>used) return VR_BAD_PACKET;}
 uint32_t index=writing ? write_index : read_index;
 uint32_t first=ring_words-index;
 if (first>words) first=words;
 uint32_t next=words>=ring_words-index ? words-(ring_words-index) : index+words;
 struct vr_plan plan={index*4,first*4,(words-first)*4,next,packet_bytes};
 *out=plan;
 return VR_OK;
}
#endif
