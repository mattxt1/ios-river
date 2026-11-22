#ifndef RIVER_VIDEO_PLANE_PATTERN_H
#define RIVER_VIDEO_PLANE_PATTERN_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
enum { RVP_WIDTH=128, RVP_HEIGHT=256, RVP_POINTS=4,
       RVP_PASS=0, RVP_REJECTED=20, RVP_INDETERMINATE=21 };
/* phase0 -> phase1 changes only Y; phase1 -> phase2 changes only UV. */
static uint8_t rvp_y(unsigned phase,unsigned q) {
 static const uint8_t initial[4]={32,80,144,208},changed[4]={64,112,176,224};
 return phase?changed[q]:initial[q];
}
static uint8_t rvp_uv(unsigned phase,unsigned q,unsigned component) {
 static const uint8_t initial[4][2]={{40,200},{72,168},{104,136},{136,104}};
 static const uint8_t changed[4][2]={{216,56},{184,88},{152,120},{120,152}};
 return phase==2?changed[q][component]:initial[q][component];
}
static void rvp_rgb(unsigned q,uint8_t rgba[4]) {
 static const uint8_t colors[4][4]={{224,32,64,255},{48,208,80,255},
  {64,96,224,255},{192,160,48,255}};
 for(unsigned c=0;c<4;c++)rgba[c]=colors[q][c];
}
static unsigned rvp_quadrant(size_t x,size_t y,size_t w,size_t h) {
 return (x>=w/2)+2*(y>=h/2);
}
static bool rvp_fill(uint8_t *base,size_t available,size_t stride,size_t w,size_t h,
                     unsigned components,unsigned phase,bool bgra,unsigned plane) {
 if(!base || !w || !h || phase>2 || plane>1 || components!=(bgra?4:plane?2:1) ||
    w>SIZE_MAX/components || stride<w*components || h>available/stride)return false;
 for(size_t y=0;y<h;y++)for(size_t x=0;x<w;x++) {
  unsigned q=rvp_quadrant(x,y,w,h);uint8_t *p=base+y*stride+x*components;
  if(bgra){uint8_t rgba[4];rvp_rgb(q,rgba);p[0]=rgba[2];p[1]=rgba[1];p[2]=rgba[0];p[3]=rgba[3];}
  else if(!plane)p[0]=rvp_y(phase,q);
  else {p[0]=rvp_uv(phase,q,0);p[1]=rvp_uv(phase,q,1);}
 }
 return true;
}
static void rvp_expected(bool bgra,unsigned plane,unsigned phase,unsigned q,uint8_t rgba[4]) {
 if(bgra){rvp_rgb(q,rgba);return;}
 rgba[0]=plane?rvp_uv(phase,q,0):rvp_y(phase,q);
 rgba[1]=plane?rvp_uv(phase,q,1):0;rgba[2]=0;rgba[3]=255;
}
static unsigned rvp_mismatches(const uint8_t actual[4][4],bool bgra,unsigned plane,unsigned phase) {
 unsigned wrong=0;
 for(unsigned q=0;q<4;q++){uint8_t expected[4];rvp_expected(bgra,plane,phase,q,expected);
  for(unsigned c=0;c<4;c++){int delta=(int)actual[q][c]-expected[c];if(delta< -2 || delta>2)wrong++;}}
 return wrong;
}
/* pair0/1: 1=all three phases correct, 2=explicit import rejection,
 * 0=missing, 3=accepted import with error/mismatched components. */
static int rvp_classify(bool upload,bool bgra,unsigned pair0,unsigned pair1) {
 if(!upload || !bgra || !pair0 || !pair1 || pair0>2 || pair1>2)return RVP_INDETERMINATE;
 return pair0==2 && pair1==2?RVP_REJECTED:RVP_PASS;
}
#endif
