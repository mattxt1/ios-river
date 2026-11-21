#include <sys/types.h>
#include <sys/sysctl.h>
#include <sys/stat.h>
#include <stdio.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <stdbool.h>
#include <zlib.h>
#include <CommonCrypto/CommonDigest.h>
static int metadata_test(const char *path) {
 unsigned char data[7516];struct stat st;
 int fd=open(path,O_RDONLY|O_NOFOLLOW);
 if(fd<0) {perror(path);return 1;}
 if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_size!=(off_t)sizeof(data)) {
  fprintf(stderr,"Expected regular 7516-byte stock ADSP metadata file\n");close(fd);return 1;
 }
 size_t n=0;
 while(n<sizeof(data)) {
  ssize_t count=read(fd,data+n,sizeof(data)-n);
  if(count<0&&errno==EINTR) continue;
  if(count<=0) {fprintf(stderr,"Incomplete metadata read\n");close(fd);return 1;}
  n+=(size_t)count;
 }
 close(fd);
 if(sysctlbyname("debug.river_adsp_metadata",NULL,NULL,data,sizeof(data))) {
  perror("ADSP metadata authentication");return 1;
 }
 return 0;
}
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
static int verify_image(gzFile image) {
 static const unsigned char expected[32]={
  0xf3,0x25,0x94,0x2f,0x83,0x05,0x73,0x64,0xdc,0xab,0xe7,0x59,0xd3,0x50,0xb4,0x04,
  0x39,0xfa,0x08,0xc2,0xe4,0xed,0xe9,0x08,0x53,0x05,0x0e,0x15,0xa5,0x2e,0x01,0xa5};
 CC_SHA256_CTX ctx;unsigned char buf[0x4000],digest[32];size_t total=0;
 CC_SHA256_Init(&ctx);
 for(;;) {
  int n=gzread(image,buf,sizeof(buf));
  if(n<0) return 1;
  if(!n) break;
  total+=(size_t)n;if(total>0x1100000) return 1;
  CC_SHA256_Update(&ctx,buf,(CC_LONG)n);
 }
 CC_SHA256_Final(digest,&ctx);
 return total!=0x1100000 || memcmp(digest,expected,sizeof(digest)) || gzrewind(image)!=0;
}
#pragma clang diagnostic pop
static int read_status(const char *name, char *note, size_t capacity) {
 size_t n=capacity-1;
 if(sysctlbyname(name,note,&n,NULL,0)) {perror(name);return 1;}
 note[n]='\0';
 return 0;
}
/* Both conditions are reported before any secure firmware operation. */
static bool waiting_for_metadata_prerequisite(const char *note) {
 return strstr(note,"phase=metadata_prerequisites gpu_crypto_pas_ready=0 ") ||
        (strstr(note,"smem=unavailable retained_map_only=1 ") &&
         strstr(note,"metadata_refused=prerequisites_or_channel_ownership"));
}

static int stage_image(const char *path, const char *boot_metadata) {
 struct {unsigned int operation,offset,length;unsigned char data[0x4000];} packet;
 struct stat st;int fd=open(path,O_RDONLY|O_NOFOLLOW);
 if(fd<0) {perror(path);return 1;}
 if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_size<=0||st.st_size>0x1100000) {
  fprintf(stderr,"Expected a regular raw or compressed stock ADSP image\n");close(fd);return 1;
 }
 gzFile image=gzdopen(fd,"rb");
 if(!image) {close(fd);return 1;}
 if(verify_image(image)) {
  fprintf(stderr,"Stock ADSP image hash verification failed before memory setup\n");gzclose(image);return 1;
 }
 if(boot_metadata) {
  char note[8192];
  for(unsigned retry=0;;retry++) {
   int result=metadata_test(boot_metadata);
   if(read_status("debug.river_adsp_status",note,sizeof(note))) {gzclose(image);return 1;}
   puts(note);
   if(!result && strstr(note,"metadata_accepted=1 "))break;
   /* This prerequisite failure occurs before the kernel attempts authentication. */
   if(retry==59 || !waiting_for_metadata_prerequisite(note)) {
    gzclose(image);
    return 1;
   }
   sleep(2);
  }
 }
 packet.operation=0x41445301;packet.offset=packet.length=0;
 if(sysctlbyname("debug.river_adsp_stage",NULL,NULL,&packet,12)) {
  perror("ADSP memory setup");gzclose(image);return 1;
 }
 for(unsigned offset=0;offset<0x1100000;offset+=0x4000) {
  size_t got=0;
  while(got<sizeof(packet.data)) {
   int n=gzread(image,packet.data+got,(unsigned)(sizeof(packet.data)-got));
   if(n<=0) {fprintf(stderr,"Incomplete image; staging left incomplete\n");gzclose(image);return 1;}
   got+=(size_t)n;
  }
  packet.operation=0x41445302;packet.offset=offset;packet.length=sizeof(packet.data);
  if(sysctlbyname("debug.river_adsp_stage",NULL,NULL,&packet,sizeof(packet))) {
   fprintf(stderr,"ADSP staging failed at offset %#x: %s\n",offset,strerror(errno));gzclose(image);return 1;
  }
  if(!((offset+0x4000)&0xfffff)) {printf("Copied %u MiB; DSP start not requested\n",(offset+0x4000)>>20);fflush(stdout);}
 }
 gzclose(image);packet.operation=0x41445303;packet.offset=packet.length=0;
 if(sysctlbyname("debug.river_adsp_stage",NULL,NULL,&packet,12)) {perror("ADSP image digest");return 1;}
 return 0;
}
static int file_sha256(const char *path) {
 int fd=open(path,O_RDONLY|O_NOFOLLOW);struct stat st;
 if(fd<0){perror("Hash input");return 1;}
 if(fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size<0 || st.st_size>64*1024*1024) {
  fprintf(stderr,"Hash input must be a regular file of at most64MiB\n");close(fd);return 1;
 }
 CC_SHA256_CTX state;unsigned char buffer[32768],digest[CC_SHA256_DIGEST_LENGTH];
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
 CC_SHA256_Init(&state);off_t total=0;
 while(total<st.st_size) {
  size_t count=(size_t)(st.st_size-total);if(count>sizeof(buffer))count=sizeof(buffer);
  ssize_t n=read(fd,buffer,count);if(n<0 && errno==EINTR)continue;
  if(n<=0){perror("Hash read");close(fd);return 1;}
  CC_SHA256_Update(&state,buffer,(CC_LONG)n);total+=n;
 }
 CC_SHA256_Final(digest,&state);
#pragma clang diagnostic pop
 close(fd);printf("sha256=");for(unsigned i=0;i<sizeof(digest);i++)printf("%02x",digest[i]);
 printf(" bytes=%lld\n",(long long)total);return 0;
}
/* The same muted stage gates used for on-device qualification. */
struct audio_boot_step {
 const char *control, *status, *expected;
 int request;
 bool expected_rejection;
};

/* PAS readiness precedes publication of the private APR channel. Query
 * the read-only transport inventory until the exact untouched route exists. */
static int wait_for_apr(void) {
 char note[8192];
 for(unsigned elapsed=0;elapsed<30;elapsed++) {
  int request=1;
  if(sysctlbyname("debug.river_adsp_probe",NULL,NULL,&request,sizeof(request)) ||
     read_status("debug.river_adsp_status",note,sizeof(note)))return 1;
  const char *channel=strstr(note,"private_channel table=13 slot=6 name=apr_audio_svc cid=6 ");
  if(channel) {
   const char *end=strchr(channel,'\n');
   const char *idle=strstr(channel,"layout_valid=1 states=0,1 tx_head_tail=0,0 rx_head_tail=0,0 indices_in_range=1");
   if(idle && (!end || idle<end) && strstr(note,"private_transport_snapshot_stable=1"))return 0;
  }
  sleep(1);
 }
 fputs("DSP ready but the untouched APR audio channel did not appear\n",stderr);
 return 1;
}

static int audio_boot(const char *metadata, const char *image) {
 static const char normal[]="debug.river_audio_normal_status";
 static const char adsp[]="debug.river_adsp_status";
 static const struct audio_boot_step steps[]={
  {"debug.river_adsp_handshake",adsp,"phase=handshake_init error=0 attempted=1 lock_acquired=1 lock_released=1 ",1,false},
  {"debug.river_adsp_start","debug.river_adsp_start_status","phase=ready error=0 ",1,false},
  {"debug.river_adsp_apr","debug.river_adsp_apr_status","phase=core_state error=0 ",1,false},
  {"debug.river_adsp_pcm","debug.river_adsp_pcm_status","phase=map_unmap_complete error=0 poisoned=0 ",1,false},
  {"debug.river_adsp_pcm","debug.river_adsp_pcm_status","phase=asm_setup_complete error=0 poisoned=0 ",2,false},
  {"debug.river_adsp_pcm","debug.river_adsp_pcm_status","phase=afe_get_slimbus_rejected error=71 poisoned=0 ",3,true},
  {"debug.river_adsp_route","debug.river_adsp_route_status","phase=afe_config_verified error=0 poisoned=0 ",1,false},
  {"debug.river_adsp_route","debug.river_adsp_route_status","phase=inactive_route_complete error=0 poisoned=0 ",2,false},
  {"debug.river_adsp_stream","debug.river_adsp_stream_status","phase=zero_pcm_complete error=0 ",1,false},
  {"debug.river_adsp_slim","debug.river_adsp_slim_status","phase=slim_service_discovered error=0 ",1,false},
  {"debug.river_adsp_slim","debug.river_adsp_slim_status","phase=slim_power_active_retained error=0 ",2,false},
  {"debug.river_adsp_slim","debug.river_adsp_slim_status","phase=ngd_readonly_complete error=0 ",3,false},
  {"debug.river_adsp_ngd","debug.river_adsp_ngd_status","phase=codec_address_verified error=0 ",1,false},
  {"debug.river_audio_normal",normal,"attempted=1 enabled=1 worker=1 blocked=0 error=0 ",1,false},
 };
 char note[8192];
 if(read_status(normal,note,sizeof(note)))return 1;
 if(strstr(note,steps[sizeof(steps)/sizeof(steps[0])-1].expected)) {
  puts(note);
  return 0;
 }
 if(!strstr(note,"attempted=0 enabled=0 worker=0 blocked=0 error=0 ") ||
    read_status(adsp,note,sizeof(note)))return 1;
 unsigned first=0;
 if(!strcmp(note,"not requested") || waiting_for_metadata_prerequisite(note)) {
  if(stage_image(image,metadata) || read_status(adsp,note,sizeof(note)))return 1;
  puts(note);
  if(!strstr(note,"image_input_sha256_verified=1 "))return 1;
 } else {
  /* A prior startup may have exited between PAS start and APR ownership.
   * Resume only if the kernel confirms no CORE transaction was attempted. */
  if(read_status("debug.river_adsp_start_status",note,sizeof(note)) ||
     !strstr(note,"phase=ready error=0 ") ||
     read_status("debug.river_adsp_apr_status",note,sizeof(note)) ||
     (strncmp(note,"not requested;",14) &&
      !strstr(note,"phase=layout_gate error=16 attempted=0 "))) {
   fputs("Audio startup stopped because this boot already owns DSP state\n",stderr);
   return 1;
  }
  first=2;
 }
 for(unsigned i=first;i<sizeof(steps)/sizeof(steps[0]);i++) {
  if(i==2 && wait_for_apr())return 1;
  const struct audio_boot_step *step=&steps[i];
  int request=step->request;
  int result=sysctlbyname(step->control,NULL,NULL,&request,sizeof(request));
  int error=result?errno:0;
  if(read_status(step->status,note,sizeof(note)))return 1;
  puts(note);
  if(error!=(step->expected_rejection?EREMOTE:0) || !strstr(note,step->expected)) {
   fprintf(stderr,"Audio startup stopped at %s request %d, errno=%d\n",step->control,step->request,error);
   return 1;
  }
 }
 return 0;
}
int main(int argc,char **argv) {
 if(argc==4 && !strcmp(argv[1],"--boot-audio")) {
  setvbuf(stdout,NULL,_IOLBF,0);
  return audio_boot(argv[2],argv[3]);
 }
 if(argc==3 && !strcmp(argv[1],"--file-sha256"))return file_sha256(argv[2]);
 int rc=0,request=1;
 const char *status="debug.river_adsp_status";
 if(argc==3 && !strcmp(argv[1],"--mic-gain")) {
  if(strlen(argv[2])!=1 || argv[2][0]<'0' || argv[2][0]>'2')return 2;
  request=argv[2][0]-'0';status="debug.river_mic_live_status";
  if(sysctlbyname("debug.river_mic_gain",NULL,NULL,&request,sizeof(request))) {perror("Physical mic gain");rc=1;}
 } else
 if(argc==2 && (!strcmp(argv[1],"--ios-enable") || !strcmp(argv[1],"--ios-disable") || !strcmp(argv[1],"--ios-status"))) {
  status="debug.river_audio_normal_status";request=strcmp(argv[1],"--ios-disable")?1:0;
  if(strcmp(argv[1],"--ios-status") && sysctlbyname("debug.river_audio_normal",NULL,NULL,&request,sizeof(request))) {perror("iOS app audio");rc=1;}
 } else
 if(argc==2 && (!strcmp(argv[1],"--mic-live-enable") || !strcmp(argv[1],"--mic-live-disable") || !strcmp(argv[1],"--mic-live-status"))) {
  status="debug.river_mic_live_status";request=strcmp(argv[1],"--mic-live-disable")?1:0;
  if(strcmp(argv[1],"--mic-live-status") && sysctlbyname("debug.river_mic_live",NULL,NULL,&request,sizeof(request))) {perror("Continuous physical mic");rc=1;}
 } else
 if(argc==2 && (!strcmp(argv[1],"--mic-capture") || !strcmp(argv[1],"--mic-status"))) {
  status="debug.river_mic_capture_status";
  if(!strcmp(argv[1],"--mic-capture") && sysctlbyname("debug.river_mic_capture",NULL,NULL,&request,sizeof(request))) {perror("Physical microphone capture");rc=1;}
 } else
 if(argc==2 && (!strcmp(argv[1],"--auto-enable") || !strcmp(argv[1],"--auto-disable") || !strcmp(argv[1],"--auto-status"))) {
  status="debug.river_audio_auto_status";request=strcmp(argv[1],"--auto-disable")?1:0;
  if(strcmp(argv[1],"--auto-status") && sysctlbyname("debug.river_audio_auto",NULL,NULL,&request,sizeof(request))) {perror("Native audio lifecycle");rc=1;}
 } else
 if(argc==2 && (!strcmp(argv[1],"--queue-arm") || !strcmp(argv[1],"--queue-run") || !strcmp(argv[1],"--queue-stop") || !strcmp(argv[1],"--queue-status") || !strcmp(argv[1],"--queue-arm-long") || !strcmp(argv[1],"--queue-run-long") || !strcmp(argv[1],"--queue-go"))) {
  status="debug.river_audio_queue_status";
  if(!strcmp(argv[1],"--queue-arm-long"))request=5;
  if(!strcmp(argv[1],"--queue-go"))request=6;
  if(!strcmp(argv[1],"--queue-run-long"))request=4;
  if(!strcmp(argv[1],"--queue-run"))request=2;
  if(!strcmp(argv[1],"--queue-stop"))request=3;
  if(strcmp(argv[1],"--queue-status") && sysctlbyname("debug.river_audio_queue",NULL,NULL,&request,sizeof(request))) {perror("Live PCM queue");rc=1;}
 } else
 if(argc==2 && (!strcmp(argv[1],"--native-stage-arm") || !strcmp(argv[1],"--native-stage-status"))) {
  status="debug.river_native_pcm_status";
  if(!strcmp(argv[1],"--native-stage-arm") && sysctlbyname("debug.river_native_pcm_stage",NULL,NULL,&request,sizeof(request))) {perror("Native PCM staging");rc=1;}
 } else
 if(argc==2 && (!strcmp(argv[1],"--codec-route") || !strcmp(argv[1],"--codec-route-status") || !strcmp(argv[1],"--codec-pcm") || !strcmp(argv[1],"--codec-tone") || !strcmp(argv[1],"--codec-native-pcm"))) {
  status="debug.river_adsp_codec_path_status";
  if(!strcmp(argv[1],"--codec-pcm"))request=2;
  if(!strcmp(argv[1],"--codec-tone"))request=3;
  if(!strcmp(argv[1],"--codec-native-pcm"))request=4;
  if((!strcmp(argv[1],"--codec-route") || !strcmp(argv[1],"--codec-pcm") || !strcmp(argv[1],"--codec-tone") || !strcmp(argv[1],"--codec-native-pcm")) && sysctlbyname("debug.river_adsp_codec_path",NULL,NULL,&request,sizeof(request))) {perror("Muted codec route test");rc=1;}
 } else if(argc==2 && (!strcmp(argv[1],"--channel-test") || !strcmp(argv[1],"--channel-status"))) {
  status="debug.river_adsp_channel_status";
  if(!strcmp(argv[1],"--channel-test") && sysctlbyname("debug.river_adsp_channel",NULL,NULL,&request,sizeof(request))) {perror("SLIMbus channel test");rc=1;}
 } else if(argc==2 && (!strcmp(argv[1],"--ngd-enumerate") || !strcmp(argv[1],"--ngd-status"))) {
  status="debug.river_adsp_ngd_status";
  if(!strcmp(argv[1],"--ngd-enumerate") && sysctlbyname("debug.river_adsp_ngd",NULL,NULL,&request,sizeof(request))) {perror("NGD capability/address test");rc=1;}
 } else if(argc==2 && (!strcmp(argv[1],"--slim-discover") || !strcmp(argv[1],"--slim-power") || !strcmp(argv[1],"--slim-ngd") || !strcmp(argv[1],"--slim-status"))) {
  status="debug.river_adsp_slim_status";
  if(strcmp(argv[1],"--slim-status")) {
   request=!strcmp(argv[1],"--slim-discover")?1:!strcmp(argv[1],"--slim-power")?2:3;
   if(sysctlbyname("debug.river_adsp_slim",NULL,NULL,&request,sizeof(request))) {perror("SLIMbus prerequisite");rc=1;}
  }
 } else if(argc==2 && (!strcmp(argv[1],"--pcm-silence") || !strcmp(argv[1],"--stream-status"))) {
  status="debug.river_adsp_stream_status";
  if(!strcmp(argv[1],"--pcm-silence") && sysctlbyname("debug.river_adsp_stream",NULL,NULL,&request,sizeof(request))) {
   perror("Zero-PCM completion test");rc=1;
  }
 } else if(argc==2 && (!strcmp(argv[1],"--afe-config") || !strcmp(argv[1],"--adm-route") ||
     !strcmp(argv[1],"--afe-route") || !strcmp(argv[1],"--route-status"))) {
  status="debug.river_adsp_route_status";
  if(strcmp(argv[1],"--route-status")) {
   request=!strcmp(argv[1],"--afe-config")?1:!strcmp(argv[1],"--adm-route")?2:3;
   if(sysctlbyname("debug.river_adsp_route",NULL,NULL,&request,sizeof(request))) {
    perror("AFE/ADM route test");rc=1;
   }
  }
 } else if(argc==2 && (!strcmp(argv[1],"--pcm-map") || !strcmp(argv[1],"--asm-test") ||
     !strcmp(argv[1],"--afe-probe") || !strcmp(argv[1],"--pcm-status"))) {
  status="debug.river_adsp_pcm_status";
  if(strcmp(argv[1],"--pcm-status")) {
   request=!strcmp(argv[1],"--pcm-map")?1:!strcmp(argv[1],"--asm-test")?2:3;
   if(sysctlbyname("debug.river_adsp_pcm",NULL,NULL,&request,sizeof(request))) {
    perror("PCM/ASM/AFE prerequisite test");rc=1;
   }
  }
 } else if(argc==2 && (!strcmp(argv[1],"--apr") || !strcmp(argv[1],"--apr-status"))) {
  status="debug.river_adsp_apr_status";
  if(!strcmp(argv[1],"--apr") && sysctlbyname("debug.river_adsp_apr",NULL,NULL,&request,sizeof(request))) {
   perror("APR CORE state query");rc=1;
  }
 } else if(argc==2 && (!strcmp(argv[1],"--start") || !strcmp(argv[1],"--start-status"))) {
  status="debug.river_adsp_start_status";
  if(!strcmp(argv[1],"--start") && sysctlbyname("debug.river_adsp_start",NULL,NULL,&request,sizeof(request))) {
   perror("ADSP startup");rc=1;
  }
 } else if(argc==2&&!strcmp(argv[1],"--probe")) {
  if(sysctlbyname("debug.river_adsp_probe",NULL,NULL,&request,sizeof(request))) {
   perror("ADSP prerequisite probe");rc=1;
  }
 } else if(argc==2&&!strcmp(argv[1],"--handshake-init")) {
  if(sysctlbyname("debug.river_adsp_handshake",NULL,NULL,&request,sizeof(request))) {
   perror("ADSP handshake initialization");rc=1;
  }
 } else if(argc==3&&!strcmp(argv[1],"--metadata")) rc=metadata_test(argv[2]);
 else if(argc==3&&!strcmp(argv[1],"--stage-image")) rc=stage_image(argv[2],NULL);
 else if(argc!=1) {
  fprintf(stderr,"Usage: %s [--boot-audio METADATA IMAGE|--probe|--handshake-init|--metadata PATH|--stage-image PATH|--start|--start-status|--apr|--apr-status|--pcm-map|--asm-test|--afe-probe|--pcm-status|--afe-config|--adm-route|--afe-route|--route-status|--pcm-silence|--stream-status|--slim-discover|--slim-power|--slim-ngd|--slim-status|--ngd-enumerate|--ngd-status|--channel-test|--channel-status|--codec-route|--codec-route-status|--codec-pcm|--codec-tone|--codec-native-pcm|--native-stage-arm|--native-stage-status|--queue-arm|--queue-run|--queue-stop|--queue-status|--queue-arm-long|--queue-run-long|--queue-go|--file-sha256 PATH|--auto-enable|--auto-disable|--auto-status|--mic-capture|--mic-status|--ios-enable|--ios-disable|--ios-status|--mic-live-enable|--mic-live-disable|--mic-live-status|--mic-gain 0..2]\n",argv[0]);return 2;
 }
 char note[8192]={0};size_t n=sizeof(note)-1;
 if(sysctlbyname(status,note,&n,NULL,0)) {perror("ADSP status");return 1;}
 puts(note);return rc;
}
