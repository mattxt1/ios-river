/* Isolated Venus qport8 BYPASS lease. No native adapter/entrypoint is installed.
 * Caller serializes all port/fabric users and holds qualified fabric clocks.
 */
#ifndef RIVER_VENUS_VIDC_NOC_PROVIDER_H
#define RIVER_VENUS_VIDC_NOC_PROVIDER_H
#ifndef KERNEL
#include <stdint.h>
#include <stdbool.h>
#endif
#define VNP_MODE_PA 0x0058f00cu
#define VNP_BIMC_BKE_PA 0x00418300u
enum vnp_result {VNP_REFUSED,VNP_BORROWED,VNP_APPLIED,VNP_RESTORED,VNP_READ_FAILED,
 VNP_SHARED_BIMC_OWNER_NEEDED,VNP_UNSUPPORTED_MODE,VNP_CHANGED_CLEAN,VNP_QUARANTINED};
enum vnp_write {VNP_WRITE_CONFIRMED,VNP_WRITE_UNKNOWN};
struct vnp_io {void*ctx;bool(*read)(void*,uint32_t,uint32_t*);enum vnp_write(*write_ordered)(void*,uint32_t,uint32_t);};
struct vnp_admission {bool exact_board_and_map,exclusive_venus_port,fabric_clocks_held,dma_quiesced,other_fabric_writers_serialized;};
struct vnp_state {bool acquired,release_consumed,poisoned,held,changed;uint32_t baseline_mode,baseline_bke;enum vnp_result acquire_result,release_result;};
static inline enum vnp_result vnp_poison(struct vnp_state*s,bool release)
{s->poisoned=true;if(release)s->release_result=VNP_QUARANTINED;else s->acquire_result=VNP_QUARANTINED;return VNP_QUARANTINED;}
static inline enum vnp_result vnp_acquire(struct vnp_state*s,struct vnp_io*io,struct vnp_admission a)
{
 if(!s||!io||!io->read||!io->write_ordered)return VNP_REFUSED;
 if(s->release_consumed)return VNP_REFUSED;
 if(s->acquired)return s->acquire_result; /* Immutable result, no new observation. */
 if(s->poisoned)return VNP_QUARANTINED;
 if(!a.exact_board_and_map||!a.exclusive_venus_port||!a.fabric_clocks_held||!a.dma_quiesced||!a.other_fabric_writers_serialized)return VNP_REFUSED;
 s->acquired=true;s->acquire_result=VNP_READ_FAILED;
 if(!io->read(io->ctx,VNP_MODE_PA,&s->baseline_mode)||!io->read(io->ctx,VNP_BIMC_BKE_PA,&s->baseline_bke))return s->acquire_result;
 if(s->baseline_bke&1){s->acquire_result=VNP_SHARED_BIMC_OWNER_NEEDED;return s->acquire_result;}
 /* Unknown/reserved MODE bits and limiter/regulator history are not guessed. */
 if((s->baseline_mode&~3u)||(s->baseline_mode!=0&&s->baseline_mode!=2)){s->acquire_result=VNP_UNSUPPORTED_MODE;return s->acquire_result;}
 uint32_t mode,bke;
 if(!io->read(io->ctx,VNP_MODE_PA,&mode)||!io->read(io->ctx,VNP_BIMC_BKE_PA,&bke))return s->acquire_result;
 if(mode!=s->baseline_mode||bke!=s->baseline_bke){s->acquire_result=VNP_CHANGED_CLEAN;return s->acquire_result;}
 if(mode==2){s->held=true;s->acquire_result=VNP_BORROWED;return s->acquire_result;}
 if(io->write_ordered(io->ctx,VNP_MODE_PA,2)!=VNP_WRITE_CONFIRMED)return vnp_poison(s,false);
 s->changed=true;
 if(!io->read(io->ctx,VNP_MODE_PA,&mode)||!io->read(io->ctx,VNP_BIMC_BKE_PA,&bke)||mode!=2||bke!=s->baseline_bke)return vnp_poison(s,false);
 s->held=true;s->acquire_result=VNP_APPLIED;return s->acquire_result;
}
static inline enum vnp_result vnp_release(struct vnp_state*s,struct vnp_io*io,bool dma_quiesced)
{
 if(!s||!io||!io->read||!io->write_ordered)return VNP_REFUSED;
 if(s->release_consumed)return s->release_result;
 if(s->poisoned)return VNP_QUARANTINED;
 if(!s->held||!dma_quiesced)return VNP_REFUSED;
 s->release_consumed=true;
 if(!s->changed){s->held=false;s->release_result=VNP_BORROWED;return s->release_result;}
 uint32_t mode,bke;
 if(!io->read(io->ctx,VNP_MODE_PA,&mode)||!io->read(io->ctx,VNP_BIMC_BKE_PA,&bke)||mode!=2||bke!=s->baseline_bke)return vnp_poison(s,true);
 if(io->write_ordered(io->ctx,VNP_MODE_PA,s->baseline_mode)!=VNP_WRITE_CONFIRMED)return vnp_poison(s,true);
 if(!io->read(io->ctx,VNP_MODE_PA,&mode)||!io->read(io->ctx,VNP_BIMC_BKE_PA,&bke)||mode!=s->baseline_mode||bke!=s->baseline_bke)return vnp_poison(s,true);
 s->held=false;s->release_result=VNP_RESTORED;return s->release_result;
}
static inline bool vnp_retain_dependencies(const struct vnp_state*s)
{return s&&(s->held||s->poisoned);}
#endif
