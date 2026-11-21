/* Bounded compositor readback for the coordinated UIKit clip test. */
#include <IOSurface/IOSurfaceRef.h>
#include <CoreFoundation/CoreFoundation.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <unistd.h>
#include <signal.h>
#include <time.h>
#include <zlib.h>

static void hard_exit(int signal_number) { (void)signal_number; _exit(124); }
static uint64_t now_ns(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC,&now);
    return (uint64_t)now.tv_sec*1000000000+now.tv_nsec;
}

int main(void)
{
    signal(SIGALRM,hard_exit);
    alarm(18);
    setvbuf(stdout,NULL,_IOLBF,0);
    uint64_t start=now_ns();
    puts("capture_ready");
    // 90 reads, alternating the two observed compositor canvases. A full
    // image every fourth read preserves about eleven seconds of playback.
    for (unsigned i=0; i<90 && now_ns()-start<15000000000ULL; ++i) {
        unsigned id=(i&1)?4:2;
        IOSurfaceRef surface=IOSurfaceLookup(id);
        if (!surface) { printf("capture index=%u unavailable=%u\n",i,id); usleep(150000); continue; }
        size_t width=IOSurfaceGetWidth(surface),height=IOSurfaceGetHeight(surface);
        size_t stride=IOSurfaceGetBytesPerRow(surface);
        if (width!=1125 || height!=2436 || IOSurfaceGetBytesPerElement(surface)!=4 || stride<width*4 ||
            IOSurfaceLock(surface,kIOSurfaceLockReadOnly,NULL)) {
            CFRelease(surface);
            printf("capture index=%u invalid_surface=%u\n",i,id);
            usleep(150000);
            continue;
        }
        const uint8_t *pixels=IOSurfaceGetBaseAddress(surface);
        unsigned out_w=(unsigned)width/5,out_h=(unsigned)height/5;
        size_t capacity=(size_t)out_w*out_h*3+64;
        uint8_t *frame=pixels?malloc(capacity):NULL;
        uint64_t hash=14695981039346656037ULL;
        size_t length=0;
        if (frame) {
            int header=snprintf((char *)frame,64,"P6\n%u %u\n255\n",out_w,out_h);
            uint8_t *out=frame+header;
            for(unsigned y=0;y<out_h;++y) for(unsigned x=0;x<out_w;++x) {
                const uint8_t *pixel=pixels+y*5*stride+x*20;
                *out++=pixel[2]; *out++=pixel[1]; *out++=pixel[0];
                // Hash the video region, excluding the status and controls.
                if(x>=12 && x<213 && y>=175 && y<288) {
                    hash^=pixel[0]; hash*=1099511628211ULL;
                    hash^=pixel[1]; hash*=1099511628211ULL;
                    hash^=pixel[2]; hash*=1099511628211ULL;
                }
            }
            length=(size_t)(out-frame);
        }
        IOSurfaceUnlock(surface,kIOSurfaceLockReadOnly,NULL);
        CFRelease(surface);
        printf("capture index=%u time_ns=%llu surface=%u video_hash=%016llx\n",i,
            (unsigned long long)now_ns(),id,(unsigned long long)hash);
        if (frame && i%4==0) {
            uLongf size=compressBound(length);
            uint8_t *packed=malloc(size);
            if(packed && compress2(packed,&size,frame,length,Z_BEST_SPEED)==Z_OK) {
                printf("frame index=%u data=",i);
                for(uLongf j=0;j<size;++j) printf("%02x",packed[j]);
                putchar('\n');
            }
            free(packed);
        }
        free(frame);
        usleep(150000);
    }
    puts("capture_complete");
    return 0;
}
