/* Passive ordinary-AP quiescence evidence for the exact no-start profile.
 * This result is NOT an exclusive-port/DMA-drain authority capability.
 * It must not be cast into ri_vnm_authority.exclusive_quiescent_locked.
 */
#ifndef RIVER_VENUS_AP_QUIESCENCE_H
#define RIVER_VENUS_AP_QUIESCENCE_H
#ifndef KERNEL
#include <stdint.h>
#include <stdbool.h>
#endif
#define RVQ_PARENT_PA 0x0184c018u
#define RVQ_CORE0_PA 0x0184c028u
#define RVQ_INHERITED_GDSCR 0x00222001u
#define RVQ_PWR_ON (1u<<31)
#define RVQ_HW_CONTROL (1u<<1)
#define RVQ_SW_OVERRIDE (1u<<2)
#define RVQ_SW_COLLAPSE 1u
struct rvq_profile {
 bool exact_reviewed_image;
 bool current_adsp_lock_owned,current_rpm_lock_owned;
 /* A source/profile assertion, not a conclusion from these registers. */
 bool no_enabled_ap_venus_start_route;
};
struct rvq_io {void*context;bool(*read_fixed_gcc)(void*,uint32_t,uint32_t*);};
enum rvq_result {RVQ_UNAVAILABLE,RVQ_READ_FAILED,RVQ_CHANGED,RVQ_NOT_INHERITED_OFF,RVQ_ORDINARY_AP_QUIET};
struct rvq_observation {
 enum rvq_result result;unsigned reads;
 uint32_t parent_first,core_first,core_last,parent_last;
 bool ordinary_ap_quiet;
 /* Always false: this observer cannot prove either stronger property. */
 bool inherited_transactions_drained,exclusive_against_secure_agents;
};
static inline bool rvq_software_off(uint32_t value)
{
 return (value&(RVQ_PWR_ON|RVQ_HW_CONTROL|RVQ_SW_OVERRIDE|RVQ_SW_COLLAPSE))==RVQ_SW_COLLAPSE;
}
static inline struct rvq_observation rvq_observe(struct rvq_profile p,const struct rvq_io*io)
{
 struct rvq_observation r={0};
 if(!p.exact_reviewed_image||!p.current_adsp_lock_owned||!p.current_rpm_lock_owned||
  !p.no_enabled_ap_venus_start_route||!io||!io->read_fixed_gcc)return r;
 const uint32_t addresses[4]={RVQ_PARENT_PA,RVQ_CORE0_PA,RVQ_CORE0_PA,RVQ_PARENT_PA};
 uint32_t*words[4]={&r.parent_first,&r.core_first,&r.core_last,&r.parent_last};
 r.result=RVQ_READ_FAILED;
 for(unsigned i=0;i<4;i++){r.reads++;if(!io->read_fixed_gcc(io->context,addresses[i],words[i]))return r;}
 r.result=RVQ_CHANGED;
 if(r.parent_first!=r.parent_last||r.core_first!=r.core_last)return r;
 r.result=RVQ_NOT_INHERITED_OFF;
 if(!rvq_software_off(r.parent_first)||!rvq_software_off(r.core_first)||
  r.parent_first!=RVQ_INHERITED_GDSCR||r.core_first!=RVQ_INHERITED_GDSCR)return r;
 r.result=RVQ_ORDINARY_AP_QUIET;r.ordinary_ap_quiet=true;return r;
}
#endif
