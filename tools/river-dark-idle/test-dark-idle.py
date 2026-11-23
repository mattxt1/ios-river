#!/usr/bin/env python3
"""Host-compile actual scheduler/wake bodies; patch exact 0370 without a build clone."""
from pathlib import Path
import argparse,difflib,hashlib,json,shutil,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('baseline_xnu',type=Path);p.add_argument('output',type=Path);a=p.parse_args();repo=Path(__file__).resolve().parents[2];a.output.mkdir(parents=True,exist_ok=False);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();fb='iokit/Kernel/arm/SweetFramebuffer.cpp';base=a.baseline_xnu.resolve();assert sha(base/fb)=='594bf4f5917c07c8c32abfc966253945005a59e60522f4b9ef75f2b7d325a155'
patch=repo/'xnu/patches/0373-river-dark-vsync-idle.patch';tree=a.output/'source';(tree/Path(fb).parent).mkdir(parents=True);shutil.copy2(base/fb,tree/fb);shutil.copy2(base/'iokit/Kernel/arm/river_frame_clock.h',tree/'iokit/Kernel/arm/river_frame_clock.h')
subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(tree)],input=patch.read_bytes(),check=True,stdout=subprocess.PIPE)
s=(tree/fb).read_text();original=(base/fb).read_text()
assert 'uint32_t darkIdle = 0;' in s and 'fDarkIdle.enabled = darkIdle == 1;' in s and 'PE_parse_boot_argn("rdi"' in s
class_begin=s.index('class AppleCLCD :');wake_decl=s.index('void wakeVsyncLocked(void);');assert s.rfind('public:',class_begin,wake_decl)>class_begin,'UserClient wake hook must be public'
def function(name):
 start=s.index('void\nAppleCLCD::'+name+'(');return s[start:s.index('\n}\n',start)+3]
# Changes outside scheduler, accounting and wake hook must remain exact.
restored=s
for name in ['armVsync']:
 old_start=original.index('void\nAppleCLCD::'+name+'(');old=original[old_start:original.index('\n}\n',old_start)+3];restored=restored.replace(function(name),old)
restored=restored.replace('\n#if defined(RIVER)\n'+function('wakeVsyncLocked')+'#endif\n','')
restored=restored.replace('#include "river_dark_idle.h"\n','').replace('\n#if defined(RIVER)\n\tvoid wakeVsyncLocked(void);\n#endif','').replace('\n\tstruct river_dark_idle fDarkIdle;','')
a0=restored.index('\tbzero(&fDarkIdle, sizeof(fDarkIdle));');a1=restored.index('\n\tIOLog("RIVER FB: vsync clock',a0);restored=restored[:a0]+restored[a1+1:]
account='''#if defined(RIVER)
\t/* Frame-clock writes and wake resets share fLock. Dark ticks are not
\t * late 60 Hz callbacks and must not inflate cadence lateness. */
\tif (fb->fDarkIdle.slow) fb->fDarkIdle.callbacks++;
\telse if (fb->fFixedVsync) river_frame_clock_fire(&fb->fFrameClock, now);
#endif
''';assert restored.count(account)==1;restored=restored.replace(account,'')
needle='\tuint64_t count = ++fb->fVsyncCount;';restored=restored.replace(needle,'#if defined(RIVER)\n\tif (fb->fFixedVsync) river_frame_clock_fire(&fb->fFrameClock, now);\n#endif\n'+needle,1)
hook='''#if defined(RIVER)
\t\t\t\tif (!off) fFB->wakeVsyncLocked();
#endif
''';assert restored.count(hook)==1;restored=restored.replace(hook,'');assert restored==original,'Unexpected source delta: '+''.join(difflib.unified_diff(original.splitlines(True),restored.splitlines(True)))
# Hook must occur within the existing changed-only, locked selector-12 section.
selector=s[s.index('case kSweetFBRequestPowerChange:'):s.index('case kSweetFBSwapWait:')];assert selector.index('IOLockLock')<selector.index('if (changed)')<selector.index('fFB->fPowerOff = off')<selector.index('if (!off) fFB->wakeVsyncLocked()')<selector.index('IOLockUnlock')
harness=r'''
#include <cassert>
#include <cstdint>
#include <cstddef>
#include <mutex>
#include <thread>
#include <cstdio>
#define RIVER 1
#define SWEET_FB_FADE_STEPS 30
#define SWEET_FB_VSYNC_US 16666
#include "river_frame_clock.h"
#include "river_dark_idle.h"
static uint64_t fake_now=1000000000ULL;
static uint64_t mach_absolute_time(){return fake_now;}
static thread_local bool lock_owned=false;
struct Lock{std::mutex m;};
static void IOLockLock(Lock *l){assert(!lock_owned);l->m.lock();lock_owned=true;}
static void IOLockUnlock(Lock *l){assert(lock_owned);lock_owned=false;l->m.unlock();}
#define IOLog(...) ((void)0)
struct IOTimerEventSource{
 uint64_t deadline=0;unsigned calls=0;
 void setTimeoutUS(uint32_t us){assert(lock_owned);deadline=fake_now+uint64_t(us)*1000;calls++;}
 void wakeAtTime(uint64_t due){assert(lock_owned);deadline=due;calls++;}
};
struct AppleCLCD{
 Lock lock;Lock *fLock=&lock;IOTimerEventSource timer;IOTimerEventSource *fVsync=&timer;
 bool fFixedVsync=true,fPowerOff=false;void *fFadeOrig=(void *)1;uint32_t fFadeStep=0;
 river_frame_clock fFrameClock={16666667,0,0,0,0};river_dark_idle fDarkIdle={};
 void armVsync(IOTimerEventSource *sender);void wakeVsyncLocked();
 void on(){IOLockLock(fLock);fPowerOff=false;fFadeStep=0;wakeVsyncLocked();IOLockUnlock(fLock);}
 void off(uint32_t step){IOLockLock(fLock);fPowerOff=true;fFadeStep=step;IOLockUnlock(fLock);}
 void account(){AppleCLCD *fb=this;uint64_t now=fake_now;IOLockLock(fLock);
 ACCOUNT
 IOLockUnlock(fLock);}
};
FUNCTIONS
int main(){
 unsigned cases=0;
 for(bool fixed:{false,true})for(bool enabled:{false,true})for(bool cached:{false,true}){
  AppleCLCD fb;fb.fFixedVsync=fixed;fb.fDarkIdle.enabled=enabled;fb.fFadeOrig=cached?(void*)1:nullptr;
  unsigned limit=cached?30:6;
  for(unsigned step=0;step<=limit;step++){
   fb.off(step);fb.armVsync(fb.fVsync);assert(!fb.fDarkIdle.slow);assert(fb.timer.deadline-fake_now<=1000000000ULL);fake_now=fb.timer.deadline;cases++;
  }
  fb.off(limit+1);fb.armVsync(fb.fVsync);assert(fb.fDarkIdle.slow==enabled);
  if(enabled){assert(fb.timer.deadline==fake_now+1000000000ULL);assert(fb.fDarkIdle.entries==1);fb.account();assert(fb.fDarkIdle.callbacks==1);}
  if(!enabled)fake_now=fb.timer.deadline;
  fb.on();assert(!fb.fDarkIdle.slow);
  if(enabled){assert(fb.timer.deadline==fake_now+1000);assert(fb.fDarkIdle.wake_rearms==1);assert(fb.fFrameClock.due==fake_now);}
  fake_now=fb.timer.deadline;fb.account();fb.armVsync(fb.fVsync);assert(fb.timer.deadline-fake_now<=16666667ULL);cases++;
 }
 // Explicit stale-dark-arm ordering: either side of wake must be normal afterward.
 for(bool fixed:{false,true}){
  AppleCLCD fb;fb.fFixedVsync=fixed;fb.fDarkIdle.enabled=true;fb.off(31);fb.armVsync(fb.fVsync);fb.on();fb.armVsync(fb.fVsync);assert(!fb.fDarkIdle.slow && fb.timer.deadline-fake_now<=16666667ULL);cases++;
  fb.off(31);fb.armVsync(fb.fVsync);fb.on();assert(fb.timer.deadline-fake_now==1000);cases++;
 }
 // Actual methods under concurrent selector/callback scheduling; timer checks lock.
 AppleCLCD fb;fb.fDarkIdle.enabled=true;
 std::thread callback([&]{for(unsigned i=0;i<10000;i++){fb.armVsync(fb.fVsync);fb.account();}});
 std::thread power([&]{for(unsigned i=0;i<10000;i++){fb.off(31);fb.on();}});
 callback.join();power.join();fb.on();fb.armVsync(fb.fVsync);assert(!fb.fDarkIdle.slow && fb.timer.deadline-fake_now<=16666667ULL);cases++;
 // An arbitrarily long dark interval cannot cause catch-up or huge clock lateness.
 fb.off(31);fb.armVsync(fb.fVsync);fake_now+=3600ULL*1000000000;fb.account();fb.on();fb.account();assert(fb.fFrameClock.max_late==0);fb.armVsync(fb.fVsync);assert(fb.timer.deadline==fake_now+16666667ULL);cases++;
 // Policy reduction only: sixty mature dark seconds schedule60 rather than3600.
 unsigned dark_ticks=0;fb.off(31);
 for(unsigned i=0;i<60;i++){fb.armVsync(fb.fVsync);assert(fb.timer.deadline==fake_now+1000000000ULL);fake_now=fb.timer.deadline;fb.account();dark_ticks++;}
 assert(dark_ticks==60);cases++;
 printf("%u scheduler/wake policy assertions passed; 20000 concurrent operations; dark60 vs3600 modeled callbacks\n",cases);
}
'''.replace('ACCOUNT',account).replace('FUNCTIONS',function('armVsync')+'\n'+function('wakeVsyncLocked'))
(a.output/'harness.cpp').write_text(harness);exe=a.output/'host-test';build=['xcrun','clang++','-std=c++17','-Wall','-Wextra','-Werror','-O1','-g','-fsanitize=address,undefined','-I',str(tree/'iokit/Kernel/arm'),str(a.output/'harness.cpp'),'-o',str(exe)];subprocess.run(build,check=True);result=subprocess.run([str(exe)],capture_output=True,text=True,check=True);print(result.stdout.strip())
report={'passed':True,'device_access':False,'native_kernel_build':False,'baseline_fb_sha256':sha(base/fb),'candidate_fb_sha256':sha(tree/fb),'patch_sha256':sha(patch),'test_sha256':sha(Path(__file__)),'harness_sha256':sha(a.output/'harness.cpp'),'sanitizers':['address','undefined'],'actual_functions':['AppleCLCD::armVsync','AppleCLCD::wakeVsyncLocked'],'actual_callback_accounting_fragment':True,'concurrent_operations':20000,'present_fade_and_surface_ownership_source_unchanged':True,'opt_in_default_off':True,'modeled_dark_callbacks_per_60s':60,'baseline_modeled_callbacks_per_60s':3600,'power_savings_measured':False,'stdout':result.stdout}
(a.output/'report.json').write_text(json.dumps(report,indent=2))
