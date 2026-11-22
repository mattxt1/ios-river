"""Host-side cap/deadline for one process invocation. Never retries."""
import subprocess,threading
from pathlib import Path

def run_bounded(command,path,timeout=20,cap=65536):
    path=Path(path);overflow=threading.Event();errors=[]
    with path.open('xb') as out:
        process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        def drain():
            total=0
            try:
                while True:
                    chunk=process.stdout.read1(4096)
                    if not chunk:break
                    keep=min(len(chunk),max(0,cap-total));out.write(chunk[:keep]);total+=len(chunk)
                    if total>cap:overflow.set();process.kill();break
            except BaseException as e:errors.append(e)
        thread=threading.Thread(target=drain,daemon=True);thread.start();expired=False
        try:
            try:code=process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:expired=True;process.kill();code=process.wait(timeout=3)
        finally:
            if process.poll() is None:process.kill();process.wait(timeout=3)
            thread.join(timeout=3)
            if thread.is_alive():
                # A descendant retaining stdout is not a completed probe.
                raise RuntimeError('Probe output pipe remained open; retain ownership')
            process.stdout.close()
        if errors:raise RuntimeError('Probe output drain failed') from errors[0]
        return {'exit_code':code,'output_cap_exceeded':overflow.is_set(),'host_timeout':expired,
                'interpretation':'indeterminate' if expired or overflow.is_set() else 'use evidence validator'}
