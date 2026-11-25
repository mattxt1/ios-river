#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re,subprocess
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent
source=a.source/'smmu/drivers_iommu_arm-smmu.c';stock=source.read_text();start=stock.index('static int arm_smmu_find_sme(');brace=stock.index('{',start);i=brace+1;depth=1
while depth:depth+=(stock[i]=='{')-(stock[i]=='}');i+=1
function=stock[start:i]
c=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include "ns_stream_select.h"
typedef uint16_t u16;struct arm_smmu_smr {u16 id,mask;bool valid;};struct arm_smmu_device {struct arm_smmu_smr*smrs;uint32_t num_mapping_groups;};
'''+ '#pragma clang diagnostic push\n#pragma clang diagnostic ignored "-Wsign-compare"\n'+function+'\n#pragma clang diagnostic pop\n'+r'''
static void fixture(struct vns_entry*e){memset(e,0,32*sizeof(*e));static const unsigned ids[]={0x800,0x807,0x808,0x810,0x828,0x82c,0x821},mask[]={1,0,7,1,1,1,0x10};for(unsigned i=0;i<7;i++)e[i]=(struct vns_entry){0x80000000|(mask[i]<<16)|ids[i],3};}
int main(void){unsigned cases=0;struct vns_entry e[32];fixture(e);struct vns_snapshot s={(1u<<27)|32,0x40000020,e,32,true,true,true,true};struct vns_result r=vns_select(&s);assert(r.status==VNS_CANDIDATE&&r.cb==3&&r.selected_count==7&&r.page_shift==12&&!r.context_owner_verified&&!r.mapping_allowed);cases++;
 for(unsigned flags=0;flags<16;flags++){s.board_identity_verified=flags&1;s.powered_read_access_verified=flags&2;s.complete=flags&4;s.brackets_equal=flags&8;assert(vns_select(&s).status==(flags==15?VNS_CANDIDATE:VNS_UNAVAILABLE));cases++;}s.board_identity_verified=s.powered_read_access_verified=s.complete=s.brackets_equal=true;
 for(unsigned slot=0;slot<7;slot++){fixture(e);e[slot].smr=0;assert(vns_select(&s).status==VNS_MISSING);fixture(e);e[7]=e[slot];assert(vns_select(&s).status==VNS_OVERLAP);fixture(e);e[slot].s2cr=4;assert(vns_select(&s).status==VNS_SPLIT_CB);for(unsigned type=1;type<4;type++){fixture(e);e[slot].s2cr=(type<<16)|3;assert(vns_select(&s).status==VNS_NON_TRANSLATING);cases++;}cases+=3;}
 fixture(e);e[0].smr=0x80030000|0x800;assert(vns_select(&s).status==VNS_SHARED_STREAM);cases++;
 fixture(e);e[7]=(struct vns_entry){0x80000100,3};assert(vns_select(&s).status==VNS_SHARED_CB);e[7].s2cr=0x10003;assert(vns_select(&s).status==VNS_CANDIDATE);cases+=2;
 fixture(e);s.id0&=~(1u<<27);assert(vns_select(&s).status==VNS_BAD_SNAPSHOT);s.id0|=1u<<27;s.count=31;assert(vns_select(&s).status==VNS_BAD_SNAPSHOT);s.count=32;s.id1=0;assert(vns_select(&s).status==VNS_BAD_SNAPSHOT);s.id1=0x40000020;cases+=3;
 memset(e,0,sizeof(e));for(unsigned i=0;i<VNS_SIDS;i++)e[i]=(struct vns_entry){0x80000000|vns_ids[i],3};assert(vns_select(&s).status==VNS_CANDIDATE&&vns_select(&s).selected_count==19);cases++;
 uint64_t seed=1337;
 for(unsigned n=0;n<200000;n++){seed=seed*6364136223846793005ULL+1;struct arm_smmu_smr smr={(u16)seed,(u16)((seed>>16)&0x7fff),true};struct arm_smmu_device dev={&smr,1};u16 id=(u16)(seed>>32),mask=(u16)((seed>>48)&0x7fff);struct vns_entry entry={0x80000000|((uint32_t)smr.mask<<16)|smr.id,0};int original=arm_smmu_find_sme(&dev,id,mask),ours=vns_existing_slot(&entry,1,id,mask);assert(ours==(original==-ENOSPC?-1:original==-EINVAL?-2:original));cases++;}
 fixture(e);for(unsigned slot=0;slot<7;slot++)for(unsigned sid=0;sid<32768;sid++){bool matched=vns_match(e[slot].smr,(uint16_t)sid);bool explicit=false;for(unsigned i=0;i<VNS_SIDS;i++)if(vns_ids[i]==sid)explicit=true;if(matched)assert(explicit);cases++;}
 printf("%u NS stream cases pass;200000 exact stock matcher comparisons; no hardware\n",cases);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip());(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'native_observer':False,'ownership_granted':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [source,here/'ns_stream_select.h',Path(__file__)]}},indent=2)+'\n')
