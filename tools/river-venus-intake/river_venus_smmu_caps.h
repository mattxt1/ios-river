/* Default-off root read: at most two fixed INFO queries, immutable first cache.
 * No active restore/format, MMIO, RPM, PAS, clock, bank or mapping operation.
 * ri_adsp_lock serializes against existing ADSP SCM users. Coordinator must
 * keep other secure/device operations quiet; this is not a global SCM broker.
 */
#include "smmu_secure_caps.h"
static int ri_vsc_state,ri_vsc_error;
static struct vsc_caps ri_vsc_caps;
static char ri_vsc_result[512];
static int ri_vsc_replay(struct sysctl_oid*oidp,struct sysctl_req*req)
{return ri_vsc_error?ri_vsc_error:sysctl_handle_string(oidp,ri_vsc_result,0,req);}
static int river_venus_smmu_caps_sysctl SYSCTL_HANDLER_ARGS
{
 if(req->newptr||!kauth_cred_issuser(kauth_cred_get()))return EPERM;
 if(!req->oldptr||req->oldlen<512)return EINVAL;
 int state=__atomic_load_n(&ri_vsc_state,__ATOMIC_ACQUIRE);
 if(state==2)return ri_vsc_replay(oidp,req);
 if(state==1)return EBUSY;
 int expected=0;
 if(!__atomic_compare_exchange_n(&ri_vsc_state,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return expected==2?ri_vsc_replay(oidp,req):EBUSY;
 if(!lck_mtx_try_lock(&ri_adsp_lock)){ri_vsc_error=EBUSY;__atomic_store_n(&ri_vsc_state,2,__ATOMIC_RELEASE);return EBUSY;}
 for(unsigned i=0;i<2;i++){
  uint64_t result=0;int64_t status=river_scm(6,1,1,vsc_query_target(i),0,0,&result);
  if(!vsc_accept(&ri_vsc_caps,i,status,result)||status==-1)break;
 }
 lck_mtx_unlock(&ri_adsp_lock);
 int n=snprintf(ri_vsc_result,sizeof(ri_vsc_result),
  "protocol=1 query_only=1 restore_called=%u restore_class=%u restore_status=%lld restore_result=%#llx format_called=%u format_class=%u format_status=%lld format_result=%#llx active_restore_called=0 active_format_called=0 smmu_mmio_access=0 resource_ownership_verified=0 result_cached=1",
  ri_vsc_caps.record[0].called,(unsigned)ri_vsc_caps.record[0].classification,(long long)ri_vsc_caps.record[0].status,(unsigned long long)ri_vsc_caps.record[0].result,
  ri_vsc_caps.record[1].called,(unsigned)ri_vsc_caps.record[1].classification,(long long)ri_vsc_caps.record[1].status,(unsigned long long)ri_vsc_caps.record[1].result);
 ri_vsc_error=n<0||(unsigned)n>=sizeof(ri_vsc_result)?EOVERFLOW:0;
 __atomic_store_n(&ri_vsc_state,2,__ATOMIC_RELEASE);return ri_vsc_replay(oidp,req);
}
SYSCTL_PROC(_debug,OID_AUTO,river_venus_smmu_caps,CTLTYPE_STRING|CTLFLAG_RD|CTLFLAG_LOCKED,NULL,0,
 river_venus_smmu_caps_sysctl,"A","Cached fixed SMMU secure service availability only");
