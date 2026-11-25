#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re,subprocess
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent
arb=(a.source/'msm-bus/msm_bus_arb_adhoc.c').read_text();fabric=(a.source/'msm-bus/msm_bus_fabric_adhoc.c').read_text()
def extract(text,name):
 m=re.search(r'^(?:static )?(?:int|uint64_t) '+name+r'\(',text,re.M);assert m,name
 brace=text.index('{',m.end());i=brace+1;depth=1
 while depth:depth+=(text[i]=='{')-(text[i]=='}');i+=1
 return text[m.start():i]+'\n'
functions=extract(arb,'msm_bus_div64')+extract(arb,'legacy_agg_scheme')+extract(fabric,'msm_bus_agg_fab_clks')
c=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "vidc_fabric_plan.h"
#define WARN(...) ((void)0)
#define MSM_BUS_WARN(...) ((void)0)
#define do_div(n,b) ((n)/=(b))
#define max(a,b) ((a)>(b)?(a):(b))
#define NUM_CTX 2
struct util {unsigned util_fact;};struct params {struct util*util_levels;unsigned num_util_levels,vrail_comp,num_aggports,buswidth;};struct info{struct params agg_params;int id;};
struct bw{uint64_t sum_ab,max_ib,cur_clk_hz;unsigned vrail_used,util_used;};
struct msm_bus_node_device_type;struct list {struct msm_bus_node_device_type*nodes;unsigned count;};
struct msm_bus_node_device_type{struct info*node_info;struct bw node_bw[2];struct list devlist;};
#define list_for_each_entry(node,head,member) for(unsigned ix=0;ix<(head)->count&&(((node)=&(head)->nodes[ix]),1);ix++)
'''+functions+r'''
int main(void){unsigned cases=0;struct vfp_existing e={.complete_shared_ownership=true,.legacy_metadata_verified=true,.inherited_floors_known=true};struct vfp_plan p;
 assert(vfp_build(&e,&p)&&p.fabric_khz[0][0]==19000&&p.fabric_khz[0][1]==19000&&p.fabric_khz[1][0]==38000&&p.fabric_khz[1][1]==38000&&!p.remote_ebi_ab[0]&&!p.remote_ebi_ab[1]&&!p.installed);cases++;
 for(unsigned flags=0;flags<8;flags++){e.complete_shared_ownership=flags&1;e.legacy_metadata_verified=flags&2;e.inherited_floors_known=flags&4;assert(vfp_build(&e,&p)==(flags==7));cases++;}e.complete_shared_ownership=e.legacy_metadata_verified=e.inherited_floors_known=true;
 uint64_t seed=99;
 for(unsigned n=0;n<100000;n++){
  struct util util={153};struct info fi={.agg_params={.util_levels=&util,.num_util_levels=1,.vrail_comp=100}},ni={.agg_params={.util_levels=&util,.num_util_levels=0,.vrail_comp=0,.num_aggports=1,.buswidth=16}};
  struct msm_bus_node_device_type otherfab={.node_info=&fi},nodes[2][3]={0},fab[2]={0};
  for(unsigned f=0;f<2;f++){fab[f].devlist=(struct list){nodes[f],3};for(unsigned ctx=0;ctx<2;ctx++){seed=seed*6364136223846793005ULL+1;e.other_node_clock_hz[f][ctx]=seed%100000000;e.inherited_khz[f][ctx]=(seed>>32)%100000;nodes[f][2].node_bw[ctx].cur_clk_hz=e.other_node_clock_hz[f][ctx];}}
  for(unsigned i=0;i<4;i++)for(unsigned ctx=0;ctx<2;ctx++){
   seed=seed*6364136223846793005ULL+1;e.node[i][ctx]=(struct vba_vote){seed%1000000000,(seed>>32)%1000000000};
   struct msm_bus_node_device_type node={.node_info=&ni};ni.agg_params.buswidth=i<2?16:8;node.node_bw[ctx].sum_ab=e.node[i][ctx].ab;node.node_bw[ctx].max_ib=max(e.node[i][ctx].ib,304000000);
   nodes[i<2?0:1][i%2].node_bw[ctx].cur_clk_hz=legacy_agg_scheme(&node,&otherfab,(int)ctx);
  }
  assert(vfp_build(&e,&p));for(unsigned f=0;f<2;f++){assert(!msm_bus_agg_fab_clks(&fab[f]));for(unsigned ctx=0;ctx<2;ctx++){uint64_t hz=fab[f].node_bw[ctx].cur_clk_hz,khz=hz/1000+(hz%1000!=0);assert(p.fabric_khz[f][ctx]==max(khz,e.inherited_khz[f][ctx]));}}
  assert(p.remote_ebi_ab[0]==e.node[3][0].ab&&p.remote_ebi_ab[1]==e.node[3][1].ab&&!p.installed);cases++;
 }
 struct vfp_plan saved;memset(&p,0xa5,sizeof(p));memcpy(&saved,&p,sizeof(p));e.node[0][0].ab=UINT64_MAX;assert(!vfp_build(&e,&p)&&!memcmp(&saved,&p,sizeof(p)));cases++;
 e.node[0][0].ab=0;e.other_node_clock_hz[0][0]=UINT64_MAX;assert(!vfp_build(&e,&p));cases++;
 puts("100011 VIDC fabric cases pass;100000 exact stock node/fabric aggregation comparisons; no votes");
 assert(cases==100011);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip());(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'hardware_access':False,'votes_issued':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [a.source/'msm-bus/msm_bus_arb_adhoc.c',a.source/'msm-bus/msm_bus_fabric_adhoc.c',here/'vidc_fabric_plan.h',here/'bus_aggregate.h',Path(__file__)]}},indent=2)+'\n')
