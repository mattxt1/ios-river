#!/usr/bin/env python3
"""Add one zero64-byte /chosen ADT slot to a local payload, preserve all segments."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,struct,sys
sys.dont_write_bytecode=True
f=Path(__file__).resolve().parent;repo=f.parents[1]
sp=importlib.util.spec_from_file_location('adt',repo/'tools/adt.py');adt=importlib.util.module_from_spec(sp);sp.loader.exec_module(adt)
def prepare(data):
    if len(data)>38*1024*1024:raise ValueError('bounded input required')
    source_sha=hashlib.sha256(data).hexdigest()
    if data[:8]==b'ANDROID!':
        k=struct.unpack_from('<I',data,8)[0];n=struct.unpack_from('<I',data,16)[0];page=struct.unpack_from('<I',data,36)[0];v=struct.unpack_from('<I',data,40)[0]
        if v>2 or not 2048<=page<=65536 or page&(page-1):raise ValueError('boot format')
        off=page+((k+page-1)&~(page-1))
        if off>len(data) or n>len(data)-off:raise ValueError('ramdisk extent')
        data=data[off:off+n]
    if data[:8]!=b'SWEETXNU' or len(data)<0x2a8:raise ValueError('payload format')
    ao,asz=struct.unpack_from('<QQ',data,0x20)
    if ao>len(data) or asz>len(data)-ao or ((ao+asz+15)&~15)!=len(data) or any(data[ao+asz:]):raise ValueError('ADT must be final aligned payload object')
    old=data[ao:ao+asz];root,end=adt.parse(old)
    if end!=len(old) or adt.serialize(root)!=old:raise ValueError('ADT extent/noncanonical source')
    chosen=[n for n in root.children if n.name=='chosen']
    if len(chosen)!=1 or chosen[0].prop('RiverVenusReservationCheck') is not None:raise ValueError('unique empty slot required')
    chosen[0].props.append(('RiverVenusReservationCheck',0,b'\0'*64));new=adt.serialize(root)
    out=bytearray(data[:ao]+new);out.extend(b'\0'*(-len(out)%16));struct.pack_into('<Q',out,0x28,len(new))
    # Payload header differs only in ADT length; every segment/source byte prior
    # to ADT is otherwise identical. No bootargs/kernel/ramdisk/blob changes.
    a=bytearray(data[:ao]);b=bytearray(out[:ao]);a[0x28:0x30]=b'\0'*8;b[0x28:0x30]=b'\0'*8
    if a!=b:raise ValueError('unexpected prefix mutation')
    return bytes(out),{'input_sha256':source_sha,'old_payload_sha256':hashlib.sha256(data).hexdigest(),'output_payload_sha256':hashlib.sha256(out).hexdigest(),'old_ADT_bytes':len(old),'new_ADT_bytes':len(new),'only_added_property':'/chosen/RiverVenusReservationCheck','slot_bytes':64,'unrelated_payload_prefix_equal_except_ADT_length':True,'unrelated_ADT_properties_preserved':True,'kernel_segments_changed':False,'bootargs_changed':False,'reservation_installed':False,'PAS_allowed':False}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    if a.output.exists():raise ValueError('output exists')
    with a.input.open('rb') as stream:data=stream.read(38*1024*1024+1)
    out,report=prepare(data);a.output.write_bytes(out);print(json.dumps(report,indent=2))
