"""Decode saved successful diagnostic text; never contacts hardware.

Kernel markers are claims in the input, not independently authenticated here.
"""
import importlib.util
from pathlib import Path
import sys
_spec=importlib.util.spec_from_file_location('input_prerequisites',Path(__file__).resolve().parents[1]/'river-charge-prerequisites/validate.py')
v=importlib.util.module_from_spec(_spec);sys.modules[_spec.name]=v;_spec.loader.exec_module(v)
MARKERS={'protocol':1,'chip_type':0x51,'chip_subtype':0x25,'identity_verified':1,'brackets_unchanged':1,'atomic_snapshot':0,'read_only':1,'result_cached':1,'temperature_measured':0}
CONTEXT={'power_path','state','command'}
def decode(text):
    if not isinstance(text,str) or not 0<len(text)<512:
        raise ValueError('Expected one bounded successful result string')
    fields={}
    for token in text.split():
        if token.count('=')!=1:raise ValueError('Malformed token')
        k,s=token.split('=')
        if k in fields:raise ValueError('Duplicate field')
        try:fields[k]=int(s,0)
        except ValueError:raise ValueError('Noninteger field') from None
    if set(fields)!=set(MARKERS)|CONTEXT|v.REGISTERS:raise ValueError('Unexpected/missing fields')
    if any(fields[k]!=value for k,value in MARKERS.items()):raise ValueError('Unqualified result markers')
    if any(not 0<=fields[k]<=255 for k in CONTEXT|v.REGISTERS):raise ValueError('Invalid byte')
    sample={'schema':1,'context':{'identity':'verified','stable':True},'registers':{k:{'state':'reported','raw':fields[k]} for k in sorted(v.REGISTERS)}}
    return {'snapshot':sample,'validation':v.validate(sample),'kernel_context_raw':{k:fields[k] for k in sorted(CONTEXT)},'transport_and_boot_provenance_independently_verified':False,'instantaneous_atomic_snapshot':False,'cached_first_attempt_in_boot':True}
if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('saved_result',type=Path);a=p.parse_args();print(json.dumps(decode(a.saved_result.read_text()),indent=2))
