/* Bounded, isolated one-KVP RPM command engine. No native transport installed.
 * Caller holds the shared channel/ID broker lock. Callbacks must be bounded.
 */
#ifndef RIVER_VENUS_RPM_COMMAND_H
#define RIVER_VENUS_RPM_COMMAND_H
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#define VRPM_MAX_PACKET 128u
#define VRPM_POLL_LIMIT 64u
struct vrpm_command {unsigned version,set;uint32_t type,id,key;unsigned width;uint64_t value;};
struct vrpm_packet {uint8_t data[44];size_t len;};
static inline void vrpm_put(uint8_t*p,uint32_t v){for(unsigned i=0;i<4;i++)p[i]=(uint8_t)(v>>(8*i));}
static inline uint32_t vrpm_get(const uint8_t*p){return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
/* Caller must resolve/own graph resource IDs and bytes/s versus clock kHz. */
static inline bool vrpm_encode(struct vrpm_command c,uint32_t msg,struct vrpm_packet*out)
{
 if(!out||c.version>1||c.set>1||!c.type||!c.key||(c.width!=4&&c.width!=8)||msg<2||
  (c.width==4&&c.value>UINT32_MAX)||(c.version==1&&c.id>0xfff))return false;
 struct vrpm_packet p={{0},0};unsigned data=8+c.width,header=c.version?16:28;
 if(!c.version){vrpm_put(p.data,0x716572);vrpm_put(p.data+4,data+20);vrpm_put(p.data+8,msg);vrpm_put(p.data+12,c.set);vrpm_put(p.data+16,c.type);vrpm_put(p.data+20,c.id);vrpm_put(p.data+24,data);}
 else{vrpm_put(p.data,0x01000000u|(data+12));vrpm_put(p.data+4,msg);vrpm_put(p.data+8,c.type);vrpm_put(p.data+12,(c.set<<28)|(c.id<<16)|data);}
 vrpm_put(p.data+header,c.key);vrpm_put(p.data+header+4,c.width);vrpm_put(p.data+header+8,(uint32_t)c.value);
 if(c.width==8)vrpm_put(p.data+header+12,(uint32_t)(c.value>>32));
 p.len=header+data;*out=p;return true;
}
/* Exact v0 source consumes these fields but does not prove their literals.
 * Native registration must qualify this envelope from trusted ABI/evidence.
 * Do not guess a service or msg-ID KVP key from the outbound request format.
 */
struct vrpm_v0_envelope {bool qualified;uint32_t service,msg_id_key;};
enum vrpm_ack {VRPM_ACK_SUCCESS,VRPM_ACK_NACK,VRPM_ACK_OTHER,VRPM_ACK_MALFORMED,VRPM_ACK_UNQUALIFIED};
static inline enum vrpm_ack vrpm_parse_ack(unsigned version,struct vrpm_v0_envelope v0,uint32_t msg,const uint8_t*p,size_t n,uint32_t*remote_error)
{
 if(!p||!remote_error||msg<2||version>1||n>VRPM_MAX_PACKET)return VRPM_ACK_MALFORMED;
 if(!version){
  if(!v0.qualified)return VRPM_ACK_UNQUALIFIED;
  if(n<20||vrpm_get(p+4)!=n-8||vrpm_get(p)!=v0.service||vrpm_get(p+8)!=v0.msg_id_key||vrpm_get(p+12)!=4)return VRPM_ACK_MALFORMED;
  if(vrpm_get(p+16)!=msg)return VRPM_ACK_OTHER;
  if(n==20)return VRPM_ACK_SUCCESS;
  /* Stock v0 error text semantics are not atomic-rejection proof. */
  return VRPM_ACK_NACK;
 }
 if(n<8)return VRPM_ACK_MALFORMED;
 uint32_t h=vrpm_get(p);unsigned type=(h>>16)&255;
 if((h>>24)!=1||(h&65535)!=n-4||(type!=3&&type!=4))return VRPM_ACK_MALFORMED;
 if((type==3&&n!=8)||(type==4&&n!=12))return VRPM_ACK_MALFORMED;
 if(vrpm_get(p+4)!=msg)return VRPM_ACK_OTHER;
 if(type==3)return VRPM_ACK_SUCCESS;
 *remote_error=vrpm_get(p+8);return VRPM_ACK_NACK;
}
enum vrpm_send {VRPM_SENT,VRPM_NOT_SENT,VRPM_SEND_UNKNOWN};
enum vrpm_receive {VRPM_NO_FRAME,VRPM_FRAME,VRPM_RX_ERROR};
enum vrpm_result {VRPM_REFUSED,VRPM_CONFIRMED_ACK,VRPM_CONFIRMED_NOT_SENT,VRPM_UNCERTAIN,VRPM_REMOTE_NACK,VRPM_BUFFERED_LOCAL};
struct vrpm_transport {
 void *ctx;
 enum vrpm_send(*send)(void*,const uint8_t*,size_t);
 /* Shared demux must retain/dispatch other clients' packets; no FIFO purging. */
 enum vrpm_receive(*poll_owned)(void*,uint32_t,uint8_t*,size_t,size_t*);
 void(*delay_us)(void*,unsigned);
 bool channel_owned,format_verified,ids_exclusive,callbacks_bounded;
 struct vrpm_v0_envelope v0;
};
/* IDs are never reused or wrapped in this broker. It cannot coexist with the
 * existing private XNU counters; all writers and channel incarnation must join.
 */
struct vrpm_broker {uint32_t next_id;bool registered,poisoned;};
struct vrpm_transaction {bool consumed;enum vrpm_result result;uint32_t msg_id,remote_error;unsigned polls;};
static inline bool vrpm_transport_valid(const struct vrpm_transport*t,unsigned version)
{return t&&t->send&&t->poll_owned&&t->delay_us&&t->channel_owned&&t->format_verified&&t->ids_exclusive&&t->callbacks_bounded&&(version==1||(version==0&&t->v0.qualified));}
static inline enum vrpm_result vrpm_execute(struct vrpm_broker*b,struct vrpm_transaction*x,struct vrpm_transport*t,struct vrpm_command c)
{
 if(!b||!x||x->consumed||!b->registered||b->poisoned||b->next_id<2||!vrpm_transport_valid(t,c.version))return VRPM_REFUSED;
 struct vrpm_packet p;if(!vrpm_encode(c,b->next_id,&p))return VRPM_REFUSED;
 x->consumed=true;x->msg_id=b->next_id;x->result=VRPM_UNCERTAIN;x->polls=0;x->remote_error=0;
 if(b->next_id==UINT32_MAX)b->next_id=0;else b->next_id++;
 enum vrpm_send sent=t->send(t->ctx,p.data,p.len);
 if(sent==VRPM_NOT_SENT){x->result=VRPM_CONFIRMED_NOT_SENT;return x->result;}
 if(sent!=VRPM_SENT){b->poisoned=true;return x->result;}
 for(unsigned i=0;i<VRPM_POLL_LIMIT;i++){
  uint8_t buf[VRPM_MAX_PACKET];size_t n=0;x->polls++;
  enum vrpm_receive got=t->poll_owned(t->ctx,x->msg_id,buf,sizeof(buf),&n);
  if(got==VRPM_FRAME){
   enum vrpm_ack ack=vrpm_parse_ack(c.version,t->v0,x->msg_id,buf,n,&x->remote_error);
   if(ack==VRPM_ACK_SUCCESS){x->result=VRPM_CONFIRMED_ACK;return x->result;}
   if(ack==VRPM_ACK_NACK){x->result=VRPM_REMOTE_NACK;b->poisoned=true;return x->result;}
   if(ack!=VRPM_ACK_OTHER){b->poisoned=true;return x->result;}
  }else if(got!=VRPM_NO_FRAME){b->poisoned=true;return x->result;}
  t->delay_us(t->ctx,1000);
 }
 b->poisoned=true;return x->result;
}
/* Stock sleep-set buffering is LOCAL state only, not an acknowledged command.
 * No ID is assigned and no transport callback is invoked by this function.
 * Actual flush requires vrpm_execute and secure/global sleep coordination.
 */
struct vrpm_sleep_slot {bool occupied,quarantined,flushing;struct vrpm_command command;};
static inline enum vrpm_result vrpm_buffer_sleep(struct vrpm_sleep_slot*s,struct vrpm_command c)
{
 struct vrpm_packet check;if(!s||s->quarantined||s->flushing||c.set!=1||!vrpm_encode(c,2,&check))return VRPM_REFUSED;
 if(s->occupied&&(s->command.version!=c.version||s->command.type!=c.type||s->command.id!=c.id||s->command.key!=c.key||s->command.width!=c.width))return VRPM_REFUSED;
 s->occupied=true;s->command=c;return VRPM_BUFFERED_LOCAL;
}
static inline enum vrpm_result vrpm_flush_sleep(struct vrpm_sleep_slot*s,struct vrpm_broker*b,struct vrpm_transaction*x,struct vrpm_transport*t)
{
 if(!s||!s->occupied||s->quarantined||s->flushing)return VRPM_REFUSED;
 s->flushing=true;enum vrpm_result r=vrpm_execute(b,x,t,s->command);s->flushing=false;
 if(r==VRPM_CONFIRMED_ACK)s->occupied=false;
 if(r==VRPM_UNCERTAIN||r==VRPM_REMOTE_NACK)s->quarantined=true;
 return r;
}
#endif
