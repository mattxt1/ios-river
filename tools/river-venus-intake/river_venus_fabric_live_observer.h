/* Include after the exact VenusFabricHoldXNU.h and its retained hold types.
 * Controller-only: caller holds ri_rpm_lock and the current awake GCC aperture
 * access lease. No registration triggers capture. No request or write here.
 */
#ifndef RIVER_VENUS_FABRIC_LIVE_OBSERVER_H
#define RIVER_VENUS_FABRIC_LIVE_OBSERVER_H
struct ri_vfl_gcc {uint32_t sys[3],bimc[3];}; /* CMD, CFG, CBCR */
enum ri_vfl_phase {RI_VFL_NOT_TRIGGERED,RI_VFL_GRANT_GATED,RI_VFL_GCC_MAP_FAILED,
 RI_VFL_GCC_NOT_READY,RI_VFL_FABRIC_MAP_FAILED,RI_VFL_GRANT_LOST,RI_VFL_CHANGED,RI_VFL_COMPLETE,RI_VFL_BUSY};
struct ri_vfl_record {enum ri_vfl_phase phase;unsigned maps,gcc_reads,fabric_reads,grant_checks;struct ri_vfl_gcc before,after;uint32_t mode[2],bke[2];};
static int ri_vfl_state,ri_vfl_error;
static struct ri_vfl_record ri_vfl_record;
static char ri_vfl_result[512];
static char ri_vfl_initial[]="protocol=1 phase=not_triggered result_cached=0";
/* These are observed controls/status, never inferred Hz or target-rate proof. */
static bool ri_vfl_gcc_on(const struct ri_vfl_gcc*s)
{
 for(unsigned i=0;i<2;i++){
  const uint32_t*v=i?s->bimc:s->sys;unsigned status=v[2]>>28;
  unsigned mux=(v[1]>>8)&7u;
  if((v[0]&0x800000f1u)||(v[1]&0x3000u)||!(v[2]&1u)||(status!=0&&status!=2))return false;
  if(i?!(0x1bu&(1u<<mux)):mux>3)return false;
 }
 return true;
}
static bool ri_vfl_same_gcc(const struct ri_vfl_gcc*a,const struct ri_vfl_gcc*b)
{
 for(unsigned i=0;i<3;i++)if(a->sys[i]!=b->sys[i]||a->bimc[i]!=b->bimc[i])return false;
 return true;
}
static bool ri_vfl_grant_locked(const struct RiverFabricHold*h,struct ri_venus_fabric_hold_port*p)
{
 lck_mtx_assert(&ri_rpm_lock,LCK_MTX_ASSERT_OWNED);
 if(!h||h->phase!=RiverFabricRetained||h->attempted!=4)return false;
 uint32_t previous=1;
 for(unsigned i=0;i<4;i++){
  if(h->replies[i].result!=RiverFabricRateAcked||h->replies[i].id<=previous||h->replies[i].id>=ri_rpm_channel.next_id)return false;
  previous=h->replies[i].id;
 }
 return ri_venus_fabric_hold_qualified(p);
}
static void ri_vfl_read_gcc(vm_offset_t sys,vm_offset_t bimc,struct ri_vfl_gcc*out)
{
 out->sys[0]=ri_rd(sys,0);out->sys[1]=ri_rd(sys,4);out->sys[2]=ri_rd(sys,8);
 out->bimc[0]=ri_rd(bimc,0);out->bimc[1]=ri_rd(bimc,4);out->bimc[2]=ri_rd(bimc,16);
 ri_vfl_record.gcc_reads+=6;
}
static inline int ri_venus_fabric_live_capture_locked(const struct RiverFabricHold*h,struct ri_venus_fabric_hold_port*p)
{
 lck_mtx_assert(&ri_rpm_lock,LCK_MTX_ASSERT_OWNED);
 int state=__atomic_load_n(&ri_vfl_state,__ATOMIC_ACQUIRE);
 if(state==2)return ri_vfl_record.phase;
 if(state==1)return RI_VFL_BUSY;
 int expected=0;if(!__atomic_compare_exchange_n(&ri_vfl_state,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return expected==2?ri_vfl_record.phase:RI_VFL_BUSY;
 struct ri_vfl_record*r=&ri_vfl_record;r->phase=RI_VFL_GRANT_GATED;r->grant_checks++;
 if(!ri_vfl_grant_locked(h,p))goto publish;
 uint32_t ids[4];for(unsigned i=0;i<4;i++)ids[i]=h->replies[i].id;
 vm_offset_t smem=p->smem,aux=p->aux,ipc=p->ipc;
 r->phase=RI_VFL_GCC_MAP_FAILED;r->maps++;vm_offset_t sys=ri_map(0x0183d000);if(!sys)goto publish;
 r->maps++;vm_offset_t bimc=ri_map(0x01832024);if(!bimc)goto publish;
 ri_vfl_read_gcc(sys,bimc,&r->before);r->phase=RI_VFL_GCC_NOT_READY;
 if(!ri_vfl_gcc_on(&r->before))goto publish;
 r->phase=RI_VFL_GRANT_LOST;r->grant_checks++;
 if(!ri_vfl_grant_locked(h,p)||p->smem!=smem||p->aux!=aux||p->ipc!=ipc)goto publish;
 for(unsigned i=0;i<4;i++)if(h->replies[i].id!=ids[i])goto publish;
 r->phase=RI_VFL_FABRIC_MAP_FAILED;r->maps++;vm_offset_t mode=ri_map(0x0058f00c);if(!mode)goto publish;
 r->maps++;vm_offset_t bke=ri_map(0x00418300);if(!bke)goto publish;
 for(unsigned i=0;i<2;i++){r->mode[i]=ri_rd(mode,0);r->fabric_reads++;r->bke[i]=ri_rd(bke,0);r->fabric_reads++;}
 ri_vfl_read_gcc(sys,bimc,&r->after);r->phase=RI_VFL_GRANT_LOST;r->grant_checks++;
 if(!ri_vfl_grant_locked(h,p)||p->smem!=smem||p->aux!=aux||p->ipc!=ipc)goto publish;
 for(unsigned i=0;i<4;i++)if(h->replies[i].id!=ids[i])goto publish;
 r->phase=RI_VFL_CHANGED;
 if(!ri_vfl_gcc_on(&r->after)||!ri_vfl_same_gcc(&r->before,&r->after)||r->mode[0]!=r->mode[1]||r->bke[0]!=r->bke[1])goto publish;
 r->phase=RI_VFL_COMPLETE;
publish:;
 int n=snprintf(ri_vfl_result,sizeof(ri_vfl_result),
  "protocol=1 phase=%u sys0=%08x/%08x/%08x bimc0=%08x/%08x/%08x sys1=%08x/%08x/%08x bimc1=%08x/%08x/%08x mode=%08x/%08x bke=%08x/%08x maps=%u gcc_reads=%u fabric_reads=%u grant_checks=%u inherited_compatible=%u effective_hz_known=0 port_ownership=0 writes=0 result_cached=1",
  (unsigned)r->phase,r->before.sys[0],r->before.sys[1],r->before.sys[2],r->before.bimc[0],r->before.bimc[1],r->before.bimc[2],r->after.sys[0],r->after.sys[1],r->after.sys[2],r->after.bimc[0],r->after.bimc[1],r->after.bimc[2],r->mode[0],r->mode[1],r->bke[0],r->bke[1],r->maps,r->gcc_reads,r->fabric_reads,r->grant_checks,
  r->phase==RI_VFL_COMPLETE&&r->mode[0]==2&&!(r->bke[0]&1));
 ri_vfl_error=n<0||(unsigned)n>=sizeof(ri_vfl_result)?EOVERFLOW:0;
 __atomic_store_n(&ri_vfl_state,2,__ATOMIC_RELEASE);return r->phase;
}
/* Readback is immutable and cannot trigger maps, grant checks or capture. */
static int river_venus_fabric_live_observer_sysctl SYSCTL_HANDLER_ARGS
{
 if(req->newptr||!kauth_cred_issuser(kauth_cred_get()))return EPERM;
 if(!req->oldptr||req->oldlen<512)return EINVAL;
 int state=__atomic_load_n(&ri_vfl_state,__ATOMIC_ACQUIRE);
 if(state==1)return EBUSY;
 if(state==0)return sysctl_handle_string(oidp,ri_vfl_initial,0,req);
 return ri_vfl_error?ri_vfl_error:sysctl_handle_string(oidp,ri_vfl_result,0,req);
}
SYSCTL_PROC(_debug,OID_AUTO,river_venus_fabric_live_observer,CTLTYPE_STRING|CTLFLAG_RD|CTLFLAG_LOCKED,NULL,0,
 river_venus_fabric_live_observer_sysctl,"A","Cached held-grant GCC and fixed MODE/BKE observations");
#endif
