#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess,re
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent
stock=(a.source/'msm-bus/rpm-smd.c').read_text()
def extract(name):
 m=re.search(r'^(?:static )?(?:inline )?(?:void|uint32_t) '+name+r'\(',stock,re.M);assert m,name
 start=m.start();brace=stock.index('{',start);depth=1;i=brace+1
 while depth:depth+=(stock[i]=='{')-(stock[i]=='}');i+=1
 return stock[start:i]+'\n'
constants='\n'.join(l for l in stock.splitlines() if l.startswith('#define RPM_') and not l.startswith('#define RPM_HDR_SIZE'))+'\n'
structs=stock[stock.index('struct rpm_v0_hdr {'):stock.index('struct msm_rpm_ack_msg_v0 {')]
funcs=''.join(extract(n) for n in ['set_offset_value','set_msg_ver','set_req_len','set_msg_type','set_rsc_id','set_data_len','set_set_type','set_msg_id','set_rsc_type'])
c=r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "rpm_command.h"
#define GENMASK(hi,lo) ((UINT32_MAX>>(31-(hi)))&(UINT32_MAX<<(lo)))
#define CLEAR_FIELD(offset,size) (~GENMASK((offset)+(size)-1,(offset)))
enum msm_rpm_set {ACTIVE,SLEEP};enum {RPM_MSG_V0_FMT,RPM_MSG_V1_FMT};enum {RPM_V1_REQUEST_SERVICE};
static unsigned rpm_msg_fmt_ver;static const uint32_t msm_rpm_request_service_v1[]={0x716572};
'''+constants+structs+funcs+r'''
static void stock_encode(struct vrpm_command c,uint32_t id,struct vrpm_packet*out){union {uint64_t align;uint8_t b[48];}u={0};rpm_msg_fmt_ver=c.version;char *b=(char*)u.b;unsigned h=c.version?16:28,d=8+c.width;set_set_type(b,c.set);set_rsc_type(b,c.type);set_rsc_id(b,c.id);set_data_len(b,d);set_msg_type(b,0);set_req_len(b,d+h-(c.version?4:8));set_msg_ver(b,c.version);set_msg_id(b,id);memcpy(u.b+h,&c.key,4);memcpy(u.b+h+4,&c.width,4);memcpy(u.b+h+8,&c.value,c.width);out->len=h+d;memcpy(out->data,u.b,out->len);}
/* This synthetic v0 envelope is NOT evidence of River reply constants. */
static const struct vrpm_v0_envelope envelope={true,0x12345678,0x98765432};
static size_t ack(unsigned ver,uint32_t id,bool nack,uint8_t*b){memset(b,0,128);if(!ver){vrpm_put(b,envelope.service);vrpm_put(b+4,nack?16:12);vrpm_put(b+8,envelope.msg_id_key);vrpm_put(b+12,4);vrpm_put(b+16,id);if(nack)vrpm_put(b+20,99);return nack?24:20;}vrpm_put(b,0x01000000|((nack?4u:3u)<<16)|(nack?8u:4u));vrpm_put(b+4,id);if(nack)vrpm_put(b+8,99);return nack?12:8;}
struct mock {unsigned sends,polls,delays,version;int mode;uint32_t id;};
static enum vrpm_send send(void*v,const uint8_t*p,size_t n){struct mock*m=v;m->sends++;assert(n==40||n==28);m->id=vrpm_get(p+(m->version?4:8));return m->mode==1?VRPM_NOT_SENT:m->mode==2?VRPM_SEND_UNKNOWN:VRPM_SENT;}
static enum vrpm_receive poll(void*v,uint32_t id,uint8_t*p,size_t cap,size_t*n){struct mock*m=v;assert(cap==128&&id==m->id);m->polls++;if(m->mode==3)return VRPM_NO_FRAME;if(m->mode==4)return VRPM_RX_ERROR;*n=ack(m->version,id,m->mode==5,p);if(m->mode==6)*n=1;if(m->mode==7||m->mode==8){if(m->mode==7||m->polls<3)*n=ack(m->version,id+1,false,p);}if(m->mode==9)*n=129;return VRPM_FRAME;}
static void delay(void*v,unsigned us){struct mock*m=v;assert(us==1000);m->delays++;}
static struct vrpm_command command(unsigned v,unsigned set){return (struct vrpm_command){v,set,0x1234,9,0x5678,4,123};}
static void init(struct vrpm_broker*b,struct vrpm_transaction*x,struct vrpm_transport*t,struct mock*m,unsigned v){*m=(struct mock){.version=v};*b=(struct vrpm_broker){2,true,false};*x=(struct vrpm_transaction){0};*t=(struct vrpm_transport){m,send,poll,delay,true,true,true,true,envelope};}
int main(void){unsigned cases=0;uint64_t seed=77;
 for(unsigned i=0;i<100000;i++){seed=seed*6364136223846793005ULL+1;unsigned width=i%2?4:8;struct vrpm_command c={(i/2)%2,i%3?1:0,(uint32_t)seed|1,(uint32_t)(seed>>32)&0xfff,(uint32_t)(seed>>16)|1,width,width==4?(uint32_t)seed:seed};struct vrpm_packet ours,ref;assert(vrpm_encode(c,2+i,&ours));stock_encode(c,2+i,&ref);assert(ours.len==ref.len&&!memcmp(ours.data,ref.data,ours.len));cases++;}
 struct vrpm_broker b;struct vrpm_transaction x;struct vrpm_transport t;struct mock m;
 for(unsigned v=0;v<2;v++)for(int mode=0;mode<10;mode++){init(&b,&x,&t,&m,v);m.mode=mode;enum vrpm_result want=mode==0||mode==8?VRPM_CONFIRMED_ACK:mode==1?VRPM_CONFIRMED_NOT_SENT:mode==5?VRPM_REMOTE_NACK:VRPM_UNCERTAIN;assert(vrpm_execute(&b,&x,&t,command(v,0))==want&&m.sends==1);assert(b.poisoned==(want==VRPM_UNCERTAIN||want==VRPM_REMOTE_NACK));if(mode==3||mode==7)assert(m.polls==64&&m.delays==64);unsigned calls=m.sends+m.polls;assert(vrpm_execute(&b,&x,&t,command(v,0))==VRPM_REFUSED&&m.sends+m.polls==calls&&x.result==want);cases++;}
 for(unsigned v=0;v<2;v++)for(unsigned mask=0;mask<16;mask++){init(&b,&x,&t,&m,v);t.channel_owned=mask&1;t.format_verified=mask&2;t.ids_exclusive=mask&4;t.callbacks_bounded=mask&8;assert(vrpm_execute(&b,&x,&t,command(v,0))==(mask==15?VRPM_CONFIRMED_ACK:VRPM_REFUSED));if(mask!=15)assert(!m.sends&&!x.consumed);cases++;}
 init(&b,&x,&t,&m,0);t.v0.qualified=false;assert(vrpm_execute(&b,&x,&t,command(0,0))==VRPM_REFUSED&&!m.sends);cases++;
 init(&b,&x,&t,&m,1);b.next_id=UINT32_MAX;assert(vrpm_execute(&b,&x,&t,command(1,0))==VRPM_CONFIRMED_ACK&&!b.next_id);x=(struct vrpm_transaction){0};assert(vrpm_execute(&b,&x,&t,command(1,0))==VRPM_REFUSED&&m.sends==1);cases++;
 for(unsigned v=0;v<2;v++){uint8_t data[128];size_t n=ack(v,2,false,data);uint32_t error=0;for(size_t cut=0;cut<n;cut++){assert(vrpm_parse_ack(v,envelope,2,data,cut,&error)==VRPM_ACK_MALFORMED);cases++;}assert(vrpm_parse_ack(v,envelope,3,data,n,&error)==VRPM_ACK_OTHER);cases++;}
 for(unsigned v=0;v<2;v++)for(unsigned n=0;n<=128;n++){uint8_t data[128];for(unsigned i=0;i<128;i++){seed=seed*6364136223846793005ULL+1;data[i]=(uint8_t)(seed>>32);}uint32_t error=0;(void)vrpm_parse_ack(v,envelope,2,data,n,&error);cases++;}
 for(unsigned v=0;v<2;v++){init(&b,&x,&t,&m,v);struct vrpm_sleep_slot s={0};struct vrpm_command c=command(v,1);assert(vrpm_buffer_sleep(&s,c)==VRPM_BUFFERED_LOCAL&&!m.sends&&b.next_id==2);c.value=456;assert(vrpm_buffer_sleep(&s,c)==VRPM_BUFFERED_LOCAL&&s.command.value==456);assert(vrpm_flush_sleep(&s,&b,&x,&t)==VRPM_CONFIRMED_ACK&&!s.occupied&&m.sends==1);cases++;}
 init(&b,&x,&t,&m,0);m.mode=3;struct vrpm_sleep_slot s={0};assert(vrpm_buffer_sleep(&s,command(0,1))==VRPM_BUFFERED_LOCAL);assert(vrpm_flush_sleep(&s,&b,&x,&t)==VRPM_UNCERTAIN&&s.quarantined);assert(vrpm_buffer_sleep(&s,command(0,1))==VRPM_REFUSED&&m.sends==1);cases++;
 struct vrpm_packet pkt,saved;memset(&pkt,0xa5,sizeof(pkt));saved=pkt;struct vrpm_command c=command(1,0);c.id=4096;assert(!vrpm_encode(c,2,&pkt)&&!memcmp(&pkt,&saved,sizeof(pkt)));c=command(0,0);c.width=3;assert(!vrpm_encode(c,2,&pkt));assert(!vrpm_encode(command(0,0),1,&pkt));cases+=3;
 printf("%u RPM command/ACK cases pass;100000 exact stock setter comparisons; mock transport only\n",cases);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip());(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'v0_envelope':'synthetic fixture only; River constants unqualified','native_transport':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [a.source/'msm-bus/rpm-smd.c',here/'rpm_command.h',Path(__file__)]}},indent=2)+'\n')
