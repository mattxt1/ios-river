#!/usr/bin/env python3
"""Actual old/new read-only verify policy, with syscall faults and scaled alarms."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('artifact',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);repo=Path(__file__).resolve().parents[2];data=a.artifact.read_bytes();assert hashlib.sha256(data).hexdigest()=='68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715'
harness='''#include <CommonCrypto/CommonDigest.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
static unsigned test_alarm(unsigned);static ssize_t test_read(int,void *,size_t);static int test_fstat(int,struct stat *);static int test_lstat(const char *,struct stat *);
#define alarm test_alarm
#define read test_read
#define fstat test_fstat
#define lstat test_lstat
#define main helper_main
#define ACCESS_HOST_TEST 1
#include SOURCE_PATH
#undef main
#undef alarm
#undef read
#undef fstat
#undef lstat
static const char *fault;static unsigned stats,reads;static int extra;
static unsigned test_alarm(unsigned seconds){return alarm(seconds/5);}
static ssize_t test_read(int fd,void *out,size_t size){
 ++reads;if(!strcmp(fault,"read_error")){errno=EIO;return -1;}if(!strcmp(fault,"short_read") && reads>3)return 0;
 if(!strcmp(fault,"stall"))sleep(10);if(!strcmp(fault,"slow"))usleep(2000);
 ssize_t n=read(fd,out,size);if(n==0 && !strcmp(fault,"extra_read") && !extra++){((char *)out)[0]='x';return 1;}return n;
}
static int test_fstat(int fd,struct stat *st){
 ++stats;if(!strcmp(fault,"stat_error")){errno=EIO;return -1;}int rc=fstat(fd,st);
 if(!rc && !strcmp(fault,"wrong_owner"))++st->st_uid;
 if(!rc && !strcmp(fault,"post_mode") && stats>1)st->st_mode=(st->st_mode&~07777)|0777;return rc;
}
static int test_lstat(const char *path,struct stat *st){
 if(!strcmp(fault,"lstat_error")){errno=EIO;return -1;}
 if(!strcmp(fault,"replace_inode")){char old[1024];snprintf(old,sizeof(old),"%s.old",path);if(rename(path,old))return -1;int fd=open(path,O_CREAT|O_EXCL|O_WRONLY,0755);if(fd<0)return -1;(void)write(fd,"foreign",7);close(fd);}
 return lstat(path,st);
}
int main(int argc,char **argv){if(argc!=4)return 2;fault=argv[2];setenv("ACCESS_TEST_PATH",argv[1],1);char *input[]={"helper",argv[3],NULL};return helper_main(2,input);}
'''
binaries={}
for name,source in [('old',repo/'phone-tools/river-video-candidate-access.c'),('resume',repo/'phone-tools/river-video-access-resume.c')]:
 path=a.output/('fixture-'+name+'.c');path.write_text(harness.replace('SOURCE_PATH',json.dumps(str(source))));binary=a.output/('fixture-'+name)
 subprocess.run(['xcrun','clang','-O1','-g','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-fsanitize=address,undefined',str(path),'-o',str(binary)],check=True);binaries[name]=binary.resolve()
cases=[]
for case in ['valid','mode700','bad_mode','corrupt','short_file','large_file','symlink','hardlink','directory','wrong_owner','stat_error','lstat_error','replace_inode','post_mode','read_error','short_read','extra_read','slow','stall']:
 results={}
 for name,binary in binaries.items():
  with tempfile.TemporaryDirectory(dir=a.output) as temp:
   target=Path(temp)/'candidate';target.write_bytes(data);target.chmod(0o755);selected=target
   if case=='mode700':target.chmod(0o700)
   if case=='bad_mode':target.chmod(0o777)
   if case=='corrupt':target.write_bytes(bytes([data[0]^1])+data[1:])
   if case=='short_file':target.write_bytes(data[:100])
   if case=='large_file':target.write_bytes(data+b'x')
   if case=='symlink':selected=Path(temp)/'link';selected.symlink_to(target)
   if case=='hardlink':os.link(target,Path(temp)/'link')
   if case=='directory':selected=Path(temp)
   before=(target.read_bytes(),target.stat().st_mode&0o777)
   run=subprocess.run([str(binary),str(selected),case,'verify'],capture_output=True,timeout=8);expected=0 if case=='valid' or (case=='slow' and name=='resume') else (124 if case=='stall' or (case=='slow' and name=='old') else 21)
   assert run.returncode==expected and not run.stderr,(case,name,run.returncode,run.stderr)
   assert len(run.stdout)<=1024
   if case!='replace_inode':assert (target.read_bytes(),target.stat().st_mode&0o777)==before,(case,'target changed')
   if name=='resume' and expected==0:assert run.stdout.splitlines()[-1]==b'candidate_access_ok mode=0755 owner=root bytes=20091616 sha256=68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715'
   results[name]={'exit':run.returncode,'output':run.stdout.decode()}
 assert results['old']['exit']==results['resume']['exit'] or case=='slow'
 cases.append({'case':case,'results':results,'passed':True})
with tempfile.TemporaryDirectory(dir=a.output) as temp:
 target=Path(temp)/'candidate';target.write_bytes(data);target.chmod(0o755)
 for mode,expected in [('identity',0),('prepare',2)]:
  run=subprocess.run([str(binaries['resume']),str(target),'valid',mode],capture_output=True,timeout=3);assert run.returncode==expected and not run.stderr
  if mode=='identity':assert run.stdout.startswith(b'candidate_identity_only ') and b'candidate_access_ok' not in run.stdout
  assert target.read_bytes()==data and target.stat().st_mode&0o777==0o755
  cases.append({'case':mode,'exit':run.returncode,'passed':True})
source=repo/'phone-tools/river-video-access-resume.c'
assert all(word not in source.read_text() for word in ['fchmod(', 'fsync(', 'rename(', 'unlink('])
report={'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'old_source_sha256':hashlib.sha256((repo/'phone-tools/river-video-candidate-access.c').read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'actual_artifact_sha256':hashlib.sha256(data).hexdigest(),'cases':cases,'sanitizers':'address,undefined','deadline_scale':'host fixtures divide native alarm by5; production25/5 unchanged','target_read_only_verified':True,'device_access':False}
(a.output/'report.json').write_text(json.dumps(report,indent=2));print(len(cases),'actual read-only access/identity cases passed; old verify verdicts preserved except intended longer deadline; no device access')
