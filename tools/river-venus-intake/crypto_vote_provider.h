/* Unwired GCC crypto proxy provider; no native MMIO adapter is installed.
 * Caller holds the one shared register/provider lock across every operation.
 * Every existing HLOS writer must use that lock and provider before registration.
 */
#ifndef RIVER_VENUS_CRYPTO_VOTE_PROVIDER_H
#define RIVER_VENUS_CRYPTO_VOTE_PROVIDER_H
#include <stdint.h>
#include <stdbool.h>
enum vcp_result { VCP_REFUSED, VCP_OK, VCP_QUARANTINED };
enum vcp_write_result { VCP_WRITE_CONFIRMED, VCP_WRITE_UNKNOWN };
struct vcp_io {
 void *ctx;
 bool (*read)(void *,uint32_t,uint32_t *);
 enum vcp_write_result (*write)(void *,uint32_t,uint32_t);
 void (*delay_us)(void *,unsigned);
};
/* These are independently proved registration facts, never inferred from bits. */
struct vcp_contract { bool all_writers_serialized,parent_80mhz_verified,bus_ready,gcc_mapping_verified; };
struct vcp_provider { uint32_t owners,baseline; bool registered,poisoned; };
#define VCP_VOTE 0x45004u
#define VCP_MASK 7u
static inline bool vcp_owner(uint32_t o){return o&&!(o&(o-1));}
static inline enum vcp_result vcp_poison(struct vcp_provider *p){p->poisoned=true;return VCP_QUARANTINED;}
static inline bool vcp_rate_unchanged(struct vcp_io *io)
{
 uint32_t cmd,cfg;
 return io->read(io->ctx,0x16004,&cmd)&&io->read(io->ctx,0x16008,&cfg)&&
  !(cmd&0xf1u)&&((cfg&0x371fu)==0x113u);
}
static inline enum vcp_result vcp_register(struct vcp_provider *p,struct vcp_io *io,struct vcp_contract c)
{
 if(!p||!io||!io->read||!io->write||!io->delay_us||p->registered||p->poisoned||p->owners||
  !c.all_writers_serialized||!c.parent_80mhz_verified||!c.bus_ready||!c.gcc_mapping_verified)return VCP_REFUSED;
 uint32_t vote;
 if(!vcp_rate_unchanged(io)||!io->read(io->ctx,VCP_VOTE,&vote))return VCP_REFUSED;
 p->baseline=vote&VCP_MASK;p->registered=true;return VCP_OK;
}
/* Ordinary stock reads/RMW of APCS vote. No CFG/CMD writes or rate changes.
 * Poll accepts both ordinary ON and NOC_FSM_ON, matching clock-local2.c.
 * Budget is500 iterations per branch; the adapter itself must have bounded I/O.
 */
static inline enum vcp_result vcp_acquire(struct vcp_provider *p,struct vcp_io *io,uint32_t owner)
{
 if(!p||!io||!io->read||!io->write||!io->delay_us||!p->registered||!vcp_owner(owner)||(p->owners&owner))return VCP_REFUSED;
 if(p->poisoned)return VCP_QUARANTINED;
 uint32_t vote,expected=p->owners?VCP_MASK:p->baseline;
 if(!vcp_rate_unchanged(io)||!io->read(io->ctx,VCP_VOTE,&vote)||(vote&VCP_MASK)!=expected)return vcp_poison(p);
 if(expected!=VCP_MASK){
  if(io->write(io->ctx,VCP_VOTE,vote|VCP_MASK)!=VCP_WRITE_CONFIRMED)return vcp_poison(p);
 }
 uint32_t verify;
 if(!io->read(io->ctx,VCP_VOTE,&verify)||(verify&VCP_MASK)!=VCP_MASK)return vcp_poison(p);
 static const uint32_t branches[3]={0x16024,0x16020,0x1601c};
 for(unsigned b=0;b<3;b++){
  bool ready=false;
  for(unsigned i=0;i<500;i++){
   uint32_t raw;if(!io->read(io->ctx,branches[b],&raw))return vcp_poison(p);
   uint32_t state=raw&0xf0000000u;
   if(state==0||state==0x20000000u){ready=true;break;}
   io->delay_us(io->ctx,1);
  }
  if(!ready)return vcp_poison(p);
 }
 p->owners|=owner;return VCP_OK;
}
/* Quiescence must include the owner's secure/transport users. Unknown PAS
 * completion must never call release. Inherited baseline votes survive forever.
 */
static inline enum vcp_result vcp_release(struct vcp_provider *p,struct vcp_io *io,uint32_t owner,bool quiesced)
{
 if(!p||!io||!io->read||!io->write||!io->delay_us||!p->registered||!vcp_owner(owner)||!(p->owners&owner)||!quiesced)return VCP_REFUSED;
 if(p->poisoned)return VCP_QUARANTINED;
 if(p->owners&~owner){p->owners&=~owner;return VCP_OK;}
 uint32_t vote;
 if(!vcp_rate_unchanged(io)||!io->read(io->ctx,VCP_VOTE,&vote)||(vote&VCP_MASK)!=VCP_MASK)return vcp_poison(p);
 if(p->baseline!=VCP_MASK){
  uint32_t next=(vote&~VCP_MASK)|p->baseline;
  if(io->write(io->ctx,VCP_VOTE,next)!=VCP_WRITE_CONFIRMED)return vcp_poison(p);
  uint32_t verify;if(!io->read(io->ctx,VCP_VOTE,&verify)||(verify&VCP_MASK)!=p->baseline)return vcp_poison(p);
 }
 p->owners=0;return VCP_OK;
}
#endif
