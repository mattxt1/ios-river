/* Fixed passive SCM crypto-route observation. No clock/QoS/RPM writes. */
#ifndef RIVER_SCM_CRYPTO_PATH_H
#define RIVER_SCM_CRYPTO_PATH_H
#ifndef KERNEL
#include <stdint.h>
#include <stdbool.h>
#endif
enum vcp_register {VCP_PCMD,VCP_PCFG,VCP_PCBCR,VCP_SCMD,VCP_SCFG,VCP_SCBCR,
 VCP_BCMD,VCP_BCFG,VCP_BCBCR,VCP_CCMD,VCP_CCFG,VCP_CCORE,VCP_CAXI,VCP_CAHB,
 VCP_APVOTE,VCP_PLL,VCP_PLLVOTE,VCP_PQOSCLK,VCP_CPRIO,VCP_CMODE,VCP_SPRIO,VCP_SMODE,VCP_BKE,VCP_COUNT};
static const uint32_t vcp_pa[VCP_COUNT]={
 0x01827000,0x01827004,0x0182701c,0x01826004,0x01826008,0x01826020,
 0x01832024,0x01832028,0x01832034,0x01816004,0x01816008,0x0181601c,0x01816020,0x01816024,
 0x01845004,0x01821000,0x01845000,0x0183f038,0x00507008,0x0050700c,0x0058c008,0x0058c00c,0x0041c300};
enum vcp_phase {VCP_FRESH,VCP_OWNER_GATED,VCP_READ_FAILED,VCP_CLOCK_GATED,
 VCP_CRYPTO_VOTE_MISSING,VCP_CRYPTO_CONFIG_UNSUPPORTED,VCP_MODE_UNSUPPORTED,VCP_BKE_ACTIVE,VCP_CHANGED,VCP_BORROWABLE};
struct vcp_snapshot {uint32_t value[VCP_COUNT];};
struct vcp_record {enum vcp_phase phase;unsigned reads,owner_checks;uint32_t missing_crypto_votes;struct vcp_snapshot first,last;};
struct vcp_io {void*context;bool(*held)(void*);bool(*read)(void*,enum vcp_register,uint32_t*);};
static inline bool vcp_branch_on(uint32_t value){unsigned s=value>>28;return s==0||s==2;}
static inline bool vcp_root_on(uint32_t cmd,uint32_t cfg,uint32_t cbcr,unsigned muxes)
{
 unsigned mux=(cfg>>8)&7u;
 return !(cmd&0x800000f1u)&&!(cfg&0x3000u)&&vcp_branch_on(cbcr)&&(muxes&(1u<<mux));
}
static inline enum vcp_phase vcp_clocks(const struct vcp_snapshot*s)
{
 const uint32_t*v=s->value;
 if(!vcp_root_on(v[0],v[1],v[2],0x1f)||!vcp_root_on(v[3],v[4],v[5],0xf)||
  !vcp_root_on(v[6],v[7],v[8],0x1b)||!vcp_branch_on(v[VCP_PQOSCLK])||
  !vcp_branch_on(v[VCP_CCORE])||!vcp_branch_on(v[VCP_CAXI])||!vcp_branch_on(v[VCP_CAHB])||
  (v[VCP_CCMD]&0x800000f1u)||!(v[VCP_PLL]&(1u<<30)))return VCP_CLOCK_GATED;
 if((v[VCP_APVOTE]&7u)!=7u)return VCP_CRYPTO_VOTE_MISSING;
 /* Exact four stock HID-only configs; no forced80MHz or rate inference. */
 uint32_t cfg=v[VCP_CCFG]&0x371fu;
 if(cfg!=0x413u&&cfg!=0x113u&&cfg!=0x10fu&&cfg!=0x109u)return VCP_CRYPTO_CONFIG_UNSUPPORTED;
 return VCP_BORROWABLE;
}
static inline enum vcp_phase vcp_qos(const struct vcp_snapshot*s)
{
 uint32_t c=s->value[VCP_CMODE]&3u,b=s->value[VCP_SMODE]&3u;
 /* Fixed mode has no limiter; all priority encodings0..3 are valid.
  * Stock crypto priority1/1 is reported, not a hypothetical liveness gate. */
 if((c!=0&&c!=2)||(b!=0&&b!=2))return VCP_MODE_UNSUPPORTED;
 if(s->value[VCP_BKE]&1u)return VCP_BKE_ACTIVE;
 return VCP_BORROWABLE;
}
static inline bool vcp_owned(struct vcp_record*r,const struct vcp_io*io)
{r->owner_checks++;return io&&io->held&&io->read&&io->held(io->context);}
static inline bool vcp_read_range(struct vcp_record*r,const struct vcp_io*io,struct vcp_snapshot*s,unsigned lo,unsigned hi)
{for(unsigned i=lo;i<hi;i++){r->reads++;if(!io->read(io->context,(enum vcp_register)i,&s->value[i]))return false;}return true;}
static inline struct vcp_record vcp_observe(const struct vcp_io*io)
{
 struct vcp_record r={0};r.phase=VCP_OWNER_GATED;
 if(!vcp_owned(&r,io))return r;
 r.phase=VCP_READ_FAILED;if(!vcp_read_range(&r,io,&r.first,0,VCP_CPRIO))return r;
 r.missing_crypto_votes=(~r.first.value[VCP_APVOTE])&7u;
 r.phase=vcp_clocks(&r.first);if(r.phase!=VCP_BORROWABLE)return r;
 r.phase=VCP_OWNER_GATED;if(!vcp_owned(&r,io))return r;
 r.phase=VCP_READ_FAILED;if(!vcp_read_range(&r,io,&r.first,VCP_CPRIO,VCP_COUNT))return r;
 r.phase=vcp_qos(&r.first);if(r.phase!=VCP_BORROWABLE)return r;
 r.phase=VCP_OWNER_GATED;if(!vcp_owned(&r,io))return r;
 r.phase=VCP_READ_FAILED;if(!vcp_read_range(&r,io,&r.last,0,VCP_CPRIO))return r;
 r.missing_crypto_votes=(~r.last.value[VCP_APVOTE])&7u;
 r.phase=vcp_clocks(&r.last);if(r.phase!=VCP_BORROWABLE)return r;
 r.phase=VCP_READ_FAILED;if(!vcp_read_range(&r,io,&r.last,VCP_CPRIO,VCP_COUNT))return r;
 r.phase=VCP_OWNER_GATED;if(!vcp_owned(&r,io))return r;
 r.phase=VCP_CHANGED;for(unsigned i=0;i<VCP_COUNT;i++)if(r.first.value[i]!=r.last.value[i])return r;
 r.phase=vcp_qos(&r.last);return r;
}
#endif
