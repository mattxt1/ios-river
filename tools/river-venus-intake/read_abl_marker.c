/* Single root-only read of the cached /chosen marker; no discovery or controls. */
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>
int main(void)
{
 if (geteuid()!=0) return 77;
 io_registry_entry_t entry=IORegistryEntryFromPath(MACH_PORT_NULL,"IODeviceTree:/chosen");
 if (!entry) return 69;
 CFTypeRef value=IORegistryEntryCreateCFProperty(entry,CFSTR("RiverVenusReservationCheck"),kCFAllocatorDefault,0);
 IOObjectRelease(entry);
 if (!value) return 69;
 if (CFGetTypeID(value)!=CFDataGetTypeID() || CFDataGetLength((CFDataRef)value)!=64) {CFRelease(value);return 65;}
 uint8_t b[64];CFDataGetBytes((CFDataRef)value,CFRangeMake(0,64),b);CFRelease(value);
 uint32_t r[16];for(unsigned i=0;i<16;i++)r[i]=(uint32_t)b[i*4]|(uint32_t)b[i*4+1]<<8|(uint32_t)b[i*4+2]<<16|(uint32_t)b[i*4+3]<<24;
 if (r[0]!=0x56525331 || r[1]!=1 || r[2]!=64 || r[3]>2 || r[4]>1024*1024 || r[5]>1 ||
     r[9]>65536 || r[10]!=0x80000000 || r[11]!=0x800000 || r[13]>1 || r[14]>1 || r[15]!=0 ||
     (r[13]&&r[3]) || r[14]!=(r[13]&&r[5]&&!r[7])) return 65;
 printf("{\"schema\":1,\"parse_status\":%u,\"FDT_bytes\":%u,\"RAM_covers_proposal\":%u,\"fixed_ranges\":%u,\"collisions\":%u,\"dynamic_unassigned\":%u,\"tokens\":%u,\"base\":%u,\"size\":%u,\"memreserve_entries\":%u,\"complete\":%u,\"geometry_matches\":%u,\"RAM_reserved\":0,\"PAS_performed\":0}\n",r[3],r[4],r[5],r[6],r[7],r[8],r[9],r[10],r[11],r[12],r[13],r[14]);
 return 0;
}
