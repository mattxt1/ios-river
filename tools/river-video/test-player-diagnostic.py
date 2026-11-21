#!/usr/bin/env python3
"""Real host AVPlayer local/HTTP paths and bounded error outcomes; no device."""
from pathlib import Path
import argparse,http.client,http.server,json,os,subprocess,threading,time
p=argparse.ArgumentParser();p.add_argument('probe',type=Path);p.add_argument('mp4',type=Path);p.add_argument('output',type=Path);args=p.parse_args()
args.output.mkdir();env=dict(os.environ);env.pop('DYLD_INSERT_LIBRARIES',None)
def run(name,mode,value):
 started=time.monotonic()
 with (args.output/(name+'.txt')).open('xb') as f:
  process=subprocess.run([str(args.probe.resolve()),mode,value],env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,timeout=40)
 return process.returncode,(args.output/(name+'.txt')).read_text(errors='replace'),time.monotonic()-started
local,text,elapsed=run('local','local',str(args.mp4.resolve()))
assert local==0 and 'ready=1 ended=1' in text and 'bad=0' in text and 'originating_objc_throw' not in text
server_log=(args.output/'server.txt').open('xb')
server=subprocess.Popen(['node',str(Path(__file__).with_name('player-server.js')),'127.0.0.1',str(args.output/'served'),str(args.mp4.resolve())],stdin=subprocess.DEVNULL,stdout=server_log,stderr=subprocess.STDOUT)
try:
 end=time.monotonic()+3
 while time.monotonic()<end and '"event":"ready"' not in (args.output/'server.txt').read_text():
  assert server.poll() is None;time.sleep(.02)
 m=json.loads((args.output/'served/manifest.json').read_text())
 # Verify bounded byte-range behavior independently from playback.
 c=http.client.HTTPConnection('127.0.0.1',8772,timeout=2);c.request('GET',m['path'],headers={'Range':'bytes=12-31'});r=c.getresponse();assert r.status==206 and r.read()==args.mp4.read_bytes()[12:32];c.close()
 code,text,elapsed=run('http','http',m['url'])
 assert code==0 and 'ready=1 ended=1' in text and 'bad=0' in text and 'originating_objc_throw' not in text
 code,text,_=run('http-404','http','http://127.0.0.1:8772/missing/clip.mp4')
 assert code!=0 and 'reader_error_depth=' in text
finally:server.terminate();server.wait(timeout=3);server_log.close()
class Stall(http.server.BaseHTTPRequestHandler):
 def do_GET(self):time.sleep(25)
 def do_HEAD(self):time.sleep(25)
 def log_message(self,*unused):pass
stalled=http.server.ThreadingHTTPServer(('127.0.0.1',8772),Stall);stalled.daemon_threads=True
threading.Thread(target=stalled.serve_forever,daemon=True).start()
try:
 code,text,elapsed=run('http-stalled','http','http://127.0.0.1:8772/stalled/clip.mp4')
 assert code!=0 and elapsed<=35 and ('player_bounded_wait_expired' in text or code==124),(code,elapsed,text)
finally:stalled.shutdown();stalled.server_close()
(args.output/'results.json').write_text(json.dumps({'localPassed':True,'httpPassed':True,'rangePassed':True,'http404ErrorCaptured':True,'stalledBoundedSeconds':elapsed,'stalledExit':code},indent=2))
print('Real local and scoped HTTP AVPlayer playback reached end with changing BGRA output; range,404 error and stalled-source deadline checks passed.')
