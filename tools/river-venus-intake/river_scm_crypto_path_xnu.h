/* Include after the fixed crypto path core, ri_map/ri_rd and both locks.
 * No registration, trigger, RPM request, writes or auto-repeat installed.
 * Caller wraps cache read in its existing root-only fixed-buffer sysctl.
 */
#ifndef RIVER_SCM_CRYPTO_PATH_XNU_H
#define RIVER_SCM_CRYPTO_PATH_XNU_H
struct ri_vcp_port {void*context;bool(*current_pas_window_locked)(void*);vm_offset_t pages[9];unsigned maps;};
static const uint32_t ri_vcp_pages[9]={0x01824000,0x01830000,0x01814000,0x01844000,0x01820000,0x0183c000,0x00504000,0x0058c000,0x0041c000};
static struct vcp_record ri_vcp_record;
static int ri_vcp_state;
static bool ri_vcp_held(void*arg)
{
 struct ri_vcp_port*p=arg;
 lck_mtx_assert(&ri_adsp_lock,LCK_MTX_ASSERT_OWNED);lck_mtx_assert(&ri_rpm_lock,LCK_MTX_ASSERT_OWNED);
 return p&&p->current_pas_window_locked&&p->current_pas_window_locked(p->context);
}
static bool ri_vcp_read(void*arg,enum vcp_register reg,uint32_t*out)
{
 struct ri_vcp_port*p=arg;if(!out||(unsigned)reg>=VCP_COUNT)return false;
 uint32_t pa=vcp_pa[reg],base=pa&~0x3fffu;
 for(unsigned i=0;i<9;i++)if(ri_vcp_pages[i]==base){
  if(!p->pages[i]){p->maps++;p->pages[i]=ri_map(base);if(!p->pages[i])return false;}
  *out=ri_rd(p->pages[i],pa-base);return true;
 }
 return false;
}
static inline int ri_scm_crypto_path_capture_locked(struct ri_vcp_port*p)
{
 lck_mtx_assert(&ri_adsp_lock,LCK_MTX_ASSERT_OWNED);lck_mtx_assert(&ri_rpm_lock,LCK_MTX_ASSERT_OWNED);
 int state=__atomic_load_n(&ri_vcp_state,__ATOMIC_ACQUIRE);if(state==2)return ri_vcp_record.phase;if(state==1)return VCP_OWNER_GATED;
 int expected=0;if(!__atomic_compare_exchange_n(&ri_vcp_state,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return VCP_OWNER_GATED;
 const struct vcp_io io={p,ri_vcp_held,ri_vcp_read};ri_vcp_record=vcp_observe(&io);
 __atomic_store_n(&ri_vcp_state,2,__ATOMIC_RELEASE);return ri_vcp_record.phase;
}
/* Immutable binary record <512 bytes. No re-observation on copyout retry.
 * Only an adjacent same-window use can borrow this observation. A later
 * lifecycle must explicitly requalify with vcp_observe, not reuse this cache.
 */
static inline int ri_scm_crypto_path_cached(struct vcp_record*out)
{
 if(!out)return EINVAL;int state=__atomic_load_n(&ri_vcp_state,__ATOMIC_ACQUIRE);
 if(!state)return ENOENT;if(state==1)return EBUSY;*out=ri_vcp_record;return 0;
}
#endif
