/* Read only the two exact display-alignment properties used by iOS16 VT. */
#include <CoreFoundation/CoreFoundation.h>
#include <mach/mach.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>
typedef mach_port_t io_object_t;
extern CFMutableDictionaryRef IOServiceMatching(const char *name);
extern io_object_t IOServiceGetMatchingService(mach_port_t port,CFDictionaryRef matching);
extern CFTypeRef IORegistryEntrySearchCFProperty(io_object_t entry,const char *plane,CFStringRef key,CFAllocatorRef allocator,uint32_t options);
extern kern_return_t IOObjectRelease(io_object_t object);
static void expired(int sig){(void)sig;_exit(124);}
int main(void) {
 signal(SIGALRM,expired);alarm(5);setvbuf(stdout,NULL,_IOLBF,0);
 CFMutableDictionaryRef match=IOServiceMatching("AppleCLCD");if(!match)return 1;
 io_object_t service=IOServiceGetMatchingService(MACH_PORT_NULL,match); // consumes matching dictionary
 if(!service){puts("display_service=missing");return 1;}
 CFTypeRef plane=IORegistryEntrySearchCFProperty(service,"IOService",CFSTR("DisplayPipePlaneBaseAlignment"),NULL,0);
 CFTypeRef stride=IORegistryEntrySearchCFProperty(service,"IOService",CFSTR("DisplayPipeStrideRequirements"),NULL,0);
 int dictionary=plane && CFGetTypeID(plane)==CFDictionaryGetTypeID();
 CFTypeRef value=dictionary?CFDictionaryGetValue((CFDictionaryRef)plane,CFSTR("PlaneBaseAlignmentLinear")):NULL;
 int number=value && CFGetTypeID(value)==CFNumberGetTypeID();int64_t bytes=0;
 int read=number && CFNumberGetValue((CFNumberRef)value,kCFNumberSInt64Type,&bytes);
 printf("plane_dictionary=%d linear_number=%d linear_bytes=%lld stride_absent=%d stride_default_bytes=64\n",dictionary,number,(long long)bytes,stride==NULL);
 int okay=dictionary && read && bytes==64 && !stride;
 if(plane)CFRelease(plane);if(stride)CFRelease(stride);IOObjectRelease(service);return !okay;
}
