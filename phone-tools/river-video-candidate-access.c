/* SPDX-License-Identifier: MIT
 * Exact owned candidate only: grant mobile-readable mode after full hash check.
 */
#include <CommonCrypto/CommonDigest.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#define DEST "/private/var/tmp/river-video-nv12-v1.dylib"
static void deadline(int sig){(void)sig;_exit(124);}
int main(int argc,char **argv){
 if(argc!=2 || (strcmp(argv[1],"prepare") && strcmp(argv[1],"verify")))return 2;
 const char *path=DEST;
#ifdef ACCESS_HOST_TEST
 extern char *getenv(const char *);path=getenv("ACCESS_TEST_PATH");if(!path)return 2;
#endif
 signal(SIGALRM,deadline);alarm(5);
 int fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);if(fd<0)return 21;
 struct stat st,now;int okay=0;
 if(fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_nlink!=1 || st.st_size!=20091616)goto done;
#ifdef ACCESS_HOST_TEST
 if(st.st_uid!=geteuid())goto done;
#else
 if(st.st_uid!=0)goto done;
#endif
 if((st.st_mode&07777)!=0700 && (st.st_mode&07777)!=0755)goto done;
 CC_SHA256_CTX ctx;CC_SHA256_Init(&ctx);unsigned char buf[16384],hash[32];size_t total=0;ssize_t n;
 while((n=read(fd,buf,sizeof(buf)))>0){total+=(size_t)n;if(total>20091616)goto done;CC_SHA256_Update(&ctx,buf,(CC_LONG)n);}
 if(n<0 || total!=20091616)goto done;
 CC_SHA256_Final(hash,&ctx);char hex[65];for(unsigned i=0;i<32;++i)snprintf(hex+2*i,3,"%02x",hash[i]);
 if(strcmp(hex,"68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715"))goto done;
 if(lstat(path,&now) || now.st_dev!=st.st_dev || now.st_ino!=st.st_ino)goto done;
 if(!strcmp(argv[1],"prepare") && (fchmod(fd,0755) || fsync(fd)))goto done;
 if(fstat(fd,&now) || (now.st_mode&07777)!=0755)goto done;
 puts("candidate_access_ok mode=0755 owner=root bytes=20091616 sha256=68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715");okay=1;
 done:close(fd);return okay?0:21;
}
