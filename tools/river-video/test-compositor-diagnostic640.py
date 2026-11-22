#!/usr/bin/env python3
"""Only image count/array capacity differs. Full old/new task fixture policies."""
from pathlib import Path
import argparse,ast,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);repo=Path(__file__).resolve().parents[2];previous=repo/'phone-tools/river-video-compositor-diagnostic.c';updated=repo/'phone-tools/river-video-compositor-diagnostic640.c';sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert updated.read_text().replace('before.count>640','before.count>512').replace('images[640]','images[512]')==previous.read_text()
harness_source=Path(__file__).with_name('test-compositor-diagnostic.py');tree=ast.parse(harness_source.read_text());harness=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='harness' for t in n.targets))
harness=harness.replace('static struct dyld_image_info list[2];','static struct dyld_image_info list[641];\nstatic char unrelated[64]="/usr/lib/unrelated.dylib";')
harness=harness.replace('if(argc!=3)return 2;fault=argv[1];','if(argc!=6)return 2;fault=argv[1];unsigned n=(unsigned)atoi(argv[3]);int position=atoi(argv[4]),second=atoi(argv[5]);if(n>641)return 2;')
old='list[0].imageFilePath=paths[selected];list[0].imageLoadAddress=(const struct mach_header *)&headers[selected];prefix.version=15;prefix.count=1;prefix.array=(uint64_t)list;'
new='for(unsigned i=0;i<641;++i){list[i].imageFilePath=unrelated;list[i].imageLoadAddress=(const struct mach_header *)&headers[0];}if(position>=0 && position<641){list[position].imageFilePath=paths[selected];list[position].imageLoadAddress=(const struct mach_header *)&headers[selected];}prefix.version=15;prefix.count=n;prefix.array=(uint64_t)list;'
assert old in harness;harness=harness.replace(old,new)
old='if(!strcmp(fault,"both_loaded")){list[0].imageFilePath=paths[0];list[0].imageLoadAddress=(const struct mach_header *)&headers[0];list[1].imageFilePath=paths[1];list[1].imageLoadAddress=(const struct mach_header *)&headers[1];prefix.count=2;}'
new='if(!strcmp(fault,"both_loaded") && second>=0 && second<641){list[second].imageFilePath=paths[1-selected];list[second].imageLoadAddress=(const struct mach_header *)&headers[1-selected];}'
assert old in harness;harness=harness.replace(old,new)
harness=harness.replace('char *input[]={"helper","61",argv[2],NULL};', '''if(!strcmp(fault,"wrong_path"))strcat(paths[selected],"-other");
 if(!strcmp(fault,"late_path"))list[n-1].imageFilePath=(const char *)0x1234;
 if(!strcmp(fault,"budget_mid"))read_budget=20000;
 if(!strcmp(fault,"macho_ncmds"))headers[selected].h.ncmds=513;
 char *input[]={"helper","61",argv[2],NULL};''')
binaries={}
for name,source in [('512',previous),('640',updated)]:
 fixture=a.output/('fixture-'+name+'.c');fixture.write_text(harness.replace('SOURCE_PATH',json.dumps(str(source))));binary=a.output/('fixture-'+name)
 subprocess.run(['xcrun','clang','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(fixture),'-o',str(binary)],check=True);binaries[name]=binary.resolve()
cases=[]
def compare(mode,fault,n,position,second=-1):
 results={name:subprocess.run([str(binary),fault,mode,str(n),str(position),str(second)],capture_output=True,timeout=8) for name,binary in binaries.items()}
 positive=fault=='success' and position>=0 and position<n
 for limit,result in results.items():
  expected=124 if fault=='deadline' else (0 if positive and n<=int(limit) else 21)
  assert result.returncode==expected and not result.stderr,(mode,fault,n,position,limit,result.returncode,result.stderr)
  assert len(result.stdout)<=1024 and b'0x' not in result.stdout
  if expected==0:assert b'compositor_identity_ok' in result.stdout and b'indeterminate' not in result.stdout
  if expected==21:assert b'compositor_identity_indeterminate stage=' in result.stdout and b'compositor_identity_ok' not in result.stdout
 if n<=512:assert results['512'].stdout==results['640'].stdout,(mode,fault,n,'unchanged output')
 cases.append({'mode':mode,'fault':fault,'images':n,'target_position':position,'other_position':second,'old_exit':results['512'].returncode,'new_exit':results['640'].returncode,'resource_gate_changes_verdict':results['512'].returncode!=results['640'].returncode,'passed':True})
for mode in ['candidate','rollback']:
 for n in [0,1,511,512,513,570,640,641]:
  for position in sorted(set([0,n//2,n-1]) if n else {-1}):compare(mode,'success',n,position)
 faults=['process_sysctl','process_size','process_name','task_port','task_info','dyld_format','dyld_header','null_array','image_array','image_path','macho_header','macho_command','macho_uuid_missing','macho_ncmds','wrong_uuid','wrong_path','none_loaded','both_loaded','snapshot','short_read','budget','budget_mid','late_path']
 for n in [512,570,640]:
  for fault in faults:compare(mode,fault,n,0,n-1)
 compare(mode,'deadline',512,0)
report={'old_source_sha256':sha(previous),'new_source_sha256':sha(updated),'test_source_sha256':sha(Path(__file__)),'harness_source_sha256':sha(harness_source),'only_capacity_and_array_changed':True,'old_image_limit':512,'new_image_limit':640,'read_budget_bytes':262144,'native_deadline_seconds':5,'host_cap_seconds':8,'output_cap_bytes':1024,'cases':cases,'sanitizers':'address,undefined','task_apis_mocked':True,'memory_read_actual_on_host_fixtures':True,'device_access':False}
(a.output/'report.json').write_text(json.dumps(report,indent=2));print(f'{len(cases)} actual-policy comparisons passed:640 boundaries, observed570 positions, unchanged<=512 and negative gates; no device access')
