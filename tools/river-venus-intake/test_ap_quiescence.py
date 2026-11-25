#!/usr/bin/env python3
"""Check exact stock semantics and the passive predicate with fixed mock I/O."""
import argparse,hashlib,json,pathlib,re,subprocess
p=argparse.ArgumentParser();p.add_argument('vendor',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=pathlib.Path(__file__).resolve().parent
sources={n:(a.vendor/n).read_text() for n in ['gdsc.c','msm-gdsc-8916.dtsi','msm8953.dtsi','vidc_3x/venus_hfi.c']}
s=sources['gdsc.c']
for name,bit in [('PWR_ON_MASK',31),('HW_CONTROL_MASK',1),('SW_OVERRIDE_MASK',2),('SW_COLLAPSE_MASK',0)]:assert re.search(r'#define\s+'+name+r'\s+BIT\('+str(bit)+r'\)',s)
for needle in ['val &= PWR_ON_MASK','case DISABLED:','if (!val)','TZ/HYP vote','Disable HW trigger: collapse/restore occur based on registers writes.','Disable SW override: Use hardware state-machine for sequencing.']:assert needle in s,needle
for label,address in [('gdsc_venus','184c018'),('gdsc_venus_core0','184c028')]:
 m=re.search(label+r':[^{}]+\{([^{}]+)\}',sources['msm-gdsc-8916.dtsi']);assert m and f'reg = <0x{address} 0x4>' in m[1]
 assert 'hw_ctrl_addr' not in m[1] and 'no-status-check' not in m[1]
for label in ['gdsc_venus','gdsc_venus_core0']:
 m=re.search('&'+label+r'\s*\{([^{}]+)\}',sources['msm8953.dtsi']);assert m and 'hw_ctrl_addr' not in m[1] and 'no-status-check' not in m[1]
hfi=sources['vidc_3x/venus_hfi.c'];power=hfi[hfi.index('static void __venus_power_off(struct venus_hfi_device *device, bool halt_axi)\n{'):hfi.index('static inline int __suspend(',hfi.index('static void __venus_power_off(struct venus_hfi_device *device, bool halt_axi)\n{'))]
assert power.index('if (halt_axi && __halt_axi(device))')<power.index('__disable_unprepare_clks(device);')<power.index('__disable_regulators(device)')
assert 'Halt the AXI to make sure there are no pending transactions.' in power
halt=hfi[hfi.index('static int __halt_axi(struct venus_hfi_device *device)\n{'):hfi.index('static int __scale_clocks_cycles_per_mb(',hfi.index('static int __halt_axi(struct venus_hfi_device *device)\n{'))]
assert halt.index('if (!device->power_enabled)')<halt.index('VENUS_VBIF_AXI_HALT_CTRL0_HALT_REQ')<halt.index('VENUS_VBIF_AXI_HALT_CTRL1_HALT_ACK')
header=here/'river_venus_ap_quiescence.h';(a.output/header.name).write_bytes(header.read_bytes())
c=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "river_venus_ap_quiescence.h"
static uint32_t words[4];static unsigned calls,fail;
static bool rd(void*ctx,uint32_t address,uint32_t*out){(void)ctx;const uint32_t expected[]={0x0184c018,0x0184c028,0x0184c028,0x0184c018};assert(calls<4&&address==expected[calls]);calls++;if(calls==fail)return false;*out=words[calls-1];return true;}
static struct rvq_profile profile={true,true,true,true};static struct rvq_io io={NULL,rd};
static void reset(void){calls=fail=0;for(unsigned i=0;i<4;i++)words[i]=0x222001;}
static struct rvq_observation run(void){struct rvq_observation r=rvq_observe(profile,&io);assert(!r.inherited_transactions_drained&&!r.exclusive_against_secure_agents&&r.reads==calls);return r;}
int main(void){unsigned cases=0;reset();struct rvq_observation r=run();assert(r.result==RVQ_ORDINARY_AP_QUIET&&r.ordinary_ap_quiet&&calls==4);cases++;
 for(unsigned field=0;field<4;field++){reset();struct rvq_profile p=profile;if(field==0)p.exact_reviewed_image=false;if(field==1)p.current_adsp_lock_owned=false;if(field==2)p.current_rpm_lock_owned=false;if(field==3)p.no_enabled_ap_venus_start_route=false;r=rvq_observe(p,&io);assert(r.result==RVQ_UNAVAILABLE&&!r.ordinary_ap_quiet&&!calls);cases++;}
 reset();r=rvq_observe(profile,NULL);assert(r.result==RVQ_UNAVAILABLE&&!calls);struct rvq_io missing={0};r=rvq_observe(profile,&missing);assert(r.result==RVQ_UNAVAILABLE&&!calls);cases+=2;
 for(fail=1;fail<=4;fail++){calls=0;r=run();assert(r.result==RVQ_READ_FAILED&&!r.ordinary_ap_quiet&&calls==fail);cases++;}fail=0;
 for(unsigned field=0;field<4;field++){reset();words[field]^=1u<<31;r=run();assert(r.result==RVQ_CHANGED&&!r.ordinary_ap_quiet);cases++;}
 for(unsigned domain=0;domain<2;domain++)for(unsigned bit=0;bit<32;bit++){reset();words[domain]^=1u<<bit;words[3-domain]^=1u<<bit;r=run();assert(r.result==RVQ_NOT_INHERITED_OFF&&!r.ordinary_ap_quiet);cases++;}
 // Raw status is weaker than inherited-profile qualification: timing changes
 // can remain software-off, but this narrow observer still refuses them.
 assert(rvq_software_off(1)&&rvq_software_off(0x222001)&&!rvq_software_off(0x80222001)&&!rvq_software_off(0x222003)&&!rvq_software_off(0x222005)&&!rvq_software_off(0x222000));cases++;
 printf("%u AP-only passive quiescence cases PASS; max4 fixed GCC reads; stronger authorities always false\n",cases);
}
'''
(a.output/'test.c').write_text(c);flags=['-Wall','-Wextra','-Werror'];subprocess.run(['xcrun','clang','-std=c11','-O1','-g',*flags,'-fsanitize=address,undefined','-I',str(a.output),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True);stdout=subprocess.check_output([str(a.output/'test')],text=True);print(stdout.strip())
arm='typedef unsigned int uint32_t;typedef _Bool bool;\n#define KERNEL 1\n#define true 1\n#define false 0\n'+header.read_text()+'\nstruct rvq_observation emit(struct rvq_profile p,const struct rvq_io*i){return rvq_observe(p,i);}\n';(a.output/'arm64.c').write_text(arm)
subprocess.run(['xcrun','clang','-target','arm64-apple-ios12.0','-isysroot','/','-ffreestanding','-nostdinc',*flags,'-O1','-c',str(a.output/'arm64.c'),'-o',str(a.output/'arm64.o')],check=True)
files=[header,pathlib.Path(__file__)]+[a.vendor/n for n in sources]
(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':stdout.strip(),'strict_arm64_compile':True,'vendor_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','hardware_access':False,'native_build':False,'stronger_authority_granted':False,'GCC_read_pas':[hex(x) for x in [0x184c018,0x184c028,0x184c028,0x184c018]],'source_sha256':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in files}},indent=2)+'\n')
print('Exact GDSC flags/board address/status and separate stock AXI halt dependency PASS')
