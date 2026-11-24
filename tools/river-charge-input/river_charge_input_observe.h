/* Default-off fixed passive input/presence snapshot, exact Motorola18d8f304.
 * Separate immutable cache; the original MISC handler remains unchanged.
 * No ADC conversion, PMIC control write, arbitrary address or retry. */
static int ri_charge_input_cache_state;
static int ri_charge_input_cache_error;
static char ri_charge_input_cache_result[512];
static int
ri_charge_input_replay(struct sysctl_oid *oidp, struct sysctl_req *req)
{
 if (ri_charge_input_cache_error) return ri_charge_input_cache_error;
 return sysctl_handle_string(oidp,ri_charge_input_cache_result,0,req);
}
static int
river_charge_input_observe_sysctl SYSCTL_HANDLER_ARGS
{
 if (req->newptr || !kauth_cred_issuser(kauth_cred_get())) return EPERM;
 if (!req->oldptr || req->oldlen<512) return EINVAL;
 int cache=__atomic_load_n(&ri_charge_input_cache_state,__ATOMIC_ACQUIRE);
 if (cache==2) return ri_charge_input_replay(oidp,req);
 if (cache==1) return EBUSY;
 if (!__atomic_load_n(&ri_power_ready,__ATOMIC_ACQUIRE)) return ENXIO;
 int expected=0;
 if (!__atomic_compare_exchange_n(&ri_power_busy,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return EBUSY;
 expected=0;
 if (!__atomic_compare_exchange_n(&ri_charge_input_cache_state,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) {
  __atomic_store_n(&ri_power_busy,0,__ATOMIC_RELEASE);
  return expected==2 ? ri_charge_input_replay(oidp,req) : EBUSY;
 }
 int error=EIO;
 /* REVID,CHGR,DCDC,BATIF,USBIN,TYPEC,QG: unique reverse attribution only. */
 static const unsigned ppid[7]={0x201,0x210,0x211,0x212,0x213,0x215,0x248};
 unsigned matches[7]={0},index[7]={0};
 vm_offset_t core=ri_map(0x0200f000),bank[7]={0};
 uint32_t chip[2]={0},chip_after[2]={0},context[3]={0},context_after[3]={0};
 uint32_t value[10]={0},after[10]={0};
 /* Fixed audited register shortlist, in validator order. All reads one byte. */
 static const unsigned which[10]={3,6,5,5,4,4,2,2,4,1};
 static const unsigned offset[10]={0x10,0x08,0x0b,0x06,0x07,0x08,0x07,0x06,0x70,0x90};
 if (!core) goto done;
 uint32_t version=ri_rd(core,0);
 if (version<0x20010000 || version>=0x50000000) {error=ENOTSUP;goto done;}
 for (unsigned i=0;i<256;i++) {
  unsigned found=(ri_rd(core,0x800+i*4)>>8)&0xfff;
  for (unsigned j=0;j<7;j++) if (found==ppid[j]) {matches[j]++;index[j]=i;}
 }
 for (unsigned j=0;j<7;j++) if (matches[j]!=1) {error=ENXIO;goto done;}
 for (unsigned j=0;j<7;j++) {bank[j]=ri_map(0x02c00000+index[j]*0x8000);if (!bank[j]) goto done;}
 if (!ri_power_read(bank[0],0x04,1,&chip[0]) || !ri_power_read(bank[0],0x05,1,&chip[1])) goto done;
 if (chip[0]!=0x51 || chip[1]!=0x25) {error=ENOTSUP;goto done;}
 if (!ri_power_read(bank[2],0x0b,1,&context[0]) ||
     !ri_power_read(bank[1],0x06,1,&context[1]) || !ri_power_read(bank[1],0x42,1,&context[2])) goto done;
 for (unsigned j=0;j<10;j++) if (!ri_power_read(bank[which[j]],offset[j],1,&value[j])) goto done;
 for (unsigned j=0;j<10;j++) if (!ri_power_read(bank[which[j]],offset[j],1,&after[j])) goto done;
 if (!ri_power_read(bank[1],0x42,1,&context_after[2]) ||
     !ri_power_read(bank[1],0x06,1,&context_after[1]) || !ri_power_read(bank[2],0x0b,1,&context_after[0]) ||
     !ri_power_read(bank[0],0x04,1,&chip_after[0]) || !ri_power_read(bank[0],0x05,1,&chip_after[1])) goto done;
 for (unsigned j=0;j<2;j++) if (chip[j]!=chip_after[j]) {error=EAGAIN;goto done;}
 for (unsigned j=0;j<3;j++) if (context[j]!=context_after[j]) {error=EAGAIN;goto done;}
 for (unsigned j=0;j<10;j++) if (value[j]!=after[j]) {error=EAGAIN;goto done;}
 for (unsigned j=0;j<7;j++) if (((ri_rd(core,0x800+index[j]*4)>>8)&0xfff)!=ppid[j]) {error=EAGAIN;goto done;}
 if (ri_rd(core,0)!=version) {error=EAGAIN;goto done;}
 int n=snprintf(ri_charge_input_cache_result,sizeof(ri_charge_input_cache_result),
  "protocol=1 chip_type=%#x chip_subtype=%#x batif_rt=%#x qg_status1=%#x typec_misc=%#x typec_snk=%#x apsd_status=%#x apsd_result=%#x icl_status=%#x icl_max_status=%#x usb_icl_cfg=%#x jeita_cfg=%#x power_path=%#x state=%#x command=%#x identity_verified=1 brackets_unchanged=1 atomic_snapshot=0 read_only=1 result_cached=1 temperature_measured=0",
  chip[0],chip[1],value[0],value[1],value[2],value[3],value[4],value[5],value[6],value[7],value[8],value[9],context[0],context[1],context[2]);
 if (n<0 || (unsigned)n>=sizeof(ri_charge_input_cache_result)) {error=EOVERFLOW;goto done;}
 error=0;
done:
 ri_charge_input_cache_error=error;
 __atomic_store_n(&ri_power_busy,0,__ATOMIC_RELEASE);
 __atomic_store_n(&ri_charge_input_cache_state,2,__ATOMIC_RELEASE);
 return ri_charge_input_replay(oidp,req);
}
SYSCTL_PROC(_debug,OID_AUTO,river_charge_input_observe,
 CTLTYPE_STRING|CTLFLAG_RD|CTLFLAG_LOCKED,NULL,0,
 river_charge_input_observe_sysctl,"A","Default-off cached fixed passive input/presence context");
