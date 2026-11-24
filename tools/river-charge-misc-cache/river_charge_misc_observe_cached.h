/* Default-off, one-attempt passive MISC configuration snapshot.
 * Exact Motorola18d8f304: REVID SID2@0100 type51/PMI632subtype25;
 * MISC SID2@1600. Never infer MISC peripheral subtype from PMIC subtype.
 * No PMIC control writes; observer command registers serve reads only. */
/* States0unclaimed,1in progress,2immutable result published. Only the
 * claiming observer writes result/error; release/acquire publishes both. */
static int ri_charge_misc_cache_state;
static int ri_charge_misc_cache_error;
static char ri_charge_misc_cache_result[512];
static int
ri_charge_misc_replay(struct sysctl_oid *oidp, struct sysctl_req *req)
{
 if (ri_charge_misc_cache_error) return ri_charge_misc_cache_error;
 return sysctl_handle_string(oidp,ri_charge_misc_cache_result,0,req);
}
static int
river_charge_misc_observe_sysctl SYSCTL_HANDLER_ARGS
{
 if (req->newptr || !kauth_cred_issuser(kauth_cred_get())) return EPERM;
 /* No boot flag/init probe. Only a direct fixed-buffer root read opts in. */
 if (!req->oldptr || req->oldlen<512) return EINVAL;
 int cache=__atomic_load_n(&ri_charge_misc_cache_state,__ATOMIC_ACQUIRE);
 if (cache==2) return ri_charge_misc_replay(oidp,req);
 if (cache==1) return EBUSY; /* No wait, read, restart or cache mutation. */
 if (!__atomic_load_n(&ri_power_ready,__ATOMIC_ACQUIRE) || !ri_charge_chgr || !ri_charge_dcdc) return ENXIO;
 int expected=0;
 if (!__atomic_compare_exchange_n(&ri_power_busy,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return EBUSY;
 expected=0;
 if (!__atomic_compare_exchange_n(&ri_charge_misc_cache_state,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) {
  __atomic_store_n(&ri_power_busy,0,__ATOMIC_RELEASE);
  return expected==2 ? ri_charge_misc_replay(oidp,req) : EBUSY;
 }
 int error=EIO;
 vm_offset_t core=ri_map(0x0200f000),revid=0,misc=0;
 uint32_t chip_type=0,chip_subtype=0,chip_type_after=0,chip_subtype_after=0;
 uint32_t misc_type=0,misc_subtype=0,wd=0,bite=0;
 uint32_t path=0,state=0,command=0,path_after=0,state_after=0,command_after=0;
 unsigned revid_matches=0,misc_matches=0,revid_index=0,misc_index=0;
 if (!core) goto done;
 uint32_t version=ri_rd(core,0);
 if (version<0x20010000 || version>=0x50000000) {error=ENOTSUP;goto done;}
 /* Reverse PPID attribution, bounded256entries; duplicate matches refuse. */
 for (unsigned i=0;i<256;i++) {
  unsigned ppid=(ri_rd(core,0x800+i*4)>>8)&0xfff;
  if (ppid==0x201) {revid_matches++;revid_index=i;}
  if (ppid==0x216) {misc_matches++;misc_index=i;}
 }
 if (revid_matches!=1 || misc_matches!=1) {error=ENXIO;goto done;}
 revid=ri_map(0x02c00000+revid_index*0x8000);
 misc=ri_map(0x02c00000+misc_index*0x8000);
 if (!revid || !misc) goto done;
 if (!ri_power_read(revid,0x04,1,&chip_type) || !ri_power_read(revid,0x05,1,&chip_subtype)) goto done;
 if (chip_type!=0x51 || chip_subtype!=0x25) {error=ENOTSUP;goto done;}
 if (!ri_power_read(ri_charge_dcdc,0x0b,1,&path) ||
     !ri_power_read(ri_charge_chgr,0x06,1,&state) ||
     !ri_power_read(ri_charge_chgr,0x42,1,&command) ||
     !ri_power_read(misc,0x04,1,&misc_type) || !ri_power_read(misc,0x05,1,&misc_subtype) ||
     !ri_power_read(misc,0x51,1,&wd) || !ri_power_read(misc,0x53,1,&bite) ||
     !ri_power_read(ri_charge_chgr,0x42,1,&command_after) ||
     !ri_power_read(ri_charge_chgr,0x06,1,&state_after) ||
     !ri_power_read(ri_charge_dcdc,0x0b,1,&path_after) ||
     !ri_power_read(revid,0x04,1,&chip_type_after) || !ri_power_read(revid,0x05,1,&chip_subtype_after)) goto done;
 if (chip_type!=chip_type_after || chip_subtype!=chip_subtype_after || path!=path_after || state!=state_after || command!=command_after ||
     ((ri_rd(core,0x800+revid_index*4)>>8)&0xfff)!=0x201 ||
     ((ri_rd(core,0x800+misc_index*4)>>8)&0xfff)!=0x216) {error=EAGAIN;goto done;}
 snprintf(ri_charge_misc_cache_result,sizeof(ri_charge_misc_cache_result),"protocol=1 revid_ppid=0x201 misc_ppid=0x216 chip_type=%#x chip_subtype=%#x misc_type_raw=%#x misc_subtype_raw=%#x wd_cfg=%#x snarl_bark_bite=%#x power_path=%#x state=%#x command=%#x watchdog_cause_verified=0 read_only=1 attempt_consumed=1 result_cached=1",chip_type,chip_subtype,misc_type,misc_subtype,wd,bite,path,state,command);
 error=0;
done:
 /* Publish acquisition outcome before any potentially failing copyout.
  * Error paths never expose partially accumulated bytes. This cache stays
  * immutable for the rest of the boot, even if later context changes. */
 ri_charge_misc_cache_error=error;
 __atomic_store_n(&ri_power_busy,0,__ATOMIC_RELEASE);
 __atomic_store_n(&ri_charge_misc_cache_state,2,__ATOMIC_RELEASE);
 return ri_charge_misc_replay(oidp,req);
}
SYSCTL_PROC(_debug,OID_AUTO,river_charge_misc_observe,
 CTLTYPE_STRING|CTLFLAG_RD|CTLFLAG_LOCKED,NULL,0,
 river_charge_misc_observe_sysctl,"A","Default-off identity-gated passive MISC charge context");
