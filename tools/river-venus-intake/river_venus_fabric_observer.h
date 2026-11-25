/* Controller-only fixed read capture after river_venus_rpm_native.h.
 * No trigger sysctl, init, RPM/SCM request, clock/GDSC or register write.
 * Caller holds existing ri_rpm_lock across proof, maps, reads and publication.
 */
#ifndef RIVER_VENUS_FABRIC_OBSERVER_H
#define RIVER_VENUS_FABRIC_OBSERVER_H
enum ri_vfo_phase {RI_VFO_NOT_TRIGGERED,RI_VFO_GATED,RI_VFO_MAP_FAILED,RI_VFO_CHANGED,RI_VFO_COMPLETE,RI_VFO_BUSY};
struct ri_vfo_proof {unsigned mask,kind_mask,owner_state_valid;uint32_t khz[4];};
struct ri_vfo_record {enum ri_vfo_phase phase;unsigned gate_reason,maps,reads;struct ri_vfo_proof proof;uint32_t mode[2],bke[2];};
static int ri_vfo_state,ri_vfo_error;
static struct ri_vfo_record ri_vfo_record;
static char ri_vfo_result[512];
static char ri_vfo_not_triggered[]="protocol=1 phase=not_triggered result_cached=0";
/* Sufficient fixed-PIL phase admission, not a silicon minimum for config MMIO.
 * Types/IDs/keys are fixed in the existing native owner; no new vote is issued.
 */
static inline struct ri_vfo_proof
ri_vfo_floor_proof_locked(const struct ri_venus_rpm_native*p)
{
 lck_mtx_assert(&ri_rpm_lock,LCK_MTX_ASSERT_OWNED);
 struct ri_vfo_proof proof={0};
 if(!p||!p->registered||!p->owners_qualified||!p->baselines_qualified||p->failed||p->poisoned||!ri_rpm_channel.ready||ri_rpm_channel.boot_votes!=3||ri_rpm_channel.next_id<2)return proof;
 proof.owner_state_valid=1;
 static const unsigned targets[2]={RI_VRPM_SYSMMNOC,RI_VRPM_BIMC};
 static const uint32_t minimum[2]={19000,38000};
 for(unsigned f=0;f<2;f++)for(unsigned ctx=0;ctx<2;ctx++){
  unsigned i=f*2+ctx,t=targets[f];const struct ri_venus_rpm_record*r=&p->record[t][ctx][RI_VRPM_ACQUIRE];
  if(!p->held[t][ctx]||!r->consumed||p->record[t][ctx][RI_VRPM_RELEASE].consumed||r->requested<minimum[f]||r->requested>0xffffffffULL)continue;
  unsigned kind=0;
  if(r->result==RI_VRPM_ACK&&r->transport==RI_RPM_REPLY_ACK&&r->request_id>=2&&r->request_id<ri_rpm_channel.next_id)kind=1;
  if(r->result==RI_VRPM_BORROWED&&r->requested==p->baseline[t][ctx]&&p->baseline[t][ctx]>=minimum[f])kind=2;
  if(kind){proof.mask|=1u<<i;proof.kind_mask|=kind<<(i*2);proof.khz[i]=(uint32_t)r->requested;}
 }
 return proof;
}
static inline int
ri_venus_fabric_capture_locked(const struct ri_venus_rpm_native*p)
{
 lck_mtx_assert(&ri_rpm_lock,LCK_MTX_ASSERT_OWNED);
 int state=__atomic_load_n(&ri_vfo_state,__ATOMIC_ACQUIRE);
 if(state==2)return ri_vfo_record.phase;
 if(state==1)return RI_VFO_BUSY;
 int expected=0;if(!__atomic_compare_exchange_n(&ri_vfo_state,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return expected==2?ri_vfo_record.phase:RI_VFO_BUSY;
 struct ri_vfo_record*r=&ri_vfo_record;r->phase=RI_VFO_GATED;r->proof=ri_vfo_floor_proof_locked(p);
 if(r->proof.mask!=15){r->gate_reason=r->proof.owner_state_valid?2:1;goto publish;}
 r->phase=RI_VFO_MAP_FAILED;
 r->maps++;vm_offset_t mode=ri_map(0x0058f00c);if(!mode)goto publish;
 r->maps++;vm_offset_t bke=ri_map(0x00418300);if(!bke)goto publish;
 for(unsigned i=0;i<2;i++){r->reads++;r->mode[i]=ri_rd(mode,0);r->reads++;r->bke[i]=ri_rd(bke,0);}
 r->phase=r->mode[0]==r->mode[1]&&r->bke[0]==r->bke[1]?RI_VFO_COMPLETE:RI_VFO_CHANGED;
publish:;
 int n=snprintf(ri_vfo_result,sizeof(ri_vfo_result),
  "protocol=1 phase=%u gate_reason=%u owner_state_valid=%u floor_mask=%#x floor_kind_mask=%#x sys_active_khz=%u sys_dual_khz=%u bimc_active_khz=%u bimc_dual_khz=%u mode0=%#x bke0=%#x mode1=%#x bke1=%#x map_calls=%u read_calls=%u inherited_compatible=%u port_ownership_verified=0 resource_changes=0 result_cached=1",
  (unsigned)r->phase,r->gate_reason,r->proof.owner_state_valid,r->proof.mask,r->proof.kind_mask,r->proof.khz[0],r->proof.khz[1],r->proof.khz[2],r->proof.khz[3],r->mode[0],r->bke[0],r->mode[1],r->bke[1],r->maps,r->reads,
  r->phase==RI_VFO_COMPLETE&&r->mode[0]==2&&!(r->bke[0]&1));
 ri_vfo_error=n<0||(unsigned)n>=sizeof(ri_vfo_result)?EOVERFLOW:0;
 __atomic_store_n(&ri_vfo_state,2,__ATOMIC_RELEASE);return r->phase;
}
/* Cache readback only: reading this sysctl never triggers capture or hardware. */
static int river_venus_fabric_observer_sysctl SYSCTL_HANDLER_ARGS
{
 if(req->newptr||!kauth_cred_issuser(kauth_cred_get()))return EPERM;
 if(!req->oldptr||req->oldlen<512)return EINVAL;
 int state=__atomic_load_n(&ri_vfo_state,__ATOMIC_ACQUIRE);
 if(state==1)return EBUSY;
 if(state==0)return sysctl_handle_string(oidp,ri_vfo_not_triggered,0,req);
 return ri_vfo_error?ri_vfo_error:sysctl_handle_string(oidp,ri_vfo_result,0,req);
}
SYSCTL_PROC(_debug,OID_AUTO,river_venus_fabric_observer,CTLTYPE_STRING|CTLFLAG_RD|CTLFLAG_LOCKED,NULL,0,
 river_venus_fabric_observer_sysctl,"A","Cached admitted fixed VIDC MODE/BIMC BKE observation");
#endif
