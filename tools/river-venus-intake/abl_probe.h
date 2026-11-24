/* Qualification-only bounded ABL FDT read + owned ADT marker. No target RAM access. */
#ifndef RIVER_VENUS_ABL_PROBE_H
#define RIVER_VENUS_ABL_PROBE_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#define RVP_MAGIC UINT32_C(0x56525331)
#define RVP_WORDS 16
#define RVP_LIMIT (1024u*1024u)
static inline uint32_t rvp_be(const uint8_t*p){return (uint32_t)p[0]<<24|(uint32_t)p[1]<<16|(uint32_t)p[2]<<8|p[3];}
static inline uint32_t rvp_le(const uint8_t*p){return (uint32_t)p[3]<<24|(uint32_t)p[2]<<16|(uint32_t)p[1]<<8|p[0];}
static inline bool rvp_eq(const uint8_t*p,uint32_t n,const char*s)
{uint32_t i=0;while(i<n&&s[i]&&p[i]==(uint8_t)s[i])i++;return i<n&&!s[i]&&!p[i];}
static inline bool rvp_bounds(uint32_t off,uint32_t n,uint32_t total){return off<=total&&n<=total-off;}
static inline bool rvp_overlap(uint64_t a,uint64_t n)
{return n&&a<UINT64_C(0x80800000)&&(a>=UINT64_C(0x80000000)||n>UINT64_C(0x80000000)-a);}
struct rvp_frame{uint32_t a,s,ca,cs,reg,len,size_len;bool memory,resroot,reschild,reg_seen,size_seen,ac_seen,sc_seen,child_seen;};
static inline bool rvp_regions(const uint8_t*d,uint32_t off,uint32_t len,uint32_t a,uint32_t s,bool memory,uint32_t*r)
{
 if((a!=1&&a!=2)||(s!=1&&s!=2)||!len||len%((a+s)*4))return false;
 for(uint32_t p=0;p<len;p+=(a+s)*4){uint64_t addr=rvp_be(d+off+p),size;
  if(a==2)addr=addr<<32|rvp_be(d+off+p+4);
  uint32_t q=off+p+a*4;size=rvp_be(d+q);if(s==2)size=size<<32|rvp_be(d+q+4);
  if(size>UINT64_MAX-addr)return false;
  if(memory){if(size&&addr<=UINT64_C(0x80000000)&&addr+size>=UINT64_C(0x80800000))r[5]=1;}
  else if(size){r[6]++;if(rvp_overlap(addr,size))r[7]++;}
 }return true;
}
static inline void rvp_probe(const uint8_t*d,size_t available,uint32_t*r)
{
 for(unsigned i=0;i<RVP_WORDS;i++)r[i]=0;
 r[0]=RVP_MAGIC;r[1]=1;r[2]=64;r[3]=1;r[10]=0x80000000;r[11]=0x800000;
 if(!d||available<40||rvp_be(d)!=0xd00dfeed)return;
 uint32_t total=rvp_be(d+4),os=rvp_be(d+8),ot=rvp_be(d+12),orv=rvp_be(d+16),st=rvp_be(d+32),ss=rvp_be(d+36);r[4]=total;
 if(total<40||total>available||total>RVP_LIMIT||rvp_be(d+20)<17||rvp_be(d+24)>17||os<40||ot<40||orv<40||os%4||ss%4||orv%8||!rvp_bounds(os,ss,total)||!rvp_bounds(ot,st,total))return;
 if(os<ot+st&&ot<os+ss)return;
 r[3]=2;uint32_t p=orv;
 for(unsigned count=0;;count++){
  if(count>128||!rvp_bounds(p,16,total)||(p<os+ss&&os<p+16)||(p<ot+st&&ot<p+16))return;
  uint64_t a=(uint64_t)rvp_be(d+p)<<32|rvp_be(d+p+4),n=(uint64_t)rvp_be(d+p+8)<<32|rvp_be(d+p+12);p+=16;
  if(!a&&!n)break;if(count>=128||!n||n>UINT64_MAX-a)return;r[12]++;r[6]++;if(rvp_overlap(a,n))r[7]++;
 }
 struct rvp_frame frames[64];unsigned depth=0;bool root_seen=false;uint32_t props=0;p=os;
 while(rvp_bounds(p,4,os+ss)&&r[9]<65536){uint32_t token=rvp_be(d+p);p+=4;r[9]++;
  if(token==1){if(depth>=64||(!depth&&root_seen))return;uint32_t begin=p;while(p<os+ss&&p-begin<128&&d[p])p++;if(p>=os+ss||p-begin>=128)return;
   uint32_t length=p-begin+1;p=(p+4)&~3u;if(p>os+ss)return;
   struct rvp_frame *f=&frames[depth];volatile uint8_t*z=(volatile uint8_t*)f;for(unsigned j=0;j<sizeof(*f);j++)z[j]=0;
   f->a=depth?frames[depth-1].ca:2;f->s=depth?frames[depth-1].cs:1;f->ca=f->a;f->cs=f->s;
   if(depth)frames[depth-1].child_seen=true;else{if(length!=1)return;root_seen=true;}
   f->resroot=depth==1&&rvp_eq(d+begin,length,"reserved-memory");f->reschild=depth&&frames[depth-1].resroot;
   depth++;
  }else if(token==2){if(!depth)return;struct rvp_frame*f=&frames[depth-1];
   if(f->memory){if(depth!=2||!f->reg_seen||!rvp_regions(d,f->reg,f->len,f->a,f->s,true,r))return;}
   if(f->reschild){if(f->reg_seen){if(!rvp_regions(d,f->reg,f->len,f->a,f->s,false,r))return;}else if(f->size_seen){if(f->size_len!=f->s*4)return;r[8]++;}}
   depth--;
  }else if(token==3){if(!depth||!rvp_bounds(p,8,os+ss)||props++>=32768)return;struct rvp_frame*f=&frames[depth-1];if(f->child_seen)return;
   uint32_t len=rvp_be(d+p),no=rvp_be(d+p+4);p+=8;if(no>=st||!rvp_bounds(p,len,os+ss))return;
   uint32_t np=ot+no,ne=np;while(ne<ot+st&&ne-np<128&&d[ne])ne++;if(ne>=ot+st||ne-np>=128)return;uint32_t nl=ne-np+1;
   if((depth==1||f->resroot)&&rvp_eq(d+np,nl,"#address-cells")){if(f->ac_seen||len!=4)return;f->ac_seen=true;f->ca=rvp_be(d+p);if(f->ca!=1&&f->ca!=2)return;}
   if((depth==1||f->resroot)&&rvp_eq(d+np,nl,"#size-cells")){if(f->sc_seen||len!=4)return;f->sc_seen=true;f->cs=rvp_be(d+p);if(f->cs!=1&&f->cs!=2)return;}
   if(rvp_eq(d+np,nl,"reg")){if(f->reg_seen)return;f->reg_seen=true;f->reg=p;f->len=len;}
   if(rvp_eq(d+np,nl,"size")){if(f->size_seen)return;f->size_seen=true;f->size_len=len;}
   if(rvp_eq(d+np,nl,"device_type")&&rvp_eq(d+p,len,"memory"))f->memory=true;
   if(f->resroot&&rvp_eq(d+np,nl,"ranges")&&len)return;
   p=(p+len+3)&~3u;if(p>os+ss)return;
  }else if(token==4)continue;
  else if(token==9){if(depth||!root_seen)return;r[3]=0;r[13]=1;r[14]=r[5]&&!r[7];return;}
  else return;
 }
}
/* Entire ADT validated before the only write: one preallocated zero64-byte
 * /chosen/RiverVenusReservationCheck slot in our OWN copied ADT. */
struct rvp_adt_scan{uint32_t nodes,props,slot;};
static inline bool rvp_adt_node(const uint8_t*d,uint32_t total,uint32_t*p,unsigned depth,struct rvp_adt_scan*s)
{
 if(depth>=32||s->nodes++>=2048||!rvp_bounds(*p,8,total))return false;
 uint32_t np=rvp_le(d+*p),nc=rvp_le(d+*p+4);*p+=8;if(np>4096||nc>2048)return false;
 bool chosen=false,name_seen=false;uint32_t candidate=0;
 for(uint32_t i=0;i<np;i++){
  if(s->props++>=32768||!rvp_bounds(*p,36,total))return false;
  uint32_t no=*p,raw=rvp_le(d+*p+32),len=raw&0x7fffffff;*p+=36;
  uint32_t end=no;while(end<no+32&&d[end])end++;if(end==no+32||!rvp_bounds(*p,len,total))return false;
  if(rvp_eq(d+no,end-no+1,"name")){if(name_seen)return false;name_seen=true;chosen=depth==1&&rvp_eq(d+*p,len,"chosen");}
  if(rvp_eq(d+no,end-no+1,"RiverVenusReservationCheck")){if(candidate||raw!=64)return false;candidate=*p;}
  *p=(*p+len+3)&~3u;if(*p>total)return false;
 }
 if(chosen&&candidate){if(s->slot)return false;s->slot=candidate;}
 for(uint32_t i=0;i<nc;i++)if(!rvp_adt_node(d,total,p,depth+1,s))return false;
 return true;
}
static inline bool rvp_patch_adt(uint8_t*d,uint32_t total,const uint32_t*r)
{
 if(!d||!r||total>RVP_LIMIT)return false;
 uint32_t pos=0;struct rvp_adt_scan s={0};if(!rvp_adt_node(d,total,&pos,0,&s)||pos!=total||!s.slot)return false;
 for(unsigned i=0;i<64;i++)if(d[s.slot+i])return false;
 for(unsigned i=0;i<RVP_WORDS;i++)for(unsigned j=0;j<4;j++)d[s.slot+i*4+j]=(uint8_t)(r[i]>>(j*8));
 return true;
}
#endif
