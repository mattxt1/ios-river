#!/usr/bin/env python3
"""Real fixture images test crop isolation; simulated metadata is host-only."""
from pathlib import Path
import argparse,importlib.util,json,subprocess,zlib
p=argparse.ArgumentParser();p.add_argument('mp4',type=Path);args=p.parse_args()
here=Path(__file__).resolve().parent;spec=importlib.util.spec_from_file_location('analysis',here/'analyze-player-capture.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
def build(changing):
 events=[{'event':'backend','player':'AVPlayer','presentation':'AVPlayerLayer','custom_decoder':False,'video_output_copy':False}, {'event':'codec','subtype':int.from_bytes(b'avc1','big'),'width':320,'height':180,'nominal_fps':24}, {'event':'video-layout','time_ns':1,'x':20,'y':175/.6,'width':335,'height':113/.6,'screen_width':375,'screen_height':487/.6}]
 capture=[]
 for i,time in enumerate([.5,1.5,2.5]):
  data=subprocess.check_output(['ffmpeg','-v','error','-ss',str(time if changing else .5),'-i',str(args.mp4),'-vf','scale=201:113','-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'])
  canvas=bytearray(225*487*3)
  for row in range(113):canvas[((175+row)*225+12)*3:((175+row)*225+213)*3]=data[row*201*3:(row+1)*201*3]
  canvas[10*225*3:10*225*3+3]=bytes([i*80,0,0]) # A changing status pixel outside the movie cannot prove motion.
  ns=(i+2)*1000000000;events.append({'event':'sample','time_ns':ns-1,'position':time,'pass':1,'layer_ready':True,'rate':1})
  ppm=b'P6\n225 487\n255\n'+canvas
  capture += [f'capture index={i} time_ns={ns} surface=2 video_hash=unused',f'frame index={i} data='+zlib.compress(ppm).hex()]
 return '\n'.join(capture),'\n'.join(json.dumps(e) for e in events)
assert len(module.candidates(*build(True)))==3
assert len(module.candidates(*build(False)))==1
print('Passed actual-clip motion candidate selection and rejection of status-only changes outside the movie rectangle; no device proof claimed.')
