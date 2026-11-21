#!/usr/bin/env python3
"""Real host server and subprocess scheduling test; simulated WebKit, no device."""
from pathlib import Path
import argparse,hashlib,http.client,importlib.util,json,socket,subprocess,sys,tempfile,time
p=argparse.ArgumentParser();p.add_argument('mp4',type=Path);p.add_argument('fetcher',type=Path);p.add_argument('scratch',type=Path);args=p.parse_args()
here=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('capture_after_dom',here/'capture-after-dom.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
args.scratch.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(prefix='gated-',dir=args.scratch) as tmp:
    root=Path(tmp)
    def start(name):
        folder=root/name;folder.mkdir();sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
        log=folder/'server.txt';output=log.open('wb')
        process=subprocess.Popen(['node',str(here/'gated-playback-server.js'),'127.0.0.1',str(port),str(folder/'served'),str(args.mp4.resolve())],stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT)
        end=time.monotonic()+3
        while time.monotonic()<end and '"event":"ready"' not in log.read_text():
            assert process.poll() is None;time.sleep(.02)
        m=json.loads((folder/'served/manifest.json').read_text())
        return folder,log,output,process,m
    def request(m,path,method='GET',headers=None):
        c=http.client.HTTPConnection(m['host'],m['port'],timeout=2);c.request(method,m['prefix']+path,headers=headers or {})
        response=c.getresponse();body=response.read();status=response.status;c.close();return status,body
    def stop(process,output):process.terminate();process.wait(timeout=3);output.close()
    folder,log,output,process,m=start('delayed-dom')
    try:
        page=(folder/'served/page.html').read_bytes();assert hashlib.sha256(page).hexdigest()==m['sha256']
        script=page.decode().split('<script>',1)[1].split('</script>',1)[0]
        (folder/'inline.js').write_text(script)
        subprocess.run(['node','--check',str(folder/'inline.js')],check=True,capture_output=True)
        fetched=subprocess.run([str(args.fetcher.resolve()),m['host'],str(m['port']),m['pagePath'],str(m['bytes']),m['sha256']],capture_output=True,text=True,timeout=14)
        assert fetched.returncode==0 and 'exact_page=1' in fetched.stdout
        assert request(m,'/clip.mp4')[0]==409 and request(m,'/arm','POST')[0]==409
        # Simulated browser waits1.2s before acknowledging DOM; launcher exits later.
        launch_code="import http.client,time;time.sleep(1.2);c=http.client.HTTPConnection('127.0.0.1',"+str(m['port'])+");c.request('GET',"+repr(m['prefix']+'/dom-ready')+",headers={'User-Agent':'host-test AppleWebKit'});r=c.getresponse();r.read();c.close();time.sleep(.5)"
        capture_code="import time;time.sleep(.2);print('capture index=0 video_hash=abc',flush=True);time.sleep(.8);print('capture_complete',flush=True)"
        result=mod.capture_after_dom([sys.executable,'-c',launch_code],[sys.executable,'-c',capture_code],log,m,folder/'capture',startup_budget=3,ready_budget=1,capture_budget=2)
        assert result['domObserved']-result['launchStarted']>=1.2
        assert result['captureReady']>=result['domObserved'] and result['playbackArmed']>=result['captureReady']
        assert result['captureExit']==0 and result['launchExit']==0
        code,clip=request(m,'/clip.mp4');assert code==200 and hashlib.sha256(clip).hexdigest()==m['clipSHA']
        code,part=request(m,'/clip.mp4',headers={'Range':'bytes=12-31'});assert code==206 and part==clip[12:32]
        print('Delayed DOM, separate capture budget, arm-after-readback, exact MP4 and range checks passed.')
    finally:stop(process,output)
    for name,beacon,capture in [('no-dom',False,True),('no-readback',True,False)]:
        folder,log,output,process,m=start(name)
        try:
            if beacon:assert request(m,'/dom-ready',headers={'User-Agent':'host-test AppleWebKit'})[0]==200
            try:
                mod.capture_after_dom([sys.executable,'-c','import time;time.sleep(.8)'],[sys.executable,'-c',"import time;time.sleep(.8)" if not capture else "print('capture index=0 video_hash=abc',flush=True)"],log,m,folder/'capture',startup_budget=.3,ready_budget=.3,capture_budget=1)
                raise AssertionError('Expected bounded failure')
            except TimeoutError:pass
            assert not any(json.loads(line).get('type')=='arm' for line in log.read_text().splitlines())
            assert request(m,'/clip.mp4')[0]==409
        finally:stop(process,output)
    print('Missing DOM and missing compositor readiness both stopped without arming playback.')
