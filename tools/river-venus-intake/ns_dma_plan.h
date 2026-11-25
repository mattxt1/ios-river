/* Pure constrained NS data-buffer plan; does not allocate/install/map anything.
 * Only the source-proven first VIDC pool pair is used:79000000 +28000000.
 */
#ifndef RIVER_VENUS_NS_DMA_PLAN_H
#define RIVER_VENUS_NS_DMA_PLAN_H
#include "ns_stream_select.h"
struct vnd_contract {
 bool context_owned,ns_aarch64_s1_4k_39_qualified,cache_tlb_contract;
 bool dma_quiesced,iova_allocator_exclusive,backing_pages_owned,pte_attributes_qualified;
 uint32_t id2;unsigned pa_bits;
};
struct vnd_request {uint64_t iova,pa,bytes,backing_start,backing_bytes;bool writable,cacheable,privileged;};
struct vnd_plan {uint64_t iova,pa,bytes,pages,leaf_attributes;uint32_t cb;bool installed;};
static inline bool vnd_make_plan(struct vns_result candidate,struct vnd_contract c,struct vnd_request q,struct vnd_plan*out)
{
 if(!out||candidate.status!=VNS_CANDIDATE||candidate.cb>=128||!candidate.selected_count||!c.context_owned||!c.ns_aarch64_s1_4k_39_qualified||
  !c.cache_tlb_contract||!c.dma_quiesced||!c.iova_allocator_exclusive||!c.backing_pages_owned||!c.pte_attributes_qualified||
  !(c.id2&(1u<<12))||c.pa_bits<32||c.pa_bits>48)return false;
 if(!q.bytes||((q.iova|q.pa|q.bytes|q.backing_start|q.backing_bytes)&4095)||!q.backing_bytes)return false;
 if(q.iova<0x79000000ULL||q.iova>=0xa1000000ULL||q.bytes>0xa1000000ULL-q.iova)return false;
 uint64_t limit=1ULL<<c.pa_bits;
 if(q.pa>=limit||q.bytes>limit-q.pa||q.backing_start>=limit||q.backing_bytes>limit-q.backing_start||q.pa<q.backing_start||q.bytes>q.backing_bytes||q.pa-q.backing_start>q.backing_bytes-q.bytes)return false;
 /* Exact stock S1 leaf policy encoding: explicit AP/cache inputs, nG, NOEXEC,
  * PAGE, AF and outer-shareable. No ARM_NS/upstream/device attributes guessed.
  */
 uint64_t ap=q.writable?(q.privileged?0:1):(q.privileged?2:3);
 uint64_t attributes=(1ULL<<11)|(3ULL<<53)|(ap<<6)|(q.cacheable?4:0)|3|(1ULL<<10)|(2ULL<<8);
 *out=(struct vnd_plan){q.iova,q.pa,q.bytes,q.bytes>>12,attributes,candidate.cb,false};return true;
}
static inline bool vnd_leaf(const struct vnd_plan*p,uint64_t page,uint64_t*out)
{
 if(!p||!out||page>=p->pages||p->installed)return false;
 *out=(p->pa+(page<<12))|p->leaf_attributes;return true;
}
#endif
