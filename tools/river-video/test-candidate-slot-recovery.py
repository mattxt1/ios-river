"""Fault injection of actual finalization; never opens a device connection."""
import ast,json,tempfile,types
from pathlib import Path
source=Path(__file__).with_name('candidate-nv12-slot.py')
tree=ast.parse(source.read_text())
finish=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='finish')
for failure in [None,'transfer','hash','health','home','writers','remove','absence']:
 with tempfile.TemporaryDirectory() as temp:
  root=Path(temp);r=root/'evidence';r.mkdir();reservation=root/'owner-dir';reservation.mkdir();owner=reservation/'owner';owner.write_text('River video milestone\n');calls=[]
  def run(command,name,**kwargs):
   calls.append(name)
   output=''
   if 'installed-hashes' in name:output=('wrong' if failure=='hash' else 'original')+' 123\nlaunchd 45\n'
   if name=='final-home':output='locked=1 home=0' if failure=='home' else 'locked=0 home=1'
   if name=='final-writers-and-probe' and failure=='writers':output='501 rput'
   (r/(name+'.txt')).write_text(output)
   if (failure=='remove' and name=='remove-staged') or (failure=='absence' and name.startswith('final-absence')):return 1
   return 0
  def health(name):
   calls.append(name)
   if failure=='health':raise TimeoutError('simulated health timeout')
   return 'healthy'
  ns=dict(run=run,health=health,r=r,candidate={'baseline_renderer_path':'/unchanged','rollback_sha256':'original'},baseline='healthy',control='/owned-home',tag='owned',transfer_uncertain=failure=='transfer',paths=['/owned-candidate'],started=False,owner=owner,reservation=reservation,json=json,time=types.SimpleNamespace(sleep=lambda _:None))
  # Replace only the expected fixture hash literal, keeping the real function.
  node=ast.parse(ast.unparse(finish).replace('f2e46cb65913ce39fbfca1d93b780f4212334d49d970a49c150bb98e5b42e0b0','launchd'))
  exec(compile(node,str(source),'exec'),ns);ns['finish']()
  summary=json.loads((r/'recovery-summary.json').read_text())
  assert summary['reservation_retained']==bool(failure)
  assert owner.exists()==bool(failure)
  assert {'final-installed-hashes','final-health','final-home','final-writers-and-probe','post-cleanup-health','post-cleanup-installed-hashes'}<=set(calls)
  if failure in ['transfer','hash','health','home','writers']:assert 'remove-staged' not in calls
  if not failure:assert {'remove-staged','final-absence-0','final-absence-1'}<=set(calls)
print('8 actual finalization success/fault paths passed; no device access')
