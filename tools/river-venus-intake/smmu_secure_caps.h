/* Fixed INFO availability only: no restore/configuration operation is defined. */
#ifndef RIVER_VENUS_SMMU_SECURE_CAPS_H
#define RIVER_VENUS_SMMU_SECURE_CAPS_H
#ifndef KERNEL
#include <stdint.h>
#include <stdbool.h>
#endif
enum vsc_class {VSC_NOT_CALLED,VSC_AVAILABLE,VSC_UNAVAILABLE,VSC_RETURNED_ERROR,VSC_UNRECOGNIZED,VSC_UNKNOWN};
struct vsc_record {bool called;int64_t status;uint64_t result;enum vsc_class classification;};
struct vsc_caps {struct vsc_record record[2];};
static inline uint32_t vsc_query_target(unsigned which)
{return which==0?0x02000c02u:which==1?0x02001501u:0;}
static inline bool vsc_accept(struct vsc_caps*c,unsigned which,int64_t status,uint64_t result)
{
 if(!c||which>=2||c->record[which].called||(which==1&&(!c->record[0].called||c->record[0].classification==VSC_UNKNOWN)))return false;
 struct vsc_record*r=&c->record[which];r->called=true;r->status=status;r->result=result;
 r->classification=status==-1?VSC_UNKNOWN:status?VSC_RETURNED_ERROR:(uint32_t)result==1?VSC_AVAILABLE:(uint32_t)result==0?VSC_UNAVAILABLE:VSC_UNRECOGNIZED;return true;
}
#endif
