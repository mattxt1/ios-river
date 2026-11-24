/* Default-off passive ADC/mitigation configuration, exact Motorola18d8f304.
 * Separate immutable cache; the original MISC handler remains unchanged.
 * No ADC conversion, PMIC control write, arbitrary address or retry. */
static int ri_adc_context_cache_state;
static int ri_adc_context_cache_error;
static char ri_adc_context_cache_result[512];
static int
ri_adc_context_replay(struct sysctl_oid *oidp, struct sysctl_req *req)
{
 if (ri_adc_context_cache_error) return ri_adc_context_cache_error;
 return sysctl_handle_string(oidp,ri_adc_context_cache_result,0,req);
}
static int
river_adc_context_observe_sysctl SYSCTL_HANDLER_ARGS
{
 if (req->newptr || !kauth_cred_issuser(kauth_cred_get())) return EPERM;
 if (!req->oldptr || req->oldlen<512) return EINVAL;
 int cache=__atomic_load_n(&ri_adc_context_cache_state,__ATOMIC_ACQUIRE);
 if (cache==2) return ri_adc_context_replay(oidp,req);
 if (cache==1) return EBUSY;
 if (!__atomic_load_n(&ri_power_ready,__ATOMIC_ACQUIRE)) return ENXIO;
 int expected=0;
 if (!__atomic_compare_exchange_n(&ri_power_busy,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return EBUSY;
 expected=0;
 if (!__atomic_compare_exchange_n(&ri_adc_context_cache_state,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) {
  __atomic_store_n(&ri_power_busy,0,__ATOMIC_RELEASE);
  return expected==2 ? ri_adc_context_replay(oidp,req) : EBUSY;
 }
 int error=EIO;
 /* Exact SID2 banks: REVID, VADC HC, MISC, BATIF. */
 static const unsigned ppid[4]={0x201,0x231,0x216,0x212};
 unsigned matches[4]={0},index[4]={0};
 vm_offset_t core=ri_map(0x0200f000),bank[4]={0},cnfg=0;
 uint32_t owner=0,owner_after=0;
 uint32_t chip[2]={0},chip_after[2]={0},value[9]={0},after[9]={0};
 /* HC status/config only; no DATA, IRQ, HOLD, calibration or control write. */
 static const unsigned which[9]={1,1,1,1,1,1,1,2,3};
 static const unsigned offset[9]={0x08,0x42,0x43,0x44,0x45,0x46,0x47,0x70,0x82};
 if (!core) goto done;
 uint32_t version=ri_rd(core,0);
 if (version<0x20010000 || version>=0x50000000) {error=ENOTSUP;goto done;}
 for (unsigned i=0;i<512;i++) {
  unsigned found=(ri_rd(core,0x800+i*4)>>8)&0xfff;
  for (unsigned j=0;j<4;j++) if (found==ppid[j]) {matches[j]++;index[j]=i;}
 }
 for (unsigned j=0;j<4;j++) if (matches[j]!=1) {error=ENXIO;goto done;}
 /* Core table has512 entries; EE0 observer aperture has only256 slots. */
 for (unsigned j=0;j<4;j++) if (index[j]>=256) {error=ENOTSUP;goto done;}
 for (unsigned j=0;j<4;j++) {bank[j]=ri_map(0x02c00000+index[j]*0x8000);if (!bank[j]) goto done;}
 if (!ri_power_read(bank[0],0x04,1,&chip[0]) || !ri_power_read(bank[0],0x05,1,&chip[1])) goto done;
 if (chip[0]!=0x51 || chip[1]!=0x25) {error=ENOTSUP;goto done;}
 cnfg=ri_map(0x0200a000);if (!cnfg) goto done;
 owner=ri_rd(cnfg,0x700+index[1]*4);
 for (unsigned j=0;j<9;j++) if (!ri_power_read(bank[which[j]],offset[j],1,&value[j])) goto done;
 for (unsigned j=0;j<9;j++) if (!ri_power_read(bank[which[j]],offset[j],1,&after[j])) goto done;
 if (!ri_power_read(bank[0],0x04,1,&chip_after[0]) || !ri_power_read(bank[0],0x05,1,&chip_after[1])) goto done;
 owner_after=ri_rd(cnfg,0x700+index[1]*4);
 if (owner!=owner_after) {error=EAGAIN;goto done;}
 for (unsigned j=0;j<2;j++) if (chip[j]!=chip_after[j]) {error=EAGAIN;goto done;}
 for (unsigned j=0;j<9;j++) if (value[j]!=after[j]) {error=EAGAIN;goto done;}
 for (unsigned j=0;j<4;j++) if (((ri_rd(core,0x800+index[j]*4)>>8)&0xfff)!=ppid[j]) {error=EAGAIN;goto done;}
 if (ri_rd(core,0)!=version) {error=EAGAIN;goto done;}
 int n=snprintf(ri_adc_context_cache_result,sizeof(ri_adc_context_cache_result),
  "protocol=1 chip_type=%#x chip_subtype=%#x arb_version=%#x adc_apid=%u adc_owner_raw=%#x stock_ee=0 adc_status=%#x adc_dig_param=%#x adc_avg=%#x adc_channel=%#x adc_settle=%#x adc_enable=%#x adc_request=%#x thermreg_sources=%#x batif_adc_channels=%#x identity_verified=1 brackets_unchanged=1 atomic_snapshot=0 read_only=1 result_cached=1 ownership_verified=0 protection_verified=0 temperature_measured=0",
  chip[0],chip[1],version,index[1],owner,value[0],value[1],value[2],value[3],value[4],value[5],value[6],value[7],value[8]);
 if (n<0 || (unsigned)n>=sizeof(ri_adc_context_cache_result)) {error=EOVERFLOW;goto done;}
 error=0;
done:
 ri_adc_context_cache_error=error;
 __atomic_store_n(&ri_power_busy,0,__ATOMIC_RELEASE);
 __atomic_store_n(&ri_adc_context_cache_state,2,__ATOMIC_RELEASE);
 return ri_adc_context_replay(oidp,req);
}
SYSCTL_PROC(_debug,OID_AUTO,river_adc_context_observe,
 CTLTYPE_STRING|CTLFLAG_RD|CTLFLAG_LOCKED,NULL,0,
 river_adc_context_observe_sysctl,"A","Default-off cached passive ADC/mitigation configuration");
