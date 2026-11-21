#!/usr/bin/env python3
"""Fail-closed, offline checks for a separately approved shared-boot handoff."""
from pathlib import Path
import hashlib,json,re

REJECTED_IMAGE='7e6ac9b9554972f566a96c80e7cd7de2be582b72e9cda526a7106604dc011c77'
BASE_IMAGE='16cade462712d9b421390e85c26569d17b75222a575155007bc7fbf2f9bd9ae8'

def require(condition,message):
    if not condition:raise ValueError(message)

def digest_file(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def approved_profile(pin):
    require(pin.get('approved_reduced_overhead') is True,'Reduced-overhead profile is not armed')
    for key in ['image_sha256','manifest_sha256','launchd_sha256','helper_sha256']:
        require(bool(re.fullmatch('[0-9a-f]{64}',pin.get(key,''))),'Missing pinned '+key)
    require(pin['image_sha256']!=REJECTED_IMAGE,'Previous high-CPU diagnostic is rejected')
    require(pin.get('base_image_sha256')==BASE_IMAGE,'Wrong verified0367 base')
    require(bool(pin.get('profile_label')),'Separate diagnostic attribution required')
    return pin

def verify_handoff(pin,boot,capture):
    approved_profile(pin)
    require(boot.get('accepted') is True,'No successful guarded temporary boot')
    require(boot.get('image_sha256')==pin['image_sha256'],'Boot record image mismatch')
    require(isinstance(boot.get('started'),(float,int)) and isinstance(boot.get('acceptedAt'),(float,int)) and
            0<=boot['acceptedAt']-boot['started']<=60,'Invalid guarded boot times')
    require(capture.get('image_sha256')==pin['image_sha256'],'Capture image mismatch')
    require(capture.get('helper_sha256')==pin['helper_sha256'],'Capture helper mismatch')
    require(type(capture.get('exit_status')) is int and capture['exit_status']==0,'Capture did not exit successfully')
    require(capture.get('complete') is True and capture.get('cleanup_verified') is True,'Capture completion/cleanup unverified')
    boot_seconds=capture.get('boot_seconds')
    require(type(boot_seconds) is int and boot['started']-10<=boot_seconds<=boot['acceptedAt']+120,'Capture is from a different boot')
    path=Path(capture['capture_file']).resolve(strict=True)
    require(path.is_relative_to(Path('/Users/matttyson/Developer/Codex').resolve()),'Capture evidence is outside canonical local storage')
    require(digest_file(path)==capture.get('capture_sha256'),'Capture file fingerprint mismatch')
    text=path.read_text(errors='replace')
    require('# oslog active CT=' in text and '# oslog deadline CT=' in text,'Normal activated capture/deadline evidence missing')
    require(not any(token in text for token in ['# oslog ended reason=','oslog: stream ended','stream did not activate','cpu-clock-unavailable']),
            'Capture ended abnormally')
    return {'profile_label':pin['profile_label'],'image_sha256':pin['image_sha256'],
            'boot_seconds':boot_seconds,'capture_sha256':capture['capture_sha256']}

def verify_runtime(pin,expected_args,identity,launchd_sha,helper_sha,logger_processes):
    approved_profile(pin)
    require(identity['boot_arguments'].split()==expected_args.split(),'Exact diagnostic runtime arguments mismatch')
    require(launchd_sha==pin['launchd_sha256'] and helper_sha==pin['helper_sha256'],'Installed diagnostic fingerprints mismatch')
    require(not logger_processes.strip(),'Wallpaper logger is still active')
    return True

def verify_overlay(pin,base_path):
    """Pin full files first, then independently constrain the semantic overlay."""
    import struct,sys
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
    import adt
    approved_profile(pin)
    manifest_path=Path(pin['manifest_path']).resolve(strict=True)
    require(digest_file(manifest_path)==pin['manifest_sha256'],'Pinned manifest changed')
    manifest=json.loads(manifest_path.read_text());image_path=Path(manifest['image']).resolve(strict=True)
    require(manifest['image_sha256']==pin['image_sha256'] and digest_file(image_path)==pin['image_sha256'],'Pinned diagnostic image changed')
    require(digest_file(base_path)==BASE_IMAGE,'Original0367 image changed')
    def inspect(data):
        require(data[:8]==b'ANDROID!' and len(data)<38000000,'Invalid temporary boot image')
        kernel,_,size=struct.unpack_from('<3I',data,8);page,=struct.unpack_from('<I',data,36)
        offset=page+(kernel+page-1)//page*page;payload=data[offset:offset+size]
        require(payload[:8]==b'SWEETXNU' and len(payload)==size,'Invalid XNU payload')
        segments=[struct.unpack_from('<4Q',payload,0x2a8+i*32) for i in range(struct.unpack_from('<I',payload,12)[0])]
        adt_offset,adt_size=struct.unpack_from('<2Q',payload,0x20);tree,_=adt.parse(payload[adt_offset:adt_offset+adt_size])
        chosen=next(node for node in tree.children if node.name=='chosen');mapping=next(node for node in chosen.children if node.name=='memory-map')
        entry=next(prop for prop in mapping.props if prop[0]=='RiverFiles');address,length=struct.unpack('<2Q',entry[2])
        target=address-struct.unpack_from('<Q',payload,0x38)[0]+struct.unpack_from('<Q',payload,0x10)[0]
        require(segments[-1][0]==target and segments[-1][3]==length,'RiverFiles is not the final payload segment')
        blob=payload[segments[-1][2]:segments[-1][2]+length];require(blob[:8]==b'RIVFILES','Invalid RiverFiles')
        files={}
        for i in range(struct.unpack_from('<I',blob,8)[0]):
            name,mode,offset,size,reserved=struct.unpack_from('<112sIIII',blob,12+i*128);name=name.split(b'\0')[0].decode()
            require(name not in files and offset+size<=len(blob),'Invalid file table');files[name]=(mode,reserved,blob[offset:offset+size])
        return payload,segments,files,tree,mapping
    old,osg,of,ot,om=inspect(Path(base_path).read_bytes());new,nsg,nf,nt,nm=inspect(image_path.read_bytes())
    require(osg[:-1]==nsg[:-1] and all(old[o:o+n]==new[o:o+n] for _,_,o,n in osg[:-1]),'Kernel or firmware payload differs')
    oldargs=old[0x48:0x2a8].split(b'\0')[0];newargs=new[0x48:0x2a8].split(b'\0')[0]
    require(newargs==oldargs+b' rwt=1' and len(newargs)<608,'Unexpected diagnostic command line')
    require(old[:0x20]==new[:0x20] and old[0x38:0x48]==new[0x38:0x48],'Other boot parameters changed')
    oi=next(i for i,p in enumerate(om.props) if p[0]=='RiverFiles');ni=next(i for i,p in enumerate(nm.props) if p[0]=='RiverFiles')
    # Normalize only the expected final blob length before tree comparison.
    addr,_=struct.unpack('<2Q',nm.props[ni][2]);nm.props[ni]=(nm.props[ni][0],nm.props[ni][1],struct.pack('<2Q',addr,osg[-1][3]))
    require(adt.serialize(ot)==adt.serialize(nt),'Unrelated device-tree change')
    helper='/usr/local/bin/river-wallpaper-log';launchd='/System/Library/xpc/launchd.plist'
    require(set(nf)-set(of)=={helper} and not set(of)-set(nf),'Unexpected RiverFiles set')
    require(all(of[p]==nf[p] for p in of if p!=launchd),'Unrelated RiverFiles changed')
    require(nf[helper][:2]==(0o755,0) and hashlib.sha256(nf[helper][2]).hexdigest()==pin['helper_sha256'],'Wrong diagnostic helper')
    require(of[launchd][:2]==nf[launchd][:2]==(0o644,0) and hashlib.sha256(nf[launchd][2]).hexdigest()==pin['launchd_sha256'],'Wrong diagnostic launchd')
    oldconfig,newconfig=plistlib_loads(of[launchd][2]),plistlib_loads(nf[launchd][2])
    job=newconfig['LaunchDaemons'].pop('/System/Library/LaunchDaemons/org.river.wallpaper-trace.plist')
    expected={'Label':'org.river.wallpaper-trace','ProgramArguments':[helper,'-b','-w','-t','420'],'UserName':'root','RunAtLoad':True}
    require(job==expected and oldconfig==newconfig,'Unexpected launch job or persistent configuration')
    return {'image':str(image_path),'image_sha256':pin['image_sha256'],'command_line':newargs.decode(),'kernel_segments_identical':True,'all_other_riverfiles_identical':True}

def plistlib_loads(data):
    import plistlib
    return plistlib.loads(data)
