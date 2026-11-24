/* Default-off immutable passive GCC clock prerequisite snapshot. No controls. */
static int ri_vp_state,ri_vp_error;
static char ri_vp_result[512];
static int ri_vp_replay(struct sysctl_oid *oidp,struct sysctl_req *req)
{ return ri_vp_error ? ri_vp_error : sysctl_handle_string(oidp,ri_vp_result,0,req); }
static int river_venus_prereq_sysctl SYSCTL_HANDLER_ARGS
{
 if(req->newptr||!kauth_cred_issuser(kauth_cred_get()))return EPERM;
 if(!req->oldptr||req->oldlen<512)return EINVAL;
 int state=__atomic_load_n(&ri_vp_state,__ATOMIC_ACQUIRE);
 if(state==2)return ri_vp_replay(oidp,req);
 if(state==1)return EBUSY;
 int expected=0;
 if(!__atomic_compare_exchange_n(&ri_vp_state,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))
  return expected==2 ? ri_vp_replay(oidp,req) : EBUSY;
 int error=EIO;
 vm_offset_t page[3]={0};uint32_t value[15]={0},after[15]={0};
 static const unsigned phys[3]={0x0184c000,0x01816000,0x01845000};
 static const unsigned bank[15]={0,0,0,0,0,0,0,0,0,1,1,1,1,1,2};
 static const unsigned off[15]={0,4,8,0xc,0x10,0x1c,0x2c,0x20,0x24,4,8,0x1c,0x24,0x20,4};
 for(unsigned i=0;i<3;i++){page[i]=ri_map(phys[i]);if(!page[i])goto done;}
 for(unsigned i=0;i<15;i++)value[i]=ri_rd(page[bank[i]],off[i]);
 for(unsigned i=0;i<15;i++)after[i]=ri_rd(page[bank[i]],off[i]);
 for(unsigned i=0;i<15;i++)if(value[i]!=after[i]){error=EAGAIN;goto done;}
 int n=snprintf(ri_vp_result,sizeof(ri_vp_result),
  "protocol=1 v_cmd=%#x v_cfg=%#x v_m=%#x v_n=%#x v_d=%#x v_core=%#x v_core0=%#x v_ahb=%#x v_axi=%#x c_cmd=%#x c_cfg=%#x c_core=%#x c_ahb=%#x c_axi=%#x c_vote=%#x brackets_unchanged=1 atomic_snapshot=0 read_only=1 result_cached=1 ownership_verified=0 bus_verified=0 reset_verified=0",
  value[0],value[1],value[2],value[3],value[4],value[5],value[6],value[7],value[8],value[9],value[10],value[11],value[12],value[13],value[14]);
 if(n<0||(unsigned)n>=sizeof(ri_vp_result)){error=EOVERFLOW;goto done;}
 error=0;
done:
 ri_vp_error=error;__atomic_store_n(&ri_vp_state,2,__ATOMIC_RELEASE);
 return ri_vp_replay(oidp,req);
}
SYSCTL_PROC(_debug,OID_AUTO,river_venus_prereq,
 CTLTYPE_STRING|CTLFLAG_RD|CTLFLAG_LOCKED,NULL,0,
 river_venus_prereq_sysctl,"A","Cached passive Venus/crypto GCC prerequisite configuration");
