"""Metadata-only strict Venus MDT/split intake. Never authenticates or loads code."""
import hashlib
import struct

MAX_MDT = 1024*1024
MAX_PHDRS = 128
MAX_SPAN = 8*1024*1024
E = struct.Struct('<16sHHIIIIIHHHHHH')
P = struct.Struct('<8I')


def layout(mdt):
    if type(mdt) is not bytes or not E.size <= len(mdt) <= MAX_MDT:
        raise ValueError('bounded MDT bytes required')
    ident,etype,machine,version,entry,phoff,shoff,flags,ehsize,phsize,count,_,_,_=E.unpack_from(mdt)
    if ident[:7] != b'\x7fELF\x01\x01\x01' or version != 1:
        raise ValueError('only ELF32 little-endian version1 supported')
    # Stock pil_mdt indexes immediately after its ELF32 header, not arbitrary
    # e_phoff. Reject ambiguity instead of accepting two different layouts.
    if ehsize != E.size or phoff != E.size or phsize != P.size:
        raise ValueError('incompatible contiguous ELF32 program table')
    if not 1 <= count <= MAX_PHDRS or E.size+count*P.size > len(mdt):
        raise ValueError('invalid/truncated bounded program table')
    segments=[];hash_headers=[]
    for index in range(count):
        typ,offset,vaddr,paddr,filesz,memsz,pflags,align=P.unpack_from(mdt,E.size+index*P.size)
        is_hash=pflags & (7<<24) == 2<<24
        if is_hash:
            hash_headers.append(index)
            continue
        if typ != 1:
            continue
        if filesz > memsz:
            raise ValueError('load file larger than memory')
        if not memsz:
            continue
        if paddr+memsz > 1<<32:
            raise ValueError('32-bit segment extent overflow')
        if align not in (0,1) and (align & (align-1) or align > 4*1024*1024):
            raise ValueError('unsupported segment alignment')
        segments.append({'program_index':index,'file':f'venus.b{index:02d}' if filesz else None,
                         'filesz':filesz,'memsz':memsz,'paddr':paddr,
                         'relocatable':bool(pflags & (1<<27)),'alignment':align,
                         'zero_fill_offset':filesz,'zero_fill_bytes':memsz-filesz})
    if not segments:
        raise ValueError('no nonhash loadable segment')
    # Deliberately narrow first intake: accept one relocatable image only.
    # Fixed/mixed images need a separately qualified address map, not guessed RAM.
    if not all(s['relocatable'] for s in segments):
        raise ValueError('fixed/mixed layout requires separate qualification')
    segments.sort(key=lambda s:s['paddr'])
    for a,b in zip(segments,segments[1:]):
        if a['paddr']+a['memsz'] > b['paddr']:
            raise ValueError('overlapping load memory')
    if not any(s['paddr'] <= entry < s['paddr']+s['memsz'] for s in segments):
        raise ValueError('entry outside loadable image')
    base=segments[0]['paddr'];end=max(s['paddr']+s['memsz'] for s in segments)
    span=((end+4095)&~4095)-base
    if span>MAX_SPAN or sum(s['filesz'] for s in segments)>MAX_SPAN:
        raise ValueError('exceeds stock River8MiB intake ceiling')
    if not hash_headers or len(mdt)==E.size+count*P.size:
        raise ValueError('hash metadata/trailing material not present')
    return {'format':'strict_relocatable_ELF32_MDT','mdt_sha256':hashlib.sha256(mdt).hexdigest(),
            'mdt_bytes':len(mdt),'opaque_tail_bytes':len(mdt)-E.size-count*P.size,
            'machine_raw':machine,'type_raw':etype,'entry_raw':entry,
            'logical_base':base,'page_rounded_span':span,'segments':segments,
            'hash_program_indices':hash_headers,'intake_complete':False,
            'hash_header_is_authentication':False,'signature_verified':False,
            'PAS_authentication':'not_performed','PAS_id_required':9,
            'qualified_for_load':False,'hardware_access':False}


def check_bundle(mdt, blobs):
    result=layout(mdt)
    if type(blobs) is not dict:
        raise ValueError('explicit split-byte dictionary required')
    required={s['file']:s['filesz'] for s in result['segments'] if s['file']}
    if set(blobs)!=set(required):
        raise ValueError('missing or unexpected split files')
    for name,size in required.items():
        if type(blobs[name]) is not bytes or len(blobs[name])!=size:
            raise ValueError('split size mismatch')
    result['files']={name:{'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
                     for name,data in sorted(blobs.items())}
    result['intake_complete']=True
    return result


def check_stock_bundle(mdt, blobs):
    """Accept the observed stock b00/b01 duplicates only after exact proof.

    Keep all source files. These duplicates are metadata containers, never load
    splits or an independent signature/authentication result.
    """
    result=layout(mdt)
    if type(blobs) is not dict or not {'venus.b00','venus.b01'} <= set(blobs):
        raise ValueError('both explicit metadata container duplicates required')
    prefix,tail=blobs['venus.b00'],blobs['venus.b01']
    count=E.unpack_from(mdt)[10];table_end=E.size+count*P.size
    if (type(prefix) is not bytes or type(tail) is not bytes
            or len(prefix)!=table_end or prefix+tail!=mdt):
        raise ValueError('MDT must equal exact contiguous b00+b01')
    p0=P.unpack_from(mdt,E.size);p1=P.unpack_from(mdt,E.size+P.size)
    if p0[0]==1 or p0[4]!=len(prefix) or 1 not in result['hash_program_indices'] or p1[4]!=len(tail):
        raise ValueError('metadata container header sizes/roles disagree')
    required={name:data for name,data in blobs.items() if name not in {'venus.b00','venus.b01'}}
    result=check_bundle(mdt,required)
    # Exact observed SHA256 table convention also used by river-wcnss-fw.py.
    # This proves internal integrity only; an attacker can rewrite an unsigned
    # table, so PAS/trust-root verification remains mandatory.
    if len(tail)<40+32*count:raise ValueError('truncated embedded digest table')
    digests={}
    for name,data in blobs.items():
        if name=='venus.b01':continue
        index=int(name.removeprefix('venus.b'))
        expected=tail[40+32*index:40+32*(index+1)]
        if hashlib.sha256(data).digest()!=expected:raise ValueError('embedded segment digest mismatch')
        digests[name]={'program_index':index,'digest_offset':40+32*index,'matches':True}
    result['embedded_segment_hashes_verified']=digests
    result['internal_integrity_verified']=True
    result['container_duplicates_proven']=True
    result['container_files']={name:{'bytes':len(blobs[name]),'sha256':hashlib.sha256(blobs[name]).hexdigest()}
                               for name in ['venus.b00','venus.b01']}
    return result


def staging_plan(mdt, blobs):
    """Source-ordered relative plan only; no physical address/reservation claim."""
    result=check_stock_bundle(mdt,blobs)
    base=result['logical_base']
    copies=[]
    for segment in result['segments']:
        offset=segment['paddr']-base
        if segment['filesz']:
            copies.append({'kind':'split_copy','file':segment['file'],'offset':offset,
                           'bytes':segment['filesz']})
        if segment['zero_fill_bytes']:
            copies.append({'kind':'zero_fill','offset':offset+segment['filesz'],
                           'bytes':segment['zero_fill_bytes']})
    result['relative_staging_plan']={
        'reservation_bytes_required':MAX_SPAN,'reservation_alignment_required':4*1024*1024,
        'physical_base':None,'reservation_verified':False,
        'metadata_copy_before_init':{'file':'venus.mdt','offset':0,'bytes':len(mdt)},
        'PAS_id':9,'PAS_mem_setup_extent':result['page_rounded_span'],
        'after_mem_setup':copies,'entry_offset':result['entry_raw']-base,
        'order':['reserve_and_acquire','stage_full_MDT','trusted_init_image',
                 'trusted_mem_setup','map_stage_splits_and_zero_fill','cache_visibility',
                 'trusted_auth_reset','trusted_shutdown','confirm_memory_access',
                 'clear_owned_staging','release_owned_resources_keep_RAM_reservation'],
        'execution_enabled':False}
    return result


if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mdt',type=Path);p.add_argument('--split-directory',type=Path);p.add_argument('--stock-container',action='store_true');a=p.parse_args()
    if a.mdt.is_symlink():raise ValueError('symlink MDT refused')
    with a.mdt.open('rb') as stream:mdt=stream.read(MAX_MDT+1)
    result=layout(mdt)
    if a.stock_container and not a.split_directory:raise ValueError('stock containers need split-directory')
    if a.split_directory:
        blobs={}
        for segment in result['segments']:
            name=segment['file']
            if not name:continue
            path=a.split_directory/name
            if path.is_symlink():raise ValueError('symlink split refused')
            with path.open('rb') as stream:blobs[name]=stream.read(segment['filesz']+1)
        if a.stock_container:
            for name in ['venus.b00','venus.b01']:
                path=a.split_directory/name
                if path.is_symlink():raise ValueError('symlink metadata container refused')
                with path.open('rb') as stream:blobs[name]=stream.read(MAX_MDT+1)
        result=check_stock_bundle(mdt,blobs) if a.stock_container else check_bundle(mdt,blobs)
    print(json.dumps(result,indent=2))
