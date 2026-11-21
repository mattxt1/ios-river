/* Insert only into the standalone diagnostic, never a system service. */
#import <Foundation/Foundation.h>
#import <objc/objc-exception.h>
#include <dlfcn.h>
#include <execinfo.h>
#include <stdatomic.h>
#include <stdio.h>
#include <unistd.h>
static atomic_uint throws;
static _Thread_local int recording;
__attribute__((constructor)) static void armed(void) {
    fprintf(stderr,"own_process_exception_trace=armed pid=%d max_throws=4 max_frames=16\n",getpid());
}
__attribute__((noreturn)) static void trace_throw(id object) {
    if(!recording && atomic_fetch_add_explicit(&throws,1,memory_order_relaxed)<4) {
        recording=1;
        @try {
            NSException *e=object;
            fprintf(stderr,"originating_objc_throw pid=%d name=%.256s reason=%.512s\n",getpid(),e.name.UTF8String ?: "unknown",e.reason.UTF8String ?: "none");
            void *frames[16];int count=backtrace(frames,16);
            for(int i=0;i<count;++i) {
                Dl_info info={0};dladdr(frames[i],&info);
                fprintf(stderr,"throw_frame=%d pc=%p image=%.256s symbol=%.256s\n",i,frames[i],info.dli_fname ?: "?",info.dli_sname ?: "?");
            }
        }@catch(id ignored){(void)ignored;fprintf(stderr,"exception_description_unavailable\n");}
        recording=0;
    }
    // dyld excludes this interposing image from its own replacement pairs.
    objc_exception_throw(object);__builtin_unreachable();
}
__attribute__((used,section("__DATA,__interpose")))
static const struct {const void *replacement;const void *original;} pair={
    (const void *)trace_throw,(const void *)objc_exception_throw};
