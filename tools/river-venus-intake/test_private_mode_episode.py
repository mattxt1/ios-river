#!/usr/bin/env python3
import argparse,ast,hashlib,json,pathlib,subprocess
p=argparse.ArgumentParser();p.add_argument('native_source',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=pathlib.Path(__file__).resolve().parent
# Reuse the exact dedicated-hold/transport fixture prelude, not its tests.
tree=ast.parse((here/'test_fabric_live_observer.py').read_text());c=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='c' for t in n.targets));c=c[:c.index('int main(void)')]
def extract(patch,name):
 text=(a.native_source/'xnu/patches'/patch).read_text().split('diff --git a/bsd/dev/'+name,1)[1];return '\n'.join(l[1:] for l in text.splitlines() if l.startswith('+') and not l.startswith('+++'))+'\n'
texts={'reply.h':extract('0294-river-rpm-exact-replies.patch','river_rpm_reply.h'),'transport.h':extract('0298-river-rpm-shared-transport.patch','river_rpm_transport.h'),'VenusFabricHold.h':(a.native_source/'phone-tools/river-venus-video/VenusFabricHold.h').read_text(),'hold-xnu.h':(a.native_source/'phone-tools/river-venus-video/VenusFabricHoldXNU.h').read_text(),'observer.h':(here/'river_venus_fabric_live_observer.h').read_text(),'vidc_noc_provider.h':(here/'vidc_noc_provider.h').read_text(),'episode.h':(here/'river_venus_private_mode_episode.h').read_text()}
for n,s in texts.items():(a.output/n).write_text(s.replace('__asm__ volatile("dmb sy" ::: "memory");','host_barrier();').replace('__asm__ volatile("dsb sy" ::: "memory");','mode_barrier();'))
c=c.replace('static uint32_t gcc_words','static unsigned writes,barriers;static int ignore_write,authority_calls,authority_deny;\nstatic uint32_t gcc_words').replace('assert(gcc_reads<12&&','assert(gcc_reads<42&&').replace('assert(fabric_reads<4&&','assert(fabric_reads<10&&')
c=c.replace('static void ri_wr(vm_offset_t p,unsigned off,uint32_t v){(void)p;(void)off;(void)v;assert(0);}', '''static void ri_wr(vm_offset_t p,unsigned off,uint32_t v){assert(p==0x58f00c&&off==0&&writes<2&&v==(writes?0u:2u));writes++;if((int)writes!=ignore_write)fabric_words[0]=v;}
static void mode_barrier(void){assert(writes==barriers+1);barriers++;}''')
c=c.replace('#include "observer.h"','#include "observer.h"\n#include "vidc_noc_provider.h"\n#include "episode.h"')
c+=r'''
static bool authority(void*p){(void)p;authority_calls++;return authority_calls!=authority_deny;}
static struct ri_vnm_authority auth={NULL,authority};
static void reset_episode(void){reset();ri_vnm_state=ri_vnm_error=0;memset(&ri_vnm_record,0,sizeof(ri_vnm_record));memset(ri_vnm_result,0,sizeof(ri_vnm_result));writes=barriers=0;ignore_write=authority_calls=authority_deny=0;fabric_words[0]=0;fabric_words[1]=0xff0f0000;gcc_words[1]=0x104;gcc_words[3]=2;gcc_words[4]=0x401;}
static int capture(void){return ri_venus_private_mode_episode_locked(&hold,&port,&auth);}
static int result(void){return river_venus_private_mode_episode_sysctl(NULL,NULL,0,&req);}
static void*episode_worker(void*p){(void)p;assert(capture()==RI_VNM_RESTORED);return NULL;}
int main(void){unsigned cases=0;
 reset_episode();assert(!result()&&strstr(output,"not_triggered")&&!maps&&!writes);root=0;assert(result()==EPERM);root=1;req.newptr=output;assert(result()==EPERM);req.newptr=NULL;req.oldptr=NULL;assert(result()==EINVAL);req.oldptr=output;req.oldlen=511;assert(result()==EINVAL&&!writes);cases+=5;
 reset_episode();assert(ri_venus_private_mode_episode_locked(&hold,&port,NULL)==RI_VNM_AUTHORITY_GATED&&!maps&&!smem_reads&&!writes);cases++;
 reset_episode();authority_deny=1;assert(capture()==RI_VNM_AUTHORITY_GATED&&!maps&&!smem_reads&&!writes);cases++;
 for(unsigned field=0;field<4;field++){reset_episode();hold.replies[field].result=RiverFabricRateUncertain;assert(capture()==RI_VNM_GRANT_GATED&&!maps&&!writes);cases++;}
 for(int failure=1;failure<=4;failure++){reset_episode();fail_map=failure;assert(capture()==RI_VNM_MAP_FAILED&&maps==failure&&!writes&&!fabric_reads);cases++;}
 for(unsigned field=0;field<2;field++){reset_episode();gcc_words[field*3]=0x80000000;assert(capture()==RI_VNM_GCC_GATED&&maps==2&&!writes&&!fabric_reads);cases++;}
 for(unsigned mode=1;mode<5;mode++){reset_episode();fabric_words[0]=mode;assert(capture()==RI_VNM_ACQUIRE_FAILED&&!writes&&!vnp_retain_dependencies(&ri_vnm_record.provider));cases++;}
 for(unsigned bit=0;bit<32;bit++){reset_episode();fabric_words[1]^=1u<<bit;assert(capture()==RI_VNM_ACQUIRE_FAILED&&!writes&&!vnp_retain_dependencies(&ri_vnm_record.provider));cases++;}
 // Each guard may lose authority, the real grant, or stable GCC status.
 for(int denied=2;denied<=6;denied++){reset_episode();authority_deny=denied;assert(capture()!=RI_VNM_RESTORED);assert(writes==(denied<=3?0u:denied<=5?1u:2u));if(writes||denied==3)assert(vnp_retain_dependencies(&ri_vnm_record.provider));assert(!result());unsigned old=writes,reads=(unsigned)fabric_reads;assert(capture()==(int)ri_vnm_record.phase&&writes==old&&(unsigned)fabric_reads==reads);cases++;}
 for(int denied=2;denied<=6;denied++){reset_episode();deny_at=denied;assert(capture()!=RI_VNM_RESTORED);assert(writes==(denied<=3?0u:denied<=5?1u:2u));if(writes||denied==3)assert(vnp_retain_dependencies(&ri_vnm_record.provider));cases++;}
 for(int check=1;check<=6;check++){reset_episode();change_gcc=check*6;assert(capture()!=RI_VNM_RESTORED);assert(writes==(check<=2?0u:check<=4?1u:2u));if(writes||check==2)assert(vnp_retain_dependencies(&ri_vnm_record.provider));cases++;}
 for(int field=0;field<10;field++){reset_episode();change_fabric=field;int phase=capture();assert(phase!=RI_VNM_RESTORED);assert(writes<=(field<4?0u:field<8?1u:2u));if(writes)assert(vnp_retain_dependencies(&ri_vnm_record.provider));cases++;}
 for(int which=1;which<=2;which++){reset_episode();ignore_write=which;assert(capture()!=RI_VNM_RESTORED&&writes==(unsigned)which&&barriers==writes&&vnp_retain_dependencies(&ri_vnm_record.provider));cases++;}
 reset_episode();struct RiverFabricHold original=hold;struct ri_venus_fabric_hold_port oldport=port;unsigned char channel[sizeof(ri_rpm_channel)];memcpy(channel,&ri_rpm_channel,sizeof(channel));struct ri_vfl_record observer=ri_vfl_record;assert(capture()==RI_VNM_RESTORED&&writes==2&&barriers==2&&fabric_words[0]==0&&fabric_words[1]==0xff0f0000&&gcc_reads==42&&fabric_reads==10&&smem_reads==48);assert(!memcmp(&original,&hold,sizeof(hold))&&!memcmp(&oldport,&port,sizeof(port))&&!memcmp(channel,&ri_rpm_channel,sizeof(channel))&&!memcmp(&observer,&ri_vfl_record,sizeof(observer)));assert(!vnp_retain_dependencies(&ri_vnm_record.provider)&&!result()&&strstr(output,"safe_cleanup=1"));char saved[512];strcpy(saved,output);hold.phase=RiverFabricQuarantined;unsigned reads=(unsigned)fabric_reads;assert(!result()&&!strcmp(saved,output)&&writes==2&&(unsigned)fabric_reads==reads);assert(capture()==RI_VNM_RESTORED&&writes==2);cases++;
 reset_episode();assert(capture()==RI_VNM_RESTORED);copy_error=EFAULT;assert(result()==EFAULT);copy_error=0;assert(!result()&&writes==2);size_t bytes=strlen(output)+1;assert(bytes<=512);cases++;
 reset_episode();block_map=1;pthread_t t;assert(!pthread_create(&t,NULL,episode_worker,NULL));pthread_mutex_lock(&mutex);while(!entered)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);assert(result()==EBUSY&&capture()==RI_VNM_BUSY);pthread_mutex_lock(&mutex);released=1;pthread_cond_signal(&cond);pthread_mutex_unlock(&mutex);assert(!pthread_join(t,NULL)&&!result()&&writes==2);cases++;
 printf("%u private MODE episode cases pass; max4maps/42GCC+10fabric reads/2MODE writes; record %zu/512; shared BKE unchanged\n",cases,bytes);
}
'''
(a.output/'test.c').write_text(c);flags=['-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-unused-function'];subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-pthread',*flags,'-fsanitize=address,undefined','-I',str(a.output),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.check_output([str(a.output/'test')],text=True);print(r.strip())
# Derive the actual-hold arm64 fixture declarations from source, then append the
# exact new provider/adapter; assembly remains native, never executed.
arm=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='arm' for t in n.targets))
for name in ['reply.h','transport.h','VenusFabricHold.h','hold-xnu.h','observer.h']:
 arm+='\n'.join(line for line in texts[name].splitlines() if not line.startswith('#include'))+'\n'
arm+='void emit_boot_state(bool ready,uint32_t next){ri_rpm_channel.ready=ready;ri_rpm_channel.next_id=next;}\n'
arm+='\n#define KERNEL 1\n'+texts['vidc_noc_provider.h']+'\n'+texts['episode.h']+'''\nint emit_episode(const struct RiverFabricHold*h,struct ri_venus_fabric_hold_port*p,const struct ri_vnm_authority*a){(void)&ri_venus_fabric_hold_io;return ri_venus_private_mode_episode_locked(h,p,a);}
int emit_episode_result(struct sysctl_req*r){return river_venus_private_mode_episode_sysctl(NULL,NULL,0,r);}
'''
(a.output/'native-arm64.c').write_text(arm);subprocess.run(['xcrun','clang','-target','arm64-apple-ios12.0','-isysroot','/','-ffreestanding','-nostdinc','-O1',*flags,'-c',str(a.output/'native-arm64.c'),'-o',str(a.output/'native-arm64.o')],check=True)
symbols=subprocess.check_output(['xcrun','nm','-u',str(a.output/'native-arm64.o')],text=True);assert '_ri_wr' in symbols and '_ri_rd' in symbols
for forbidden in ['_river_scm','_delay']:assert forbidden not in symbols
asm=subprocess.check_output(['xcrun','otool','-tvV',str(a.output/'native-arm64.o')],text=True);assert 'dsb\tsy' in asm or 'dsb sy' in asm
files=[a.native_source/'xnu/patches/0294-river-rpm-exact-replies.patch',a.native_source/'xnu/patches/0298-river-rpm-shared-transport.patch',a.native_source/'phone-tools/river-venus-video/VenusFabricHold.h',a.native_source/'phone-tools/river-venus-video/VenusFabricHoldXNU.h',here/'vidc_noc_provider.h',here/'river_venus_private_mode_episode.h',here/'river_venus_fabric_live_observer.h',here/'test_fabric_live_observer.py',pathlib.Path(__file__)]
(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.strip(),'strict_arm64_compile':True,'native_completion_barrier':'dsb sy','undefined_symbols':symbols,'hardware_access':False,'native_build':False,'static_port_authority_required':True,'trigger_installed':False,'max_new_maps':4,'max_GCC_reads':42,'max_fabric_reads':10,'max_MODE_writes':2,'BKE_writes':0,'max_existing_SMEM_layout_reads':48,'source_hashes':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in files}},indent=2)+'\n');print('Strict arm64 compile + native DSB completion barrier PASS; not executed')
