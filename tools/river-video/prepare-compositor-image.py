#!/usr/bin/env python3
"""Exact 0370 image, one backboardd path token, Android digest repair; no device."""
from pathlib import Path
import argparse,hashlib,json,struct
BASE='6654635aedfcee57fb0251ff41c03554c0e622d805dd5fc7fba8fae54725d787'
OLD=b'riverenv=backboardd:DYLD_INSERT_LIBRARIES=/usr/local/lib/sweetgl-p0340.dylib'
NEW=b'riverenv=backboardd:DYLD_INSERT_LIBRARIES=/private/var/tmp/river-video-nv12-v1.dylib'
def prepare(data):
 assert hashlib.sha256(data).hexdigest()==BASE and data[:8]==b'ANDROID!'
 kernel,=struct.unpack_from('<I',data,8);ramdisk,=struct.unpack_from('<I',data,16);page,=struct.unpack_from('<I',data,36)
 start=page+(kernel+page-1)//page*page;assert data[start:start+8]==b'SWEETXNU'
 line=data[start+0x48:start+0x2a8].split(b'\0')[0];assert len(line)==599 and line.split().count(OLD)==1
 assert sum(b'DYLD_INSERT_LIBRARIES=' in x for x in line.split())==1
 new=line.replace(OLD,NEW);assert len(new)==607 and len(new)<608
 assert [x for x in line.split() if x!=OLD]==[x for x in new.split() if x!=NEW]
 out=bytearray(data);out[start+0x48:start+0x2a8]=new.ljust(608,b'\0')
 sha=hashlib.sha1()
 for part in (data[page:page+kernel],out[start:start+ramdisk],b'',b''):
  sha.update(part);sha.update(struct.pack('<I',len(part)))
 out[576:608]=sha.digest().ljust(32,b'\0')
 before=bytearray(data);after=bytearray(out)
 for a,b in [(576,608),(start+0x48,start+0x2a8)]:before[a:b]=after[a:b]=b'\0'*(b-a)
 assert before==after and len(out)==len(data)<38000000
 return bytes(out),{'cmdline_bytes':607,'old_boot_arguments':line.decode(),'boot_arguments':new.decode(),'only_backboardd_renderer_token_changed':True,'all_other_image_bytes_equal_except_android_digest':True,'kernel_firmware_riverfiles_unchanged':True}
def main():
 p=argparse.ArgumentParser();p.add_argument('base',type=Path);p.add_argument('new_output',type=Path);a=p.parse_args();data=a.base.read_bytes();out,m=prepare(data);a.new_output.mkdir()
 image=a.new_output/'river-video-nv12-compositor.img';image.write_bytes(out);image.chmod(0o600)
 m.update({'image':str(image.resolve()),'image_sha256':hashlib.sha256(out).hexdigest(),'image_bytes':len(out),'rollback_image':str(a.base.resolve()),'rollback_sha256':BASE,'renderer_path':'/private/var/tmp/river-video-nv12-v1.dylib','renderer_sha256':'68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715','source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'temporary_boot_only':True,'requires_preboot_renderer_staging':True,'scope':'backboardd compositor process for all UI on this temporary boot; not app-only'})
 (a.new_output/'manifest.json').write_text(json.dumps(m,indent=2));print(json.dumps(m,indent=2))
if __name__=='__main__':main()
