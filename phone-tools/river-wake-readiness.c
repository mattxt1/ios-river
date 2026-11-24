/* One root-only read-only snapshot. No controls, polling, suspend or retries. */
#include <sys/types.h>
#include <sys/sysctl.h>
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <string.h>
#include <stdlib.h>
static void expired(int sig) { (void)sig; _exit(124); }
int main(int argc, char **argv) {
 (void)argv;
 if (argc != 1) return 2;
 if (geteuid() != 0) return 77;
 signal(SIGALRM, expired); alarm(3);
 char args[1024]={0}, wake[512]={0}; size_t len=sizeof(args);
 struct timeval boot; size_t n=sizeof(boot);
 mach_timebase_info_data_t scale;
 uint64_t cb=mach_continuous_time(), ab=mach_absolute_time();
 if (sysctlbyname("kern.bootargs",args,&len,NULL,0) || len>sizeof(args) || !memchr(args,0,len) ||
     sysctlbyname("kern.boottime",&boot,&n,NULL,0) || n!=sizeof(boot) || mach_timebase_info(&scale)!=KERN_SUCCESS) return 20;
 len=sizeof(wake);
 if (sysctlbyname("debug.river_wake_readiness",wake,&len,NULL,0) || len>sizeof(wake) || !memchr(wake,0,len)) return 21;
 host_cpu_load_info_data_t cpu; mach_msg_type_number_t count=HOST_CPU_LOAD_INFO_COUNT;
 mach_port_t host=mach_host_self();kern_return_t kr=host_statistics(host,HOST_CPU_LOAD_INFO,(host_info_t)&cpu,&count);mach_port_deallocate(mach_task_self(),host);
 if (kr!=KERN_SUCCESS || count!=HOST_CPU_LOAD_INFO_COUNT) return 22;
 uint64_t ae=mach_absolute_time(), ce=mach_continuous_time();
 printf("snapshot_protocol=1 boot_s=%lld boot_us=%d continuous_begin=%llu continuous_end=%llu absolute_begin=%llu absolute_end=%llu timebase_numer=%u timebase_denom=%u\n",
  (long long)boot.tv_sec,boot.tv_usec,(unsigned long long)cb,(unsigned long long)ce,(unsigned long long)ab,(unsigned long long)ae,scale.numer,scale.denom);
 printf("%s\n",wake);
 printf("cpu_user=%u cpu_system=%u cpu_idle=%u cpu_nice=%u accounting=scheduler_ticks hardware_residency=unmeasured\n",cpu.cpu_ticks[CPU_STATE_USER],cpu.cpu_ticks[CPU_STATE_SYSTEM],cpu.cpu_ticks[CPU_STATE_IDLE],cpu.cpu_ticks[CPU_STATE_NICE]);
 printf("boot_arguments=%s\n",args);
 return 0;
}
