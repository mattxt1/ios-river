/* Root-only read-only baseline. Emit one lifecycle line instead of a full log. */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <sys/sysctl.h>
#include <sys/time.h>

static int lifecycle_marker(const char *buffer, size_t length)
{
    const char *latest = NULL;
    size_t latest_size = 0;
    for (size_t offset = 0; offset < length;) {
        size_t end = offset;
        while (end < length && buffer[end] && buffer[end] != '\n') ++end;
        size_t size = end - offset;
        if (size && size < 512) {
            char line[512];
            memcpy(line,buffer+offset,size);
            line[size] = 0;
            if (strstr(line,"RIVER BT: stage=") && strstr(line,"local_fstate=")) {
                latest = buffer + offset;
                latest_size = size;
            }
        }
        offset = end + 1;
    }
    if (!latest) return 1;
    printf("0362_lifecycle_marker=%.*s\n",(int)latest_size,latest);
    return 0;
}

static void boot_time_output(const struct timeval *boot)
{
    printf("boot_seconds=%lld boot_microseconds=%d\n",(long long)boot->tv_sec,boot->tv_usec);
}

#ifdef RIVER_VIDEO_BOOT_CHECK_TEST
#include <assert.h>
int main(int argc, char **argv)
{
    const struct timeval example={.tv_sec=1795233600,.tv_usec=123456};
    boot_time_output(&example);
    const char old[]="RIVER BT: stage=opened channel=CMD local=2 remote=2\n";
    const char current[]="old\0[250]: RIVER BT: stage=opened channel=CMD local_fstate=1 remote_fstate=0\n";
    assert(lifecycle_marker(old,sizeof(old)) == 1);
    assert(lifecycle_marker(current,sizeof(current)) == 0);
    assert(lifecycle_marker(current,3) == 1);
    puts("PASS old, current and truncated lifecycle-marker checks");
    if (argc == 2) {
        FILE *file=fopen(argv[1],"rb");
        assert(file);
        static char retained[1024*1024];
        size_t count=fread(retained,1,sizeof(retained),file);
        assert(!ferror(file));
        fclose(file);
        assert(lifecycle_marker(retained,count)==0);
        puts("PASS retained 0362 kernel evidence");
    }
    return 0;
}
#else
extern int proc_kmsgbuf(void *, uint32_t);
int main(void)
{
    struct timeval boot;
    size_t size=sizeof(boot);
    if (sysctlbyname("kern.boottime",&boot,&size,NULL,0) || size != sizeof(boot)) return 1;
    boot_time_output(&boot);
    static char buffer[1024*1024];
    int count=proc_kmsgbuf(buffer,sizeof(buffer));
    if (count<0 || (unsigned)count>sizeof(buffer)) return 1;
    return lifecycle_marker(buffer,(size_t)count);
}
#endif
