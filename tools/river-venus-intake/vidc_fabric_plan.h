/* Pure fixed PIL304MB/s route plan. No RPM, QoS, GDSC or transport operations. */
#ifndef RIVER_VENUS_VIDC_FABRIC_PLAN_H
#define RIVER_VENUS_VIDC_FABRIC_PLAN_H
#include "bus_aggregate.h"
/* Nodes: Venus63, SNOC_BIMC2 slave10046, master10045, EBI512.
 * Contexts0/1 correspond to ACTIVE/DUAL. Existing totals exclude this new client.
 */
struct vfp_existing {
 bool complete_shared_ownership,legacy_metadata_verified,inherited_floors_known;
 struct vba_vote node[4][2];
 uint64_t other_node_clock_hz[2][2]; /* Fabrics0 MMSS,1 BIMC. */
 uint32_t inherited_khz[2][2];
};
struct vfp_plan {uint32_t fabric_khz[2][2];uint64_t remote_ebi_ab[2];bool installed;};
static inline bool vfp_build(const struct vfp_existing*e,struct vfp_plan*out)
{
 if(!e||!out||!e->complete_shared_ownership||!e->legacy_metadata_verified||!e->inherited_floors_known)return false;
 struct vfp_plan p={0};
 for(unsigned ctx=0;ctx<2;ctx++){
  uint64_t hz[2]={e->other_node_clock_hz[0][ctx],e->other_node_clock_hz[1][ctx]};
  for(unsigned n=0;n<4;n++){
   struct vba_vote votes[2]={e->node[n][ctx],{0,304000000}};struct vba_result result;
   if(!vba_aggregate(votes,2,153,100,1,n<2?16:8,&result))return false;
   unsigned f=n<2?0:1;if(result.clock_hz>hz[f])hz[f]=result.clock_hz;
   if(n==3)p.remote_ebi_ab[ctx]=result.sum_ab;
  }
  for(unsigned f=0;f<2;f++){
   uint64_t khz=hz[f]/1000+(hz[f]%1000!=0);if(khz>UINT32_MAX)return false;
   p.fabric_khz[f][ctx]=khz>e->inherited_khz[f][ctx]?(uint32_t)khz:e->inherited_khz[f][ctx];
  }
 }
 *out=p;return true;
}
#endif
