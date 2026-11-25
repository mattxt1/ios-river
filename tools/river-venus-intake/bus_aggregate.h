/* Pure overflow-checked legacy node aggregation, exact stock arithmetic.
 * Not a whole route/clock/QoS provider. Only externally qualified LEG scheme.
 */
#ifndef RIVER_VENUS_BUS_AGGREGATE_H
#define RIVER_VENUS_BUS_AGGREGATE_H
#ifndef KERNEL
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#endif
struct vba_vote {uint64_t ab,ib;};
struct vba_result {uint64_t sum_ab,max_ib,clock_hz;};
/* msm_bus_div64 floors, except a positive sub-divisor input returns1. */
static inline uint64_t vba_div(uint64_t n,uint32_t d){return n&&n<d?1:n/d;}
static inline bool vba_aggregate(const struct vba_vote*v,size_t n,uint32_t util,uint32_t vrail,uint32_t ports,uint32_t width,struct vba_result*out)
{
 if(!out||(!v&&n)||!util||!vrail||!width||n>1024)return false;
 struct vba_result r={0};
 for(size_t i=0;i<n;i++){if(UINT64_MAX-r.sum_ab<v[i].ab)return false;r.sum_ab+=v[i].ab;if(v[i].ib>r.max_ib)r.max_ib=v[i].ib;}
 uint64_t ab=r.sum_ab,ib=r.max_ib;
 if(util!=100){if(ab>UINT64_MAX/util)return false;ab=vba_div(ab*util,100);}
 if(vrail!=100){if(ib>UINT64_MAX/100)return false;ib=vba_div(ib*100,vrail);}
 if(ports>1)ab=vba_div(ab,ports);
 r.clock_hz=vba_div(ab>ib?ab:ib,width);*out=r;return true;
}
#endif
