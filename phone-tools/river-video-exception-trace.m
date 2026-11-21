/* Linked only into the standalone diagnostic. No loader or service changes. */
#import <Foundation/Foundation.h>
#import <objc/objc-exception.h>
#include <dlfcn.h>
#include <execinfo.h>
#include <stdatomic.h>
#include <stdio.h>
#include <unistd.h>
static atomic_uint throws;
static _Thread_local int recording;
static objc_exception_preprocessor previous;
static id trace_exception(id object) {
    // Preserve an existing runtime preprocessor's result and normal throw flow.
    if(previous)object=previous(object);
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
    return object;
}
int river_video_install_exception_trace(void) {
    typedef objc_exception_preprocessor (*Install)(objc_exception_preprocessor);
    Install install=dlsym(RTLD_DEFAULT,"objc_setExceptionPreprocessor");
    if(!install){fprintf(stderr,"own_process_exception_trace=unavailable\n");return 1;}
    previous=install(trace_exception);
    fprintf(stderr,"own_process_exception_trace=armed mechanism=runtime-preprocessor pid=%d max_throws=4 max_frames=16\n",getpid());
    return 0;
}
