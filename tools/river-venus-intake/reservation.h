/* Proposed boot-lifetime exclusion; not authority to map/write this RAM. */
#ifndef RIVER_VENUS_RESERVATION_H
#define RIVER_VENUS_RESERVATION_H
#include <stdint.h>
#include <stdbool.h>
#define RV_VENUS_BASE UINT64_C(0x80000000)
#define RV_VENUS_SIZE UINT64_C(0x00800000)
#define RV_VENUS_END (RV_VENUS_BASE+RV_VENUS_SIZE)
static inline bool rv_overlap(uint64_t a,uint64_t bytes,uint64_t lo,uint64_t hi)
{ return bytes && a<hi && (a>=lo || bytes>lo-a); }
/* No overflow, known firmware hole or new Venus exclusion may be a payload
 * destination. Memory descriptors still describe the full XNU RAM window. */
static inline bool rv_payload_range(uint64_t start,uint64_t bytes)
{
 if (!bytes || start<UINT64_C(0x18000000) || start>=UINT64_C(0x100000000) ||
     bytes>UINT64_C(0x100000000)-start) return false;
 return !rv_overlap(start,bytes,RV_VENUS_BASE,RV_VENUS_END) &&
        !rv_overlap(start,bytes,UINT64_C(0x81800000),UINT64_C(0x91400000)) &&
        !rv_overlap(start,bytes,UINT64_C(0xeefa0000),UINT64_C(0xef0c0000));
}
#endif
