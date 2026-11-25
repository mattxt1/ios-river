#!/usr/bin/env python3
"""Bounded static evidence only; never reads a device or modifies firmware."""
import hashlib,json,pathlib,re,struct,sys
EXPECTED={'rpm.mbn':'ea18f7828917aa6af10f58cf6e7999bea363bd35c0f1e5369e9f0db3108fb605','sbl1.mbn':'81b8cbdd94d4ad6d4f4bc8380e6ec2e990eb77b5edcfc5dc63658eb88a642c8e','emmc_appsboot.mbn':'99caef2303979ce4b3919137accc73678e386a920d67bfa81ae7a92fde92577f'}
def segments(d):
    if len(d)<52: raise ValueError('short ELF')
    h=struct.unpack_from('<16sHHIIIIIHHHHHH',d)
    if h[0][:6]!=b'\x7fELF\x01\x01' or h[2]!=40 or h[9]!=32 or not 0<h[10]<=16: raise ValueError('ELF contract')
    if h[5]+32*h[10]>len(d): raise ValueError('program table bounds')
    result=[]
    for i in range(h[10]):
        t,off,va,pa,size,mem,flags,align=struct.unpack_from('<8I',d,h[5]+32*i)
        if off+size>len(d):raise ValueError('segment bounds')
        if t==1:
            if size>mem:raise ValueError('load geometry')
            result.append(dict(index=i,offset=off,virtual=va,physical=pa,bytes=size,memory_bytes=mem,flags=flags))
    return result

def file_offset(ss,va,size=1):
    found=[s['offset']+va-s['virtual'] for s in ss if s['virtual']<=va and va+size<=s['virtual']+s['bytes']]
    if len(found)!=1:raise ValueError('unresolved virtual range')
    return found[0]

def fixtures():
    d=bytearray(84);ident=b'\x7fELF\x01\x01'+b'\0'*10
    struct.pack_into('<16sHHIIIIIHHHHHH',d,0,ident,2,40,1,0x1000,52,0,0,52,32,1,0,0,0)
    struct.pack_into('<8I',d,52,1,80,0x1000,0x2000,4,4,5,4)
    ss=segments(d);assert file_offset(ss,0x1000,4)==80
    tests=1
    for mutation in ['short','table','segment','geometry','address']:
        b=bytearray(d)
        if mutation=='short':b=b[:30]
        elif mutation=='table':struct.pack_into('<I',b,28,80)
        elif mutation=='segment':struct.pack_into('<I',b,56,84)
        elif mutation=='geometry':struct.pack_into('<I',b,72,3)
        try:
            ss=segments(b)
            if mutation=='address':file_offset(ss,0x1003,2)
        except ValueError:tests+=1
        else:raise AssertionError(mutation)
    return tests

def main():
    from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
    root,out=map(pathlib.Path,sys.argv[1:]);out.mkdir(parents=True,exist_ok=True)
    inputs={};stage_segments={};blobs={}
    manifest=json.loads((root/'stages.json').read_text())
    for name,sha in EXPECTED.items():
        d=(root/name).read_bytes();actual=hashlib.sha256(d).hexdigest()
        if actual!=sha or manifest['stages'][name]['sha256']!=sha or manifest['stages'][name]['bytes']!=len(d):raise ValueError('stage identity')
        inputs[name]=dict(sha256=actual,bytes=len(d));stage_segments[name]=segments(d);blobs[name]=d
    tags={'emmc_appsboot.mbn':('version-bootloader','MBM-2.1-river_retail-23928e8886e-210127'),'rpm.mbn':('rpm.git','MBM-2.1-river_retail-20f2cf34-210127'),'sbl1.mbn':('sbl1.git','MBM-2.1-river_retail-315bc626c6-210127')}
    provenance={}
    for name,(key,tag) in tags.items():
        b=blobs[name];token=tag.encode()+b'\0'
        if b.count(token)!=1:raise ValueError('tag occurrence')
        provenance[key]={'tag':tag,'stage':name,'file_offset':b.index(token),'runtime_origin':'coordinator reported read-only fastboot result','runtime_match':True,'byte_attestation':False}
    d=blobs['rpm.mbn'];ss=stage_segments['rpm.mbn']
    word=lambda a:struct.unpack_from('<I',d,file_offset(ss,a,4))[0]
    vector=[word(0x91da8+4*i) for i in range(6)]
    assert 0x91a00 in vector and 0x91ab8 in vector
    attrs={'SYSMMNOC':word(0x91a00+0x10),'BIMC':word(0x91ab8+0x10)}
    assert attrs=={'SYSMMNOC':4,'BIMC':5} and all(not(v&8) for v in attrs.values())
    log_start,log_end=word(0x1c658+0x28),word(0x1c658+0x2c)
    assert (log_start,log_end)==(0x9fc00,0xa4000) and log_end-log_start==0x4400
    # A uint32 Hz word divided by 1000 does not alone prove ordinary
    # INT_MAX-Hz handoff dominates every possible eligible compiled plan.
    table_word_bound=0xffffffff//1000
    assert table_word_bound==4294967 and 2147484<table_word_bound<2147483647

    terms=['/clk/sysmmnoc','/clk/bimc','ClockBIMCMMNOCMap','RPM External Log','lim_sysmmnoc','lim_bimc','RPM.BF.2.4-00066']
    strings={}
    for term in terms:
        hits=[m.start() for m in re.finditer(re.escape(term.encode()+b'\0'),d)]
        if term.startswith('RPM.BF'):hits=[d.index(term.encode())]
        if not hits:raise ValueError('missing pinned term '+term)
        strings[term]=hits
    # These are exact bounded instruction windows; names express interpretations,
    # not recovered symbols or an externally callable query interface.
    windows={'clock_class_registration':(0x25ea,0x266e),'clock_request_translation':(0x7ad0,0x7b7e),'clock_internal_query':(0x3030,0x311e),'supported_entry_selection':(0x3748,0x37c2),'definition_max_initialization':(0x2724,0x2766),'resource_cap_initialization':(0x110ce,0x110f6),'aggregate_cap_and_driver':(0x114bc,0x11524),'limit_request_cap_update':(0x113fc,0x11496),'BIMC_coupled_dispatch':(0xd68,0xdda),'external_log_initialization':(0x1baec,0x1bb4e),'external_log_creation':(0x17f30,0x1807a)}
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB);listing=[];evidence={}
    for label,(start,end) in windows.items():
        off=file_offset(ss,start,end-start);raw=d[off:off+end-start]
        lines=[f'{i.address:08x}: {i.mnemonic} {i.op_str}' for i in md.disasm(raw,start)]
        evidence[label]={'virtual_start':start,'virtual_end':end,'file_offset':off,'sha256':hashlib.sha256(raw).hexdigest()}
        listing+=['\n'+label]+lines
    # The retained unstripped ABL listing is evidence for direct branches only.
    dis=(root/'appsboot.dis').read_text();owner=None;sites=[]
    for line in dis.splitlines():
        m=re.match(r'([0-9a-f]+) <([^>]+)>:',line)
        if m:owner=m[2]
        if re.search(r'\b(?:b|bl)\s+0x8f60821c <rpm_send_data>',line):sites.append({'owner':owner,'line':line.strip()})
    if [x['owner'] for x in sites]!=['regulator_enable','regulator_disable']:raise ValueError('unexpected ABL direct sites')
    (out/'rpm-bounded.dis').write_text('\n'.join(listing)+'\n')
    report={'passed':True,'parser_fixture_cases':fixtures(),'inputs':inputs,'segments':stage_segments,'strings_file_offsets':strings,'bounded_instruction_windows':evidence,'ABL_direct_rpm_send_data_branches':sites,'ABL_disassembly_sha256':hashlib.sha256(dis.encode()).hexdigest(),'runtime_tag_provenance':provenance,'cap_comparator':{'definition_attributes':attrs,'bypass_mask':8,'resource_cap_offset':52,'resource_aggregate_offset':24,'definition_max_offset':8,'clock_plan_pointer_offset':64,'maximum_index_offset':72,'entry_stride':40,'frequency_Hz_offset':0,'uint32_Hz_word_khz_bound_only':table_word_bound,'end_to_end_both_context_semantics_qualified':False},'external_log':{'RPM_virtual_region_start':log_start,'RPM_virtual_region_end':log_end,'total_bytes':0x4400,'header_bytes':0x58,'data_power_of_two_bytes':0x4000,'creator_buffer_pointer_offset':0x24,'creator_buffer_size_offset':0x28,'creator_mask_offset':0x2c,'AP_access_qualified':False,'complete_AP_context_source':False},'supported_table_qualified':False,'per_context_AP_initial_vote_qualified':False,'current_boot_identity_qualified':False,'no_lowering_admission':False,'hardware_access':False,'firmware_modified':False,'unresolved':['SBL clock/RPM initial per-master state and sleep inheritance','exact resource translator normalization and current chip/bin eligible plans','safe external per-master active/sleep readback and serialization','current-boot stage identity and complete AP writer ledger']}
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('PASS: 3 pinned ELF stages; 6 parser fixtures; 11 bounded RPM windows; 2 ABL direct sites; 3 coordinator runtime tags; admission remains closed')
if __name__=='__main__':main()
