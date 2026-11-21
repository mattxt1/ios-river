#!/usr/bin/env python3
"""Independent startup budget, then capture readiness before arming playback."""
from pathlib import Path
import http.client,json,subprocess,threading,time

def capture_after_dom(launch_command,capture_command,server_log,manifest,folder,startup_budget=40,ready_budget=8,capture_budget=20):
    folder=Path(folder);folder.mkdir()
    result={'startupBudgetSeconds':startup_budget}
    started=time.monotonic();result['launchStarted']=started
    launch_output=(folder/'launch.txt').open('wb')
    launch=subprocess.Popen(launch_command,stdin=subprocess.DEVNULL,stdout=launch_output,stderr=subprocess.STDOUT)
    capture=None;reader=None;ready=threading.Event()
    def events():
        lines=Path(server_log).read_text().splitlines()
        parsed=[]
        for line in lines:
            try:parsed.append(json.loads(line))
            except json.JSONDecodeError:pass
        return parsed
    def drain():
        with (folder/'capture.txt').open('wb') as output:
            for line in iter(capture.stdout.readline,b''):
                output.write(line)
                if line.startswith(b'capture index=') and b'video_hash=' in line:
                    result.setdefault('captureReady',time.monotonic());ready.set()
    try:
        while time.monotonic()-started<startup_budget:
            if any(e.get('type')=='dom-ready' and e.get('status')==200 and 'AppleWebKit' in e.get('agent','') for e in events()):
                result['domObserved']=time.monotonic();break
            if launch.poll() not in (None,0):raise RuntimeError('Launch failed')
            time.sleep(.05)
        else:raise TimeoutError('Safari DOM startup deadline; no capture or playback armed')
        capture=subprocess.Popen(capture_command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        reader=threading.Thread(target=drain,daemon=True);reader.start()
        if not ready.wait(ready_budget):raise TimeoutError('No compositor readback; playback remains unarmed')
        connection=http.client.HTTPConnection(manifest['host'],manifest['port'],timeout=2)
        try:
            connection.request('POST',manifest['prefix']+'/arm',body=b'')
            response=connection.getresponse();response.read()
            if response.status!=200:raise RuntimeError('Playback arm rejected')
            result['playbackArmed']=time.monotonic()
        finally:connection.close()
        result['captureExit']=capture.wait(timeout=capture_budget)
        reader.join(timeout=2)
        if reader.is_alive():raise RuntimeError('Capture reader did not close')
        result['launchExit']=launch.wait(timeout=2)
        return result
    finally:
        for process in [capture,launch]:
            if process and process.poll() is None:
                process.kill();process.wait(timeout=3)
        if reader:reader.join(timeout=2)
        if capture:capture.stdout.close()
        launch_output.close()
        (folder/'timing.json').write_text(json.dumps(result,indent=2))
