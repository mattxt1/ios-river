#!/usr/bin/env python3
"""Host pattern/safety tests and adversarial result interpretation; no GPU claim."""
from pathlib import Path
import copy,importlib.util,json,subprocess,tempfile
import sys,time
here=Path(__file__).resolve().parent;repo=here.parent.parent
spec=importlib.util.spec_from_file_location('analysis',here/'analyze-plane-import.py');a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
body=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "river-video-plane-pattern.h"
int main(void){
 uint8_t y[256*144+32],uv[128*144+32],initialY[sizeof(y)],initialUV[sizeof(uv)];
 memset(y,0xa5,sizeof(y));memset(uv,0xa5,sizeof(uv));
 assert(rvp_fill(y,sizeof(y)-32,144,128,256,1,0,false,0));
 assert(rvp_fill(uv,sizeof(uv)-32,144,64,128,2,0,false,1));
 // Independent literal checks at all four quadrant centers and row padding.
 const unsigned ys[4]={32,80,144,208},us[4]={40,72,104,136},vs[4]={200,168,136,104};
 for(unsigned q=0;q<4;q++){
  unsigned x=q&1?96:32,yy=q&2?192:64,xx=q&1?48:16,uy=q&2?96:32;
  assert(y[yy*144+x]==ys[q] && uv[uy*144+xx*2]==us[q] && uv[uy*144+xx*2+1]==vs[q]);
 }
 for(unsigned row=0;row<256;row++)for(unsigned x=128;x<144;x++)assert(y[row*144+x]==0xa5);
 for(unsigned row=0;row<128;row++)for(unsigned x=128;x<144;x++)assert(uv[row*144+x]==0xa5);
 for(unsigned i=0;i<32;i++)assert(y[sizeof(y)-1-i]==0xa5 && uv[sizeof(uv)-1-i]==0xa5);
 memcpy(initialY,y,sizeof(y));memcpy(initialUV,uv,sizeof(uv));
 assert(rvp_fill(y,sizeof(y)-32,144,128,256,1,1,false,0));
 assert(rvp_fill(uv,sizeof(uv)-32,144,64,128,2,1,false,1));
 assert(memcmp(y,initialY,sizeof(y)) && !memcmp(uv,initialUV,sizeof(uv)));
 memcpy(initialY,y,sizeof(y));
 assert(rvp_fill(y,sizeof(y)-32,144,128,256,1,2,false,0));
 assert(rvp_fill(uv,sizeof(uv)-32,144,64,128,2,2,false,1));
 assert(!memcmp(y,initialY,sizeof(y)) && memcmp(uv,initialUV,sizeof(uv)));
 const unsigned nextU[4]={216,184,152,120},nextV[4]={56,88,120,152};
 for(unsigned q=0;q<4;q++){unsigned x=q&1?48:16,yy=q&2?96:32;assert(uv[yy*144+2*x]==nextU[q] && uv[yy*144+2*x+1]==nextV[q]);}
 assert(!rvp_fill(NULL,10,1,1,1,1,0,false,0));
 assert(!rvp_fill(y,10,128,128,256,1,0,false,0));
 assert(!rvp_fill(y,sizeof(y),127,128,256,1,0,false,0));
 assert(!rvp_fill(y,sizeof(y),0,128,256,1,0,false,0));
 assert(!rvp_fill(y,sizeof(y),144,128,256,2,0,false,0));
 assert(!rvp_fill(y,sizeof(y),144,128,256,1,3,false,0));
 uint8_t bgra[16];assert(rvp_fill(bgra,sizeof(bgra),8,2,2,4,0,true,0));
 const uint8_t literalBGRA[16]={64,32,224,255,80,208,48,255,224,96,64,255,48,160,192,255};assert(!memcmp(bgra,literalBGRA,16));
 uint8_t actual[4][4]={{32,0,0,255},{80,0,0,255},{144,0,0,255},{208,0,0,255}};
 assert(!rvp_mismatches(actual,false,0,0));assert(rvp_mismatches(actual,false,0,1)>0);
 actual[0][0]+=2;assert(!rvp_mismatches(actual,false,0,0));actual[0][0]++;assert(rvp_mismatches(actual,false,0,0)==1);
 for(unsigned controls=0;controls<4;controls++)for(unsigned p=0;p<4;p++)for(unsigned q=0;q<4;q++){
  int code=rvp_classify(controls&1,controls&2,p,q);
  if(controls!=3 || !p || !q || p==3 || q==3)assert(code==21);
  else assert(code==((p==2 && q==2)?20:0));
 }
 puts("PASS native pattern/check/classification functions: deterministic channels, Y-only/UV-only mutations, padding/bounds, stale samples and fail-closed results");
}
'''
with tempfile.TemporaryDirectory(prefix='plane-pattern-',dir=repo.parents[1]) as d:
    root=Path(d);(root/'test.c').write_text(body)
    subprocess.run(['xcrun','clang','-std=c11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(repo/'phone-tools'),str(root/'test.c'),'-o',str(root/'test')],check=True)
    subprocess.run([str(root/'test')],check=True)

m={'token':'host-only-fixture','renderer_path':'/usr/local/lib/sweetgl-p0340.dylib','renderer_sha256':'expected-sha','renderer_uuid':'EXPECTED-UUID'}
def fixture(states):
    rows=[]
    def emit(event,**values):rows.append(dict(token=m['token'],event=event,**values))
    emit('renderer_identity',path=m['renderer_path'],expected_sha256=m['renderer_sha256'],file_hash_matches=True)
    emit('loaded_image',uuid=m['renderer_uuid'],uuid_matches=True)
    emit('loaded_renderer',method_owner_matches=True,dispatch_owner_matches=True,gl_symbols_owner_matches=True,expected_gpu=True,renderer='FD506')
    def read(case,phase,plane):
        want=copy.deepcopy(a.expected(case,phase,plane));emit('readback',case=case,phase=phase,plane=plane,expected=want,actual=copy.deepcopy(want),gl_error=0,mismatches=0,**{'pass':True})
    read('direct_rgba_control',0,0);emit('allocation',bgra_status=0,nv12_status=0)
    for case,fmt,planes,stride,bpe,allocation in [('bgra',0x42475241,0,512,4,131072),('nv12',0x34323076,2,128,1,49152)]:
        emit('geometry_allocation',case=case,buffer_available=True,surface_available=True,base_available=True,cv_planar=case=='nv12',
             cv_planes=planes,surface_planes=planes,cv_width=128,cv_height=256,surface_width=128,surface_height=256,
             cv_format=fmt,surface_format=fmt,allocation=allocation,root_stride=stride,root_bpe=bpe,root_element_width=1,
             root_element_height=1,lock_status=0,unlock_status=0,layout_failures=0,layout_valid=True)
    for fmt,plane,bpe,stride,offset,allocation in [(0x42475241,0,4,512,0,131072),(0x34323076,0,1,128,0,49152),(0x34323076,1,2,128,32768,49152)]:
        emit('geometry',case='bgra' if fmt==0x42475241 else 'nv12',format=fmt,plane=plane,width=128//(2 if plane else 1),height=256//(2 if plane else 1),bpe=bpe,stride=stride,offset=offset,allocation=allocation,
             cv_width=128//(2 if plane else 1),cv_height=256//(2 if plane else 1),cv_stride=stride,element_width=1,element_height=1,base_available=True,base_matches=True,offset_valid=True)
    emit('cpu_pattern',format=0x42475241,phase=0,seed=1,**{'pass':True})
    emit('import',case='bgra_iosurface_control',phase=0,plane=0,gl_format=0x80e1,accepted=True,gl_error=0);read('bgra_iosurface_control',0,0)
    for k,(case,formats) in enumerate([('luminance_alpha',(0x1909,0x190a)),('red_rg',(0x1903,0x8227))]):
        emit('cpu_pattern',format=0x34323076,phase=0,seed=10+10*k,**{'pass':True})
        for plane in range(2):emit('import',case=case,phase=0,plane=plane,gl_format=formats[plane],accepted=states[k]==1,gl_error=0)
        if states[k]==2:emit('mapping',case=case,result='rejected',updates='not_run_due_initial_import_failure')
        else:
            for phase in range(3):
                if phase:emit('cpu_pattern',format=0x34323076,phase=phase,seed=10+10*k+phase,**{'pass':True})
                for plane in range(2):read(case,phase,plane)
    emit('resource_cleanup',gl_error=0)
    emit('controls',direct_rgba=True,bgra_iosurface=True,legacy_mapping=states[0],rg_mapping=states[1])
    code=20 if states==[2,2] else 0;emit('summary',exit=code,result='rejected' if code else 'pass')
    return rows,code
def analyze(rows,code):return a.analyze(('\n'.join(json.dumps(r) for r in rows)+'\n').encode(),m,code)
for states in ([1,1],[1,2],[2,1],[2,2]):
    rows,code=fixture(states);assert analyze(rows,code)['exit']==code
    legacy=copy.deepcopy(rows)
    for r in legacy:
        for key in a.BOOLEAN_FIELDS & r.keys():r[key]=int(r[key])
    assert analyze(legacy,code)['exit']==code
    one=copy.deepcopy(rows);next(r for r in one if r['event']=='geometry_allocation' and r['case']=='bgra')['surface_planes']=1
    assert analyze(one,code)['exit']==code
rows,code=fixture([1,1]);bad=[]
x=copy.deepcopy(rows);next(r for r in x if r['event']=='loaded_image')['uuid']='wrong';bad.append(x)
x=copy.deepcopy(rows);next(r for r in x if r['event']=='renderer_identity')['file_hash_matches']=False;bad.append(x)
x=copy.deepcopy(rows);next(r for r in x if r['event']=='readback')['actual'][0][0]=0;bad.append(x)
x=copy.deepcopy(rows);next(r for r in x if r['event']=='import')['gl_error']=1280;bad.append(x)
x=copy.deepcopy(rows);next(r for r in x if r['event']=='controls')['bgra_iosurface']=False;bad.append(x)
x=copy.deepcopy(rows);next(r for r in x if r['event']=='resource_cleanup')['gl_error']=1282;bad.append(x)
x=copy.deepcopy(rows);x.pop(next(i for i,r in enumerate(x) if r['event']=='readback' and r['phase']==2));bad.append(x)
x=copy.deepcopy(rows);next(r for r in x if r['event']=='cpu_pattern' and r['format']==0x34323076 and r['phase']==1)['seed']=10;bad.append(x)
x=copy.deepcopy(rows);r=next(r for r in x if r['event']=='readback' and r['case']=='red_rg' and r['phase']==2 and r['plane']==1);r['actual']=copy.deepcopy(a.expected('red_rg',1,1));bad.append(x)
x=copy.deepcopy(rows);r=next(r for r in x if r['event']=='readback' and r['case']=='red_rg' and r['plane']==1);r['actual']=[p[1::-1]+p[2:] for p in r['actual']];bad.append(x)
bad.extend([rows[:-1],rows+[rows[-1]],rows+[rows[0]]])
for value in (None,'true','false',2,-1,1.0,0.0,[],{}):
    x=copy.deepcopy(rows);next(r for r in x if r['event']=='readback')['pass']=value;bad.append(x)
    try:a.wire_bool(value)
    except ValueError:pass
    else:raise AssertionError('invalid boolean accepted')
for key,value in [('surface_planes',2),('cv_planes',1),('root_stride',513),('root_bpe',1),('lock_status',1)]:
    x=copy.deepcopy(rows);next(r for r in x if r['event']=='geometry_allocation' and r['case']=='bgra')[key]=value;bad.append(x)
x=copy.deepcopy(rows);next(r for r in x if r['event']=='geometry' and r['case']=='nv12' and r['plane']==1)['offset']=0;bad.append(x)
x=copy.deepcopy(rows);next(r for r in x if r['event']=='geometry')['base_matches']=False;bad.append(x)
for x in bad:assert analyze(x,code)['exit']==21
assert analyze(rows,20)['exit']==21
assert a.analyze(b'x'*65537,m,0)['exit']==21
assert a.analyze(b'',m,124)['reason']=='hard_deadline'
print('PASS host-only evidence fixtures: supported/rejected mappings and rejection of wrong identity, bad controls/GL, missing phase, stale seed/UV, swapped components, truncation, duplicate summary and output overflow')
spec=importlib.util.spec_from_file_location('bounded',here/'run-bounded-probe.py');b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
with tempfile.TemporaryDirectory(prefix='bounded-plane-probe-',dir=repo.parents[1]) as folder:
    root=Path(folder)
    code=b.run_bounded([sys.executable,'-c','print("single completed invocation")'],root/'normal',timeout=2,cap=256)
    assert code['exit_code']==0 and not code['host_timeout'] and not code['output_cap_exceeded']
    code=b.run_bounded([sys.executable,'-c','import sys;sys.stdout.buffer.write(b"x"*1000000)'],root/'flood',timeout=2,cap=1000)
    assert code['output_cap_exceeded'] and (root/'flood').stat().st_size==1000
    started=time.monotonic();code=b.run_bounded([sys.executable,'-c','import time;time.sleep(10)'],root/'stall',timeout=.1)
    assert code['host_timeout'] and time.monotonic()-started<3
print('PASS actual subprocess cap/deadline/normal completion; no automatic retry')
with tempfile.TemporaryDirectory(prefix='plane-real-geometry-',dir=repo.parents[1]) as folder:
    binary=Path(folder)/'test-geometry'
    subprocess.run(['xcrun','--sdk','macosx','clang','-arch','arm64','-O1','-Wall','-Wextra','-Werror',
        '-Wno-unused-function','-Wno-deprecated-declarations','-fobjc-arc','-fsanitize=address,undefined',
        '-I',str(repo/'phone-tools'),'-framework','Foundation','-framework','CoreVideo','-framework','IOSurface',
        str(here/'test-plane-geometry.m'),'-o',str(binary)],check=True)
    text=subprocess.check_output([str(binary)],text=True);print(text,end='')
    actual=json.loads(text.splitlines()[-1]);assert actual['canonical_true'] is True and actual['canonical_false'] is False
    assert type(actual['legacy_comparison_true']) is int and actual['legacy_comparison_true']==1
    assert type(actual['legacy_comparison_false']) is int and actual['legacy_comparison_false']==0
    assert a.wire_bool(actual['canonical_true']) is a.wire_bool(actual['legacy_comparison_true']) is True
    assert a.wire_bool(actual['canonical_false']) is a.wire_bool(actual['legacy_comparison_false']) is False
    for key in ('invalid_null','invalid_number','invalid_string'):
        try:a.wire_bool(actual[key])
        except ValueError:pass
        else:raise AssertionError('invalid Foundation value accepted')
print('PASS actual host CoreVideo/IOSurface packed0/1 and NV12 views, guarded layout mutations, and real Foundation boolean boxing')
