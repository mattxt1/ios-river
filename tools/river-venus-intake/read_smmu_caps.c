/* Fixed512-byte read; no size probe, trigger retry or device transport. */
#include <sys/types.h>
#include <sys/sysctl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
int main(void)
{
 char result[512]={0};size_t bytes=sizeof(result);
 if(sysctlbyname("debug.river_venus_smmu_caps",result,&bytes,NULL,0)){perror("river_venus_smmu_caps");return 1;}
 if(!bytes||bytes>sizeof(result)||result[bytes-1]||strnlen(result,sizeof(result))!=bytes-1){fputs("invalid fixed result\n",stderr);return 2;}
 if(fwrite(result,1,bytes-1,stdout)!=bytes-1||fputc('\n',stdout)==EOF)return 3;
 return 0;
}
