/* SPDX-License-Identifier: MIT
 * Read-only exact candidate verification. No chmod, rename, unlink or target write.
 * verify: same owner/mode/hash/single-fd+path-inode gates, native25s.
 * identity: explicitly metadata-only current-state check for a short verified lease.
 */
#include <CommonCrypto/CommonDigest.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#define DEST "/private/var/tmp/river-video-nv12-v1.dylib"
#define BYTES 20091616u
#define HASH "68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715"
static void deadline(int sig){(void)sig;static const char text[]="candidate_access_timeout\n";(void)write(STDOUT_FILENO,text,sizeof(text)-1);_exit(124);}
static uint64_t clock_ms(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))return 0;return (uint64_t)t.tv_sec*1000+(uint64_t)t.tv_nsec/1000000;}
static int owned(const struct stat *st){
#ifdef ACCESS_HOST_TEST
 return st->st_uid==geteuid();
#else
 return st->st_uid==0;
#endif
}
static void identity(const char *kind,const struct stat *st){
 unsigned uid=(unsigned)st->st_uid;
#ifdef ACCESS_HOST_TEST
 if(st->st_uid==geteuid())uid=0;
#endif
 printf("%s dev=%llu ino=%llu uid=%u mode=%04o links=%llu bytes=%lld mtime_s=%lld mtime_ns=%ld ctime_s=%lld ctime_ns=%ld\n",kind,(unsigned long long)st->st_dev,(unsigned long long)st->st_ino,uid,(unsigned)(st->st_mode&07777),(unsigned long long)st->st_nlink,(long long)st->st_size,(long long)st->st_mtimespec.tv_sec,st->st_mtimespec.tv_nsec,(long long)st->st_ctimespec.tv_sec,st->st_ctimespec.tv_nsec);
}
int main(int argc,char **argv){
 if(argc!=2 || (strcmp(argv[1],"verify") && strcmp(argv[1],"identity")))return 2;
 int full=!strcmp(argv[1],"verify");const char *path=DEST;
#ifdef ACCESS_HOST_TEST
 extern char *getenv(const char *);path=getenv("ACCESS_TEST_PATH");if(!path)return 2;
#endif
 setvbuf(stdout,NULL,_IOLBF,0);signal(SIGALRM,deadline);alarm(full?25:5);uint64_t start=clock_ms();const char *stage="open";int fd=-1,okay=0;size_t total=0;
 if(full)puts("candidate_access_begin native_seconds=25 bytes_limit=20091616");
 fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);if(fd<0)goto done;
 struct stat st,now;stage="metadata";
 if(fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_nlink!=1 || st.st_size!=BYTES || !owned(&st))goto done;
 if((st.st_mode&07777)!=0700 && (st.st_mode&07777)!=0755)goto done;
 if(full){
  stage="read_hash";CC_SHA256_CTX ctx;CC_SHA256_Init(&ctx);unsigned char buf[16384],hash[32];ssize_t n;
  while((n=read(fd,buf,sizeof(buf)))>0){total+=(size_t)n;if(total>BYTES)goto done;CC_SHA256_Update(&ctx,buf,(CC_LONG)n);}
  if(n<0 || total!=BYTES)goto done;
  stage="hash";CC_SHA256_Final(hash,&ctx);char hex[65];for(unsigned i=0;i<32;++i)snprintf(hex+2*i,3,"%02x",hash[i]);if(strcmp(hex,HASH))goto done;
 }
 stage="path_inode";if(lstat(path,&now) || now.st_dev!=st.st_dev || now.st_ino!=st.st_ino)goto done;
 stage="final_mode";if(fstat(fd,&now) || (now.st_mode&07777)!=0755)goto done;
 /* Metadata-only checks never claim a hash; the host requires a prior full receipt. */
 if(!full && (!S_ISREG(now.st_mode) || now.st_nlink!=1 || now.st_size!=BYTES || !owned(&now)))goto done;
 identity(full?"candidate_access_identity":"candidate_identity_only",&now);
 if(full){printf("candidate_access_hash_ok bytes=20091616 elapsed_ms=%llu\n",(unsigned long long)(clock_ms()-start));puts("candidate_access_ok mode=0755 owner=root bytes=20091616 sha256=" HASH);}
 okay=1;
 done:if(fd>=0)close(fd);if(!okay)printf("candidate_access_indeterminate stage=%s code=%d bytes=%zu elapsed_ms=%llu\n",stage,errno,total,(unsigned long long)(clock_ms()-start));return okay?0:21;
}
