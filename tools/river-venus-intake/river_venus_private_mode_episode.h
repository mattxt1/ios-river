/* Opt-in controller-only qualification, not a decode/start path.
 * Include after vidc_noc_provider.h and river_venus_fabric_live_observer.h.
 * ri_rpm_lock AND the separately reviewed exclusive/quiescent port authority
 * stay held for the whole synchronous episode. No entrypoint starts it.
 */
#ifndef RIVER_VENUS_PRIVATE_MODE_EPISODE_H
#define RIVER_VENUS_PRIVATE_MODE_EPISODE_H
struct ri_vnm_authority {
 void*context;
 /* Current same-boot static source/profile ownership + exclusive qport8
  * writer serialization + no Venus DMA/firmware start. Read-only predicate. */
 bool(*exclusive_quiescent_locked)(void*);
};
enum ri_vnm_phase {RI_VNM_NOT_TRIGGERED,RI_VNM_AUTHORITY_GATED,RI_VNM_GRANT_GATED,
 RI_VNM_MAP_FAILED,RI_VNM_GCC_GATED,RI_VNM_ACQUIRE_FAILED,RI_VNM_RELEASE_FAILED,
 RI_VNM_POSTCHECK_FAILED,RI_VNM_RESTORED,RI_VNM_BUSY};
struct ri_vnm_record {
 enum ri_vnm_phase phase;struct vnp_state provider;
 struct ri_vfl_gcc before,after;
 unsigned maps,gcc_reads,fabric_reads,writes,guard_checks;
 uint32_t observed_mode,observed_bke,mode_after_apply,mode_after_restore;
 bool mode_after_apply_valid,mode_after_restore_valid,clock_hold_admitted;
};
struct ri_vnm_context {
 const struct RiverFabricHold*hold;struct ri_venus_fabric_hold_port*port;
 const struct ri_vnm_authority*authority;
 vm_offset_t sys,bimc,mode,bke,smem,aux,ipc;uint32_t ids[4];
};
static int ri_vnm_state,ri_vnm_error;
static struct ri_vnm_record ri_vnm_record;
static char ri_vnm_result[512];
static char ri_vnm_initial[]="protocol=1 phase=not_triggered result_cached=0";
static bool ri_vnm_authority_ok(const struct ri_vnm_authority*a)
{return a&&a->exclusive_quiescent_locked&&a->exclusive_quiescent_locked(a->context);}
static void ri_vnm_gcc(struct ri_vnm_context*c,struct ri_vfl_gcc*g)
{
 g->sys[0]=ri_rd(c->sys,0);g->sys[1]=ri_rd(c->sys,4);g->sys[2]=ri_rd(c->sys,8);
 g->bimc[0]=ri_rd(c->bimc,0);g->bimc[1]=ri_rd(c->bimc,4);g->bimc[2]=ri_rd(c->bimc,16);
 ri_vnm_record.gcc_reads+=6;
}
static bool ri_vnm_guard(struct ri_vnm_context*c)
{
 ri_vnm_record.guard_checks++;
 if(!ri_vnm_authority_ok(c->authority)||!ri_vfl_grant_locked(c->hold,c->port)||
  c->port->smem!=c->smem||c->port->aux!=c->aux||c->port->ipc!=c->ipc)return false;
 for(unsigned i=0;i<4;i++)if(c->hold->replies[i].id!=c->ids[i])return false;
 struct ri_vfl_gcc now;ri_vnm_gcc(c,&now);
 return ri_vfl_gcc_on(&now)&&ri_vfl_same_gcc(&now,&ri_vnm_record.before);
}
static bool ri_vnm_read(void*context,uint32_t pa,uint32_t*out)
{
 struct ri_vnm_context*c=context;struct ri_vnm_record*r=&ri_vnm_record;
 if(!out)return false;
 if(pa==VNP_MODE_PA){*out=ri_rd(c->mode,0);r->observed_mode=*out;r->fabric_reads++;
  if(!r->writes&&*out!=0)return false;
  if(r->writes==1){r->mode_after_apply=*out;r->mode_after_apply_valid=true;}
  if(r->writes==2){r->mode_after_restore=*out;r->mode_after_restore_valid=true;}
  return true;
 }
 if(pa==VNP_BIMC_BKE_PA){*out=ri_rd(c->bke,0);r->observed_bke=*out;r->fabric_reads++;return *out==0xff0f0000u;}
 return false;
}
static enum vnp_write ri_vnm_write(void*context,uint32_t pa,uint32_t value)
{
 struct ri_vnm_context*c=context;struct ri_vnm_record*r=&ri_vnm_record;
 if(pa!=VNP_MODE_PA||r->provider.baseline_mode!=0||
  !((r->writes==0&&value==2&&r->provider.acquired&&!r->provider.changed)||
    (r->writes==1&&value==0&&r->provider.changed&&r->provider.held&&r->provider.release_consumed))||
  !ri_vnm_guard(c))return VNP_WRITE_UNKNOWN;
 /* Source ordered write, then independent provider readback. DSB completes
  * the device store before any observation; no shared BKE write is possible. */
 ri_wr(c->mode,0,value);__asm__ volatile("dsb sy" ::: "memory");r->writes++;
 return VNP_WRITE_CONFIRMED;
}
static inline int ri_venus_private_mode_episode_locked(const struct RiverFabricHold*h,
 struct ri_venus_fabric_hold_port*p,const struct ri_vnm_authority*a)
{
 lck_mtx_assert(&ri_rpm_lock,LCK_MTX_ASSERT_OWNED);
 int state=__atomic_load_n(&ri_vnm_state,__ATOMIC_ACQUIRE);
 if(state==2)return ri_vnm_record.phase;if(state==1)return RI_VNM_BUSY;
 int expected=0;if(!__atomic_compare_exchange_n(&ri_vnm_state,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return expected==2?ri_vnm_record.phase:RI_VNM_BUSY;
 struct ri_vnm_record*r=&ri_vnm_record;r->phase=RI_VNM_AUTHORITY_GATED;
 if(!ri_vnm_authority_ok(a))goto publish;
 r->phase=RI_VNM_GRANT_GATED;if(!ri_vfl_grant_locked(h,p))goto publish;
 r->clock_hold_admitted=true;
 struct ri_vnm_context c={.hold=h,.port=p,.authority=a,.smem=p->smem,.aux=p->aux,.ipc=p->ipc};
 for(unsigned i=0;i<4;i++)c.ids[i]=h->replies[i].id;
 r->phase=RI_VNM_MAP_FAILED;r->maps++;c.sys=ri_map(0x0183d000);if(!c.sys)goto publish;
 r->maps++;c.bimc=ri_map(0x01832024);if(!c.bimc)goto publish;
 ri_vnm_gcc(&c,&r->before);r->phase=RI_VNM_GCC_GATED;
 if(!ri_vfl_gcc_on(&r->before))goto publish;
 r->phase=RI_VNM_MAP_FAILED;r->maps++;c.mode=ri_map(VNP_MODE_PA);if(!c.mode)goto publish;
 r->maps++;c.bke=ri_map(VNP_BIMC_BKE_PA);if(!c.bke)goto publish;
 struct vnp_io io={&c,ri_vnm_read,ri_vnm_write};
 struct vnp_admission admission={true,true,true,true,true}; /* authority was independently required above; rechecked before stores */
 r->phase=RI_VNM_ACQUIRE_FAILED;
 if(!ri_vnm_guard(&c))goto publish;
 if(vnp_acquire(&r->provider,&io,admission)!=VNP_APPLIED)goto publish;
 r->phase=RI_VNM_RELEASE_FAILED;
 /* No decode, DMA, firmware, callback or external work between acquire/release. */
 if(!ri_vnm_guard(&c)){vnp_poison(&r->provider,true);goto publish;}
 if(vnp_release(&r->provider,&io,true)!=VNP_RESTORED)goto publish;
 r->phase=RI_VNM_POSTCHECK_FAILED;
 if(!ri_vnm_guard(&c)){vnp_poison(&r->provider,true);goto publish;}
 ri_vnm_gcc(&c,&r->after);
 if(!ri_vfl_same_gcc(&r->before,&r->after)||!ri_vfl_gcc_on(&r->after)){vnp_poison(&r->provider,true);goto publish;}
 r->phase=RI_VNM_RESTORED;
publish:;
 int n=snprintf(ri_vnm_result,sizeof(ri_vnm_result),
  "protocol=1 phase=%u acquire=%u release=%u maps=%u gcc_reads=%u fabric_reads=%u writes=%u guards=%u baseline=%08x bke=%08x applied=%08x/%u restored=%08x/%u observed=%08x/%08x held=%u poisoned=%u retain_dependencies=%u clock_hold_admitted=%u release_clock_hold=0 safe_cleanup=%u effective_hz_known=0 result_cached=1",
  (unsigned)r->phase,(unsigned)r->provider.acquire_result,(unsigned)r->provider.release_result,r->maps,r->gcc_reads,r->fabric_reads,r->writes,r->guard_checks,r->provider.baseline_mode,r->provider.baseline_bke,r->mode_after_apply,r->mode_after_apply_valid,r->mode_after_restore,r->mode_after_restore_valid,r->observed_mode,r->observed_bke,r->provider.held,r->provider.poisoned,vnp_retain_dependencies(&r->provider),r->clock_hold_admitted,
  r->phase==RI_VNM_RESTORED);
 ri_vnm_error=n<0||(unsigned)n>=sizeof(ri_vnm_result)?EOVERFLOW:0;
 __atomic_store_n(&ri_vnm_state,2,__ATOMIC_RELEASE);return r->phase;
}
static int river_venus_private_mode_episode_sysctl SYSCTL_HANDLER_ARGS
{
 if(req->newptr||!kauth_cred_issuser(kauth_cred_get()))return EPERM;
 if(!req->oldptr||req->oldlen<512)return EINVAL;
 int state=__atomic_load_n(&ri_vnm_state,__ATOMIC_ACQUIRE);
 if(state==1)return EBUSY;if(state==0)return sysctl_handle_string(oidp,ri_vnm_initial,0,req);
 return ri_vnm_error?ri_vnm_error:sysctl_handle_string(oidp,ri_vnm_result,0,req);
}
SYSCTL_PROC(_debug,OID_AUTO,river_venus_private_mode_episode,CTLTYPE_STRING|CTLFLAG_RD|CTLFLAG_LOCKED,NULL,0,
 river_venus_private_mode_episode_sysctl,"A","Cached private Venus MODE qualification with restoration");
#endif
