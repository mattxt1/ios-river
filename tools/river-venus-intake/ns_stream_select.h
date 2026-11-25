/* Pure read-only interpretation of a qualified APPS static SMMU snapshot.
 * No MMIO, allocation, bank programming or ownership grant occurs here.
 */
#ifndef RIVER_VENUS_NS_STREAM_SELECT_H
#define RIVER_VENUS_NS_STREAM_SELECT_H
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#define VNS_MAX_GROUPS 255u
#define VNS_SIDS 19u
static const uint16_t vns_ids[VNS_SIDS]={0x800,0x801,0x807,0x808,0x809,0x80a,0x80b,0x80c,0x80d,0x80e,0x80f,0x810,0x811,0x821,0x828,0x829,0x82c,0x82d,0x831};
struct vns_entry {uint32_t smr,s2cr;};
struct vns_snapshot {
 uint32_t id0,id1;const struct vns_entry *entries;size_t count;
 bool board_identity_verified,powered_read_access_verified,complete,brackets_equal;
};
enum vns_status {VNS_UNAVAILABLE,VNS_CANDIDATE,VNS_BAD_SNAPSHOT,VNS_MISSING,
 VNS_OVERLAP,VNS_NON_TRANSLATING,VNS_SPLIT_CB,VNS_SHARED_STREAM,VNS_SHARED_CB};
struct vns_result {enum vns_status status;uint32_t cb,groups,page_shift;unsigned selected_count;
 uint64_t selected[4];bool context_owner_verified,mapping_allowed;};
static inline bool vns_match(uint32_t smr,uint16_t sid)
{return (smr&0x80000000u)&&!(((uint16_t)smr^sid)&~((smr>>16)&0x7fffu));}
/* Mirrors the stock containment/overlap relation; never chooses a free SMR. */
static inline int vns_existing_slot(const struct vns_entry*e,size_t n,uint16_t id,uint16_t mask)
{
 if(!e||n>VNS_MAX_GROUPS||mask>0x7fff)return -3;
 int found=-1;
 for(size_t i=0;i<n;i++){
  if(!(e[i].smr&0x80000000u))continue;
  uint32_t em=(e[i].smr>>16)&0x7fff,ei=(uint16_t)e[i].smr;
  if((mask&em)==mask&&!((id^ei)&~em)){
   if(found>=0)return -2;found=(int)i;
  }else if(!((id^ei)&~(em|mask)))return -2;
 }
 return found;
}
static inline struct vns_result vns_select(const struct vns_snapshot*s)
{
 struct vns_result r={.status=VNS_UNAVAILABLE,.cb=UINT32_MAX};
 if(!s||!s->board_identity_verified||!s->powered_read_access_verified||!s->complete||!s->brackets_equal)return r;
 r.status=VNS_BAD_SNAPSHOT;r.groups=s->id0&255u;r.page_shift=(s->id1&0x80000000u)?16:12;
 unsigned cbs=s->id1&255u,s2cbs=(s->id1>>16)&255u;
 uint32_t window=(1u<<(((s->id1>>28)&7)+1))*(2u<<r.page_shift);
 if(!s->entries||!(s->id0&(1u<<27))||!r.groups||s->count!=r.groups||!cbs||cbs>128||s2cbs>cbs||window!=0x40000u||((uint64_t)cbs<<r.page_shift)>window/2)return r;
 for(unsigned sid=0;sid<VNS_SIDS;sid++){
  int match=-1;
  for(size_t i=0;i<s->count;i++)if(vns_match(s->entries[i].smr,vns_ids[sid])){
   if(match>=0){r.status=VNS_OVERLAP;return r;}match=(int)i;
  }
  if(match<0){r.status=VNS_MISSING;return r;}
  uint32_t s2=s->entries[match].s2cr,type=(s2>>16)&3,cb=s2&255;
  if(type!=0){r.status=VNS_NON_TRANSLATING;return r;}
  if(cb>=cbs)return r;
  if(r.cb!=UINT32_MAX&&r.cb!=cb){r.status=VNS_SPLIT_CB;return r;}r.cb=cb;
  uint64_t bit=1ULL<<((unsigned)match&63);
  if(!(r.selected[(unsigned)match/64]&bit)){r.selected[(unsigned)match/64]|=bit;r.selected_count++;}
 }
 for(size_t i=0;i<s->count;i++){
  const struct vns_entry*e=&s->entries[i];if(!(e->smr&0x80000000u))continue;
  bool selected=(r.selected[i/64]&(1ULL<<(i&63)))!=0;
  if(selected){
   unsigned matches=0,bits=0;uint32_t mask=(e->smr>>16)&0x7fff;
   for(unsigned j=0;j<VNS_SIDS;j++)matches+=vns_match(e->smr,vns_ids[j]);
   for(unsigned j=0;j<15;j++)bits+=(mask>>j)&1u;
   if(matches!=(1u<<bits)){r.status=VNS_SHARED_STREAM;return r;}
  }else if(((e->s2cr>>16)&3)==0&&(e->s2cr&255)==r.cb){r.status=VNS_SHARED_CB;return r;}
 }
 /* Candidate geometry only. Static secure-managed CB access and ownership
  * cannot be inferred from a label, a translating entry or a CB index. */
 r.status=VNS_CANDIDATE;return r;
}
#endif
