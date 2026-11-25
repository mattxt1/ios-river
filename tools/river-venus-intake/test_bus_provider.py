#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent
stock=(a.source/'msm-bus/msm_bus_arb_adhoc.c').read_text()
def extract(name):
 start=stock.index('\n',stock.index(name+'('));start=stock.rfind('\n',0,stock.index(name+'('))+1;brace=stock.index('{',start);depth=1;i=brace+1
 while depth:
  depth+=(stock[i]=='{')-(stock[i]=='}');i+=1
 return stock[start:i]+'\n'
stockfuncs=extract('msm_bus_div64')+extract('legacy_agg_scheme')
c=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "bus_provider.h"
#include "bus_aggregate.h"
#define WARN(...) ((void)0)
#define MSM_BUS_WARN(...) ((void)0)
#define do_div(n,b) ((n)/=(b))
#define max(a,b) ((a)>(b)?(a):(b))
struct util {uint32_t util_fact;};
struct params {struct util *util_levels;unsigned num_util_levels,vrail_comp,num_aggports,buswidth;};
struct info {struct params agg_params;int id;};
struct bw {uint64_t sum_ab,max_ib;unsigned vrail_used,util_used;};
struct msm_bus_node_device_type {struct info *node_info;struct bw node_bw[2];};
'''+stockfuncs+r'''
struct mock {unsigned count;unsigned route[8];bool enable[8];enum vbp_outcome outcome[8];};
static enum vbp_outcome set(void*v,unsigned i,struct vbp_request r,bool on){struct mock*m=v;assert(m->count<8&&i<2);assert(r.dst==512&&!r.active_only);if(i==0)assert(r.src==63&&!r.ab&&r.ib==304000000);else assert(r.src==55&&r.ab==393600000&&r.ib==3936000000ULL);unsigned n=m->count++;m->route[n]=i;m->enable[n]=on;return m->outcome[n];}
static void init(struct vbp_provider*p,struct vbp_backend*b,struct mock*m){*p=(struct vbp_provider){0};*m=(struct mock){0};*b=(struct vbp_backend){m,set,true,true,true,true};assert(vbp_register(p,b));}
int main(void){unsigned cases=0;struct vbp_provider p;struct vbp_backend b;struct mock m;
 for(unsigned n=0;n<32;n++){init(&p,&b,&m);uint32_t owner=1u<<n;assert(vbp_acquire(&p,&b,owner)==VBP_OK&&p.active_clients==3&&p.owners==owner&&m.count==2);assert(m.route[0]==0&&m.route[1]==1&&m.enable[0]&&m.enable[1]);assert(vbp_acquire(&p,&b,owner)==VBP_REFUSED);assert(vbp_release(&p,&b,owner,false)==VBP_REFUSED);assert(vbp_release(&p,&b,owner,true)==VBP_OK&&p.active_clients==0&&!p.owners&&m.count==4);assert(m.route[2]==1&&m.route[3]==0&&!m.enable[2]&&!m.enable[3]);cases++;}
 for(unsigned mask=0;mask<16;mask++){init(&p,&b,&m);p=(struct vbp_provider){0};b.graph_and_ids_verified=(mask&1)!=0;b.shared_aggregation_owned=(mask&2)!=0;b.clocks_regulators_qos_owned=(mask&4)!=0;b.context_and_ack_contract_verified=(mask&8)!=0;assert(vbp_register(&p,&b)==(mask==15)&&!m.count);cases++;}
 init(&p,&b,&m);assert(vbp_acquire(&p,&b,1)==VBP_OK&&vbp_acquire(&p,&b,2)==VBP_OK&&m.count==2);assert(vbp_release(&p,&b,1,true)==VBP_OK&&m.count==2&&p.owners==2);assert(vbp_release(&p,&b,2,true)==VBP_OK&&m.count==4);cases++;
 for(unsigned where=0;where<2;where++)for(int result=1;result<=3;result++){init(&p,&b,&m);m.outcome[where]=(enum vbp_outcome)result;enum vbp_result want=result==VBP_REJECTED_UNCHANGED?VBP_FAILED_CLEAN:VBP_QUARANTINED;assert(vbp_acquire(&p,&b,1)==want);if(want==VBP_FAILED_CLEAN)assert(!p.active_clients&&!p.owners&&m.count==(where?3u:1u));else {unsigned before=m.count;assert(p.poisoned&&vbp_acquire(&p,&b,2)==VBP_QUARANTINED&&m.count==before);}cases++;}
 for(int result=1;result<=2;result++){init(&p,&b,&m);m.outcome[1]=VBP_REJECTED_UNCHANGED;m.outcome[2]=(enum vbp_outcome)result;assert(vbp_acquire(&p,&b,1)==VBP_QUARANTINED&&p.active_clients==1&&m.count==3);cases++;}
 for(unsigned where=2;where<4;where++)for(int result=1;result<=2;result++){init(&p,&b,&m);assert(vbp_acquire(&p,&b,1)==VBP_OK);m.outcome[where]=(enum vbp_outcome)result;assert(vbp_release(&p,&b,1,true)==VBP_QUARANTINED&&p.owners==1&&p.active_clients==(where==2?3u:1u));unsigned before=m.count;assert(vbp_release(&p,&b,1,true)==VBP_QUARANTINED&&m.count==before);cases++;}
 init(&p,&b,&m);p.busy=true;assert(vbp_acquire(&p,&b,1)==VBP_REFUSED&&!m.count);cases++;
 struct vba_vote votes[8];uint64_t seed=42;
 for(unsigned t=0;t<100000;t++){
  uint64_t sum=0,ib=0;unsigned count=t%9;
  for(unsigned i=0;i<count;i++){seed=seed*6364136223846793005ULL+1;votes[i]=(struct vba_vote){seed%1000000000,(seed>>32)%1000000000};sum+=votes[i].ab;if(votes[i].ib>ib)ib=votes[i].ib;}
  struct util fu={t%2?100:153},nu={100+(t%7)};
  struct info fi={.agg_params={.util_levels=&fu,.num_util_levels=1,.vrail_comp=100}};
  struct info ni={.agg_params={.util_levels=&nu,.num_util_levels=t%2,.vrail_comp=t%3?0:90,.num_aggports=1+t%4,.buswidth=1+t%16}};
  struct msm_bus_node_device_type fab={.node_info=&fi},node={.node_info=&ni,.node_bw={{.sum_ab=sum,.max_ib=ib}}};
  unsigned util=ni.agg_params.num_util_levels?nu.util_fact:fu.util_fact,vrail=ni.agg_params.vrail_comp?ni.agg_params.vrail_comp:100;
  struct vba_result out;assert(vba_aggregate(votes,count,util,vrail,ni.agg_params.num_aggports,ni.agg_params.buswidth,&out));assert(out.sum_ab==sum&&out.max_ib==ib&&out.clock_hz==legacy_agg_scheme(&node,&fab,0));cases++;
 }
 struct vba_result out={123,456,789},saved=out;struct vba_vote overflow[]={{UINT64_MAX,0},{1,0}};
 assert(!vba_aggregate(overflow,2,100,100,1,8,&out)&&!memcmp(&out,&saved,sizeof(out)));cases++;
 overflow[0]=(struct vba_vote){UINT64_MAX,0};assert(!vba_aggregate(overflow,1,153,100,1,8,&out));cases++;
 overflow[0]=(struct vba_vote){0,UINT64_MAX};assert(!vba_aggregate(overflow,1,100,90,1,8,&out));cases++;
 assert(!vba_aggregate(NULL,1,100,100,1,8,&out)&&!vba_aggregate(NULL,0,100,100,1,0,&out)&&!vba_aggregate(NULL,0,100,0,1,8,&out));cases+=3;
 printf("%u bus provider/stock differential cases pass; mock backend only\n",cases);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip());(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'stock_extracted_functions':['msm_bus_div64','legacy_agg_scheme'],'native_backend':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [a.source/'msm-bus/msm_bus_arb_adhoc.c',here/'bus_provider.h',here/'bus_aggregate.h',Path(__file__)]}},indent=2)+'\n')
