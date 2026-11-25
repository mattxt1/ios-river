#!/usr/bin/env python3
"""Execute pinned stock handoff/prepare/probe bodies with inert request mocks."""
import hashlib,json,pathlib,subprocess,sys
vendor,out=map(pathlib.Path,sys.argv[1:]); out.mkdir(parents=True,exist_ok=True)
p=vendor/'msm-bus/clock-rpm.c'; s=p.read_text()
def body(name):
    start=s.rfind('\n',0,s.index(name+'('))+1
    # Function return type is on same line for these exact pinned definitions.
    a=s.index('{',start); depth=1; b=a+1
    while depth:
        depth+=(s[b]=='{')-(s[b]=='}'); b+=1
    return s[start:b]
funcs='\n'.join(body(n) for n in ['clk_rpmrs_handoff_smd','to_active_sleep_khz','rpm_clk_prepare','vote_bimc'])
prefix=r'''
#include <stdint.h>
#include <stdbool.h>
#include <limits.h>
#include <assert.h>
#include <stdio.h>
#include <stddef.h>
#define DIV_ROUND_UP(n,d) (((n)+(d)-1)/(d))
#define max(a,b) ((a)>(b)?(a):(b))
#define EPROBE_DEFER 517
#define WARN(...) ((void)0)
#define MSM_RPM_CTX_ACTIVE_SET 0
struct clk {unsigned long rate;};
struct clk_rpmrs_data {int ctx_active_id;};
struct rpm_clk {struct clk c; bool branch,active_only,enabled;struct rpm_clk*peer;uint32_t rpm_key,rpm_res_type;struct clk_rpmrs_data*rpmrs_data;};
struct msm_rpm_kvp {uint32_t key;void*data;unsigned length;};
#define to_rpm_clk(c) ((struct rpm_clk*)(c))
static int rpm_clock_lock;
static void rt_mutex_lock(int*p){(void)p;}
static void rt_mutex_unlock(int*p){(void)p;}
static unsigned count,fail_call;
static uint32_t sets[8],values[8],types[8],ids[8];
static int emit(unsigned set,uint32_t type,uint32_t id,uint32_t value){unsigned i=count++;assert(i<8);sets[i]=set;types[i]=type;ids[i]=id;values[i]=value;return fail_call==count?-5:0;}
static int test_set(struct rpm_clk*r,unsigned value,unsigned set){return emit(set,r->rpm_res_type,r->rpmrs_data->ctx_active_id,value);}
#define clk_rpmrs_set_rate_active(r,v) test_set(r,v,0)
#define clk_rpmrs_set_rate_sleep(r,v) test_set(r,v,1)
static int msm_rpm_send_message_noirq(unsigned set,uint32_t type,uint32_t id,struct msm_rpm_kvp*k,unsigned n){assert(n==1&&k->length==4&&k->key==0x007a484b);return emit(set,type,id,*(uint32_t*)k->data);}
'''
main=r'''
int main(void){
 unsigned tests=0;
 for(unsigned parent=0;parent<2;parent++)for(unsigned active=0;active<2;active++){
  struct clk_rpmrs_data d={0};struct rpm_clk peer={0},r={.peer=&peer,.active_only=active,.rpmrs_data=&d};
  count=0;fail_call=0;assert(!clk_rpmrs_handoff_smd(&r));assert(r.c.rate==INT_MAX);assert(!rpm_clk_prepare(&r.c));
  assert(count==2&&sets[0]==0&&sets[1]==1&&values[0]==2147484&&values[1]==(active?0:2147484)&&r.enabled);tests++;
 }
 // An enabled higher-rate peer is preserved by max, not capped at INT_MAX Hz.
 struct clk_rpmrs_data d={0};struct rpm_clk peer={.c={3000000000UL},.enabled=true},r={.peer=&peer,.rpmrs_data=&d};
 count=0;assert(!clk_rpmrs_handoff_smd(&r));assert(!rpm_clk_prepare(&r.c));assert(values[0]==3000000&&values[1]==3000000);tests++;
 // Sleep failure invokes a lowering active rollback to the enabled peer's vote.
 peer.enabled=false;r.enabled=false;count=0;fail_call=2;assert(!rpm_clk_prepare(&r.c));assert(count==3&&values[2]==0);tests++;fail_call=0;
 r.rpm_key=0x007a484b;r.rpm_res_type=0x326b6c63;count=0;assert(!vote_bimc(&r,INT_MAX));assert(count==1&&sets[0]==0&&types[0]==0x326b6c63&&ids[0]==0&&values[0]==2147483647);tests++;
 // Normal handoff is lower than the probe, and unknown inherited uint32 votes.
 assert(2147484U<2147483647U);assert(2147483647U<UINT32_MAX);tests++;
 printf("%u extracted-stock fixtures pass; normal=2147484 raw_probe=2147483647; monotonic authority unresolved\n",tests);
}
'''
c=out/'stock_handoff.c'; c.write_text(prefix+funcs+main)
cmd=['clang','-std=c11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(c),'-o',str(out/'stock_handoff')]
subprocess.run(cmd,check=True); result=subprocess.check_output([str(out/'stock_handoff')],text=True)
paths=[p,vendor/'msm-bus/clock-rpm.h',vendor/'clock-gcc-8953.c',pathlib.Path(__file__).resolve()]
report={'passed':True,'stdout':result.strip(),'vendor_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','ordinary_parent_active_dual_khz':2147484,'early_BIMC_raw_active_khz':2147483647,'normal_handoff_guaranteed_monotonic':False,'native_active_adapter_implemented':False,'hardware_access':False,'source_sha256':{str(q):hashlib.sha256(q.read_bytes()).hexdigest() for q in paths}}
(out/'report.json').write_text(json.dumps(report,indent=2)+'\n'); print(result,end='')
