/* Read only bounded exception records added to one diagnostic stderr file. */
#include <CommonCrypto/CommonDigest.h>
#include <ctype.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdio.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#define LIMIT (1024*1024)
#define WINDOW (128*1024)
static int number(const char *s,uint64_t *out) {
    if(!*s || strspn(s,"0123456789")!=strlen(s))return 0;
    char *end;*out=strtoull(s,&end,10);return !*end;
}
static int allowed(const char *path) {
#ifndef RIVER_ORIGIN_HOST_TEST
    const char *prefix="/private/var/tmp/river-mediaserverd-origin-";
    if(strncmp(path,prefix,strlen(prefix)))return 0;
    path+=strlen(prefix);
#else
    const char *name=strrchr(path,'/');path=name?name+1:path;
    const char *prefix="river-mediaserverd-origin-";
    if(strncmp(path,prefix,strlen(prefix)))return 0;path+=strlen(prefix);
#endif
    return strlen(path)==20 && strspn(path,"0123456789abcdef")==16 && !strcmp(path+16,".log");
}
static int hash_prefix(int fd,uint64_t size,char hex[65]) {
    CC_SHA256_CTX ctx;CC_SHA256_Init(&ctx);unsigned char data[4096],hash[32];uint64_t offset=0;
    while(offset<size) {
        size_t want=size-offset<sizeof(data)?(size_t)(size-offset):sizeof(data);
        ssize_t n=pread(fd,data,want,(off_t)offset);if(n<=0)return 0;
        CC_SHA256_Update(&ctx,data,(CC_LONG)n);offset+=(size_t)n;
    }
    CC_SHA256_Final(hash,&ctx);for(unsigned i=0;i<32;++i)snprintf(hex+i*2,3,"%02x",hash[i]);return 1;
}
static unsigned lines,frames;
static int addresses_only;
static void stack_addresses(const char *text) {
    while(frames<16 && lines<32) {
        const char *pc=strstr(text,"0x");if(!pc)break;
        size_t count=0;while(isxdigit((unsigned char)pc[2+count]))++count;
        if(count>=8 && count<=16) {
            printf("origin_frame: pc=%.*s\n",(int)(count+2),pc);++frames;++lines;
        }
        text=pc+2+count;
    }
}
static void filter(char *data,size_t size) {
    data[size]=0;char *cursor=data;int stack=0;
    while(*cursor && lines<32) {
        char *end=strchr(cursor,'\n');if(end)*end=0;
        int header=strstr(cursor,"Terminating app due to uncaught exception")!=NULL ||
            strstr(cursor,"libc++abi: terminating due to")!=NULL ||
            strstr(cursor,"ASSERTION FAILURE")!=NULL || strstr(cursor,"Assertion failed:")!=NULL;
        char *first=strstr(cursor,"First throw call stack:");
        if(header){if(!addresses_only){printf("origin: %.1024s\n",cursor);++lines;}stack=0;}
        if(first){if(!addresses_only){printf("origin: *** First throw call stack:\n");++lines;}stack=1;stack_addresses(first+strlen("First throw call stack:"));}
        else if(stack)stack_addresses(cursor);
        if(stack && strchr(cursor,')'))stack=0;
        if(!end)break;cursor=end+1;
    }
}
static void timed_out(int signal_number){(void)signal_number;_exit(124);}
int main(int argc,char **argv) {
    signal(SIGALRM,timed_out);alarm(5);
    if(argc<3 || !allowed(argv[2]))return 2;
    int meta=!strcmp(argv[1],"meta"),window=!strcmp(argv[1],"window") || !strcmp(argv[1],"stack-window");
    addresses_only=!strcmp(argv[1],"stack-window");
    if((meta && argc!=3)||(window && argc!=8)||(!meta&&!window))return 2;
    int fd=open(argv[2],O_RDONLY|O_NOFOLLOW|O_CLOEXEC);if(fd<0)return 1;
    struct stat st;if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_size<0||st.st_size>LIMIT){close(fd);return 1;}
    char hash[65];
    if(meta) {
        if(!hash_prefix(fd,(uint64_t)st.st_size,hash)){close(fd);return 1;}
        printf("{\"device\":%llu,\"inode\":%llu,\"size\":%llu,\"sha256\":\"%s\"}\n",(unsigned long long)st.st_dev,(unsigned long long)st.st_ino,(unsigned long long)st.st_size,hash);close(fd);return 0;
    }
    uint64_t before,after,device,inode;
    if(!number(argv[3],&before)||!number(argv[4],&after)||!number(argv[5],&device)||!number(argv[6],&inode)||
       strlen(argv[7])!=64 || strspn(argv[7],"0123456789abcdef")!=64 || before>after || after>(uint64_t)st.st_size ||
       device!=(uint64_t)st.st_dev || inode!=(uint64_t)st.st_ino || !hash_prefix(fd,before,hash)||strcmp(hash,argv[7])) {close(fd);return 1;}
    size_t delta=(size_t)(after-before),first=delta>WINDOW?WINDOW/2:delta;
    char *data=malloc(WINDOW+1);if(!data){close(fd);return 1;}
    if(first && pread(fd,data,first,(off_t)before)!=(ssize_t)first){free(data);close(fd);return 1;}
    filter(data,first);
    if(delta>WINDOW) {
        size_t tail=WINDOW/2;
        if(pread(fd,data,tail,(off_t)(after-tail))!=(ssize_t)tail){free(data);close(fd);return 1;}
        filter(data,tail);
    }
    printf("origin_summary window_bytes=%zu scanned_bytes=%zu selected_lines=%u selected_frames=%u gap_bytes=%zu\n",
        delta,delta>WINDOW?WINDOW:delta,lines,frames,delta>WINDOW?delta-WINDOW:0);
    free(data);close(fd);return 0;
}
