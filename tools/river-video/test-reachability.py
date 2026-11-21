#!/usr/bin/env python3
"""Host integration checks for the real bounded fetcher and scoped server."""
from pathlib import Path
import argparse,hashlib,http.client,http.server,json,socket,subprocess,tempfile,threading,time
p=argparse.ArgumentParser();p.add_argument('probe',type=Path);p.add_argument('scratch',type=Path);args=p.parse_args()
probe=str(args.probe.resolve());args.scratch.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(prefix='reachability-',dir=args.scratch) as tmp:
    root=Path(tmp);log=root/'server.txt'
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
    with log.open('wb') as output:
        server=subprocess.Popen(['node',str(Path(__file__).with_name('reachability-server.js')),'127.0.0.1',str(port),str(root/'served')],stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT)
        try:
            until=time.monotonic()+3
            while time.monotonic()<until and '"event":"ready"' not in log.read_text():
                assert server.poll() is None;time.sleep(.03)
            m=json.loads((root/'served/manifest.json').read_text())
            page=(root/'served/page.html').read_bytes()
            assert hashlib.sha256(page).hexdigest()==m['sha256'] and len(page)==m['bytes']
            assert not m['mediaEnabled'] and b'<video' not in page and b'clip.mp4' not in page
            command=[probe,'127.0.0.1',str(port),m['pagePath'],str(m['bytes']),m['sha256']]
            result=subprocess.run(command,capture_output=True,text=True,timeout=14)
            assert result.returncode==0 and 'exact_page=1' in result.stdout,result
            assert '"type":"dom-ready"' not in log.read_text(),'CLI fetch must not certify Safari'
            wrong=command[:-1]+['0'*64]
            assert subprocess.run(wrong,capture_output=True,timeout=14).returncode==1
            missing=command.copy();missing[3]='/clip.mp4'
            assert subprocess.run(missing,capture_output=True,timeout=14).returncode==1
            # Simulate the DOM beacon only to check server recognition; no Safari claim.
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
            conn.request('GET',m['beaconPath'],headers={'User-Agent':'host-test-beacon'})
            response=conn.getresponse();assert response.status==200;response.read();conn.close()
            assert '"type":"dom-ready"' in log.read_text()
            print('Exact real page fetch, digest mismatch, missing media and separate DOM-beacon checks passed.')
        finally:
            server.terminate();server.wait(timeout=3)
    class Stall(http.server.BaseHTTPRequestHandler):
        def do_GET(self):time.sleep(13)
        def log_message(self,*unused):pass
    stalled=http.server.ThreadingHTTPServer(('127.0.0.1',0),Stall)
    thread=threading.Thread(target=stalled.serve_forever,daemon=True);thread.start()
    try:
        start=time.monotonic()
        result=subprocess.run([probe,'127.0.0.1',str(stalled.server_port),'/stall','1','0'*64],capture_output=True,timeout=14)
        elapsed=time.monotonic()-start
        assert result.returncode==124 and 9<=elapsed<=13,(result.returncode,elapsed)
        print(f'Stalled response stopped within deadline ({elapsed:.2f}s).')
    finally:stalled.shutdown();stalled.server_close()
