/* Bounded plain HTTP check for one synthetic River test page. */
#include <arpa/inet.h>
#include <CommonCrypto/CommonDigest.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

static double deadline;
static double seconds(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t);
    return t.tv_sec+t.tv_nsec/1e9;
}
static void expired(int sig) { (void)sig; _exit(124); }
static int ready(int fd, short events) {
    for (;;) {
        double left=deadline-seconds();
        if(left<=0) return 0;
        struct pollfd p={.fd=fd,.events=events};
        int rc=poll(&p,1,(int)(left*1000)+1);
        if(rc<0 && errno==EINTR) continue;
        return rc>0 && !(p.revents&POLLNVAL);
    }
}
int main(int argc,char **argv) {
    if(argc!=6) { fprintf(stderr,"usage: river-video-http-check IPV4 PORT PATH BYTES SHA256\n"); return 2; }
    signal(SIGALRM,expired);signal(SIGPIPE,SIG_IGN);alarm(12);
    setvbuf(stdout,NULL,_IOLBF,0);deadline=seconds()+10;
    char *end=NULL;
    long port=strtol(argv[2],&end,10);
    if(!*argv[2] || *end || port<1 || port>65535) return 2;
    long expected=strtol(argv[4],&end,10);
    if(!*argv[4] || *end || expected<1 || expected>65536 || strlen(argv[5])!=64 ||
       strspn(argv[5],"0123456789abcdef")!=64 || argv[3][0]!='/' ||
       strlen(argv[3])>512 || strpbrk(argv[3],"\r\n ")) return 2;
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_port=htons((unsigned short)port)};
    if(inet_pton(AF_INET,argv[1],&addr.sin_addr)!=1) return 2;
    int fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0) return 1;
    int flags=fcntl(fd,F_GETFL);if(flags<0 || fcntl(fd,F_SETFL,flags|O_NONBLOCK)<0) return 1;
    int rc=connect(fd,(struct sockaddr *)&addr,sizeof(addr));
    if(rc<0 && errno!=EINPROGRESS) { perror("connect");close(fd);return 1; }
    int error=0;socklen_t error_size=sizeof(error);
    if(!ready(fd,POLLOUT) || getsockopt(fd,SOL_SOCKET,SO_ERROR,&error,&error_size) || error) {
        fprintf(stderr,"connect_failed error=%d\n",error);close(fd);return 1;
    }
    char request[1024];int length=snprintf(request,sizeof(request),
        "GET %s HTTP/1.1\r\nHost: %s:%ld\r\nConnection: close\r\nCache-Control: no-cache\r\n\r\n",argv[3],argv[1],port);
    size_t sent=0;
    while(sent<(size_t)length) {
        if(!ready(fd,POLLOUT)) {close(fd);return 124;}
        ssize_t n=send(fd,request+sent,(size_t)length-sent,0);
        if(n<0 && (errno==EINTR || errno==EAGAIN)) continue;
        if(n<=0) {close(fd);return 1;}sent+=(size_t)n;
    }
    char response[81921];size_t used=0;
    for(;;) {
        if(!ready(fd,POLLIN)) {close(fd);return 124;}
        ssize_t n=recv(fd,response+used,sizeof(response)-1-used,0);
        if(n<0 && (errno==EINTR || errno==EAGAIN)) continue;
        if(n<0) {close(fd);return 1;}if(!n) break;
        used+=(size_t)n;if(used==sizeof(response)-1) {close(fd);return 1;}
    }
    close(fd);response[used]=0;
    char *body=strstr(response,"\r\n\r\n");
    if(!body || body-response>16384 || strncmp(response,"HTTP/1.1 200 ",13)) {
        fprintf(stderr,"http_status_or_header_failed\n");return 1;
    }
    body+=4;size_t bytes=used-(size_t)(body-response);
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];char hex[65];
    CC_SHA256(body,(CC_LONG)bytes,digest);
    for(unsigned i=0;i<sizeof(digest);++i) snprintf(hex+i*2,3,"%02x",digest[i]);
    int okay=bytes==(size_t)expected && !strcmp(hex,argv[5]);
    printf("http_status=200 bytes=%zu sha256=%s exact_page=%d\n",bytes,hex,okay);
    return !okay;
}
