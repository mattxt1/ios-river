#!/usr/bin/env python3
"""Select clip-region motion candidates; visual review is still required."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess,zlib

def candidates(capture_text,app_text):
 events=[]
 for line in app_text.splitlines():
  try:event=json.loads(line)
  except json.JSONDecodeError:continue
  events.append(event)
 backend=[e for e in events if e.get('event')=='backend']
 if not backend or any(e.get('player')!='AVPlayer' or e.get('presentation')!='AVPlayerLayer' or e.get('custom_decoder') is not False or e.get('video_output_copy') is not False for e in backend):raise ValueError('Normal player/layer backend evidence missing')
 codec=[e for e in events if e.get('event')=='codec']
 if not codec or any(e.get('subtype')!=int.from_bytes(b'avc1','big') or e.get('width')!=320 or e.get('height')!=180 or e.get('nominal_fps')!=24 for e in codec):raise ValueError('Expected original H264 codec evidence missing')
 layouts=[e for e in events if e.get('event')=='video-layout' and e.get('width',0)>0 and e.get('screen_width',0)>0]
 samples=[e for e in events if e.get('event')=='sample' and e.get('layer_ready') is True and e.get('rate',0)>0]
 metadata={int(m[1]):(int(m[2]),int(m[3])) for m in re.finditer(r'capture index=(\d+) time_ns=(\d+) surface=(\d+) video_hash=',capture_text)}
 selected=[]
 for match in re.finditer(r'frame index=(\d+) data=([0-9a-f]+)',capture_text):
  index=int(match[1])
  if index not in metadata:continue
  ns,surface=metadata[index]
  before=[e for e in samples if e['time_ns']<=ns and ns-e['time_ns']<=1000000000]
  positions=[e for e in layouts if e['time_ns']<=ns]
  if not before or not positions:continue
  sample=before[-1];layout=positions[-1]
  ppm=zlib.decompress(bytes.fromhex(match[2]));header,dimensions,maxval,pixels=ppm.split(b'\n',3)
  width,height=map(int,dimensions.split())
  if header!=b'P6' or maxval!=b'255' or len(pixels)!=width*height*3 or width>1000 or height>2000:raise ValueError('Unexpected readback dimensions')
  scale=width/layout['screen_width'];x=round(layout['x']*scale)+2;y=round(layout['y']*scale)+2
  right=round((layout['x']+layout['width'])*scale)-2;bottom=round((layout['y']+layout['height'])*scale)-2
  if x<0 or y<0 or right>width or bottom>height or right<=x or bottom<=y:raise ValueError('Video rectangle outside readback')
  crop=b''.join(pixels[(row*width+x)*3:(row*width+right)*3] for row in range(y,bottom))
  colors=set(crop[i:i+3] for i in range(0,len(crop),3));bright=sum(max(crop[i:i+3])>40 for i in range(0,len(crop),3))/(len(crop)/3)
  if len(colors)<32 or bright<.2:continue
  digest=hashlib.sha256(crop).hexdigest()
  if any(frame['clip_sha256']==digest for frame in selected):continue
  if selected and ns-selected[-1]['time_ns']<400000000:continue
  selected.append({'index':index,'time_ns':ns,'surface':surface,'observed_position':sample['position'],'pass':sample.get('pass'), 'clip_sha256':digest,'clip_roi':[x,y,right,bottom],'color_count':len(colors),'ppm':ppm})
  if len(selected)==3:break
 return selected

def main():
 p=argparse.ArgumentParser();p.add_argument('capture',type=Path);p.add_argument('app_log',type=Path);p.add_argument('new_output',type=Path);args=p.parse_args()
 frames=candidates(args.capture.read_text(),args.app_log.read_text());args.new_output.mkdir()
 for i,frame in enumerate(frames):
  ppm=args.new_output/f'frame-{i}.ppm';ppm.write_bytes(frame.pop('ppm'))
  subprocess.run(['ffmpeg','-v','error','-i',str(ppm),'-frames:v','1',str(args.new_output/f'frame-{i}.png')],check=True)
 if len(frames)>=2:
  command=['ffmpeg','-v','error']
  for i in range(len(frames)):command+=['-i',str(args.new_output/f'frame-{i}.png')]
  subprocess.run(command+['-filter_complex',f'hstack=inputs={len(frames)}','-frames:v','1',str(args.new_output/'motion-candidates.png')],check=True)
 (args.new_output/'candidates.json').write_text(json.dumps({'frames':frames,'manual_visual_review_required':True,'scope':'Different high-color clip-region pixels after normal player layer-ready samples; not panel cadence or final proof without review'},indent=2))
 print('Motion candidates',len(frames),'manual visual review required')
if __name__=='__main__':main()
