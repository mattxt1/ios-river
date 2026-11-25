#!/usr/bin/env python3
"""Integrity and source-path checks, not a claim of device decode validation."""
import hashlib,json,pathlib,sys
COMMIT='05c5148b1b9235519c8733a0586e984603c3cd82'
def blobsha(d):return hashlib.sha1(b'blob '+str(len(d)).encode()+b'\0'+d).hexdigest()
def main():
 root,out=map(pathlib.Path,sys.argv[1:]); tree=json.loads((root/'tree.json').read_text()); manifest=json.loads((root/'source-manifest.json').read_text());assert tree['sha']==manifest['commit']==COMMIT and not tree['truncated']
 objects={x['path']:x['sha'] for x in tree['tree'] if x['type']=='blob'};files={}
 for n,m in manifest['files'].items():
  d=(root/n).read_bytes();assert hashlib.sha256(d).hexdigest()==m['sha256'] and blobsha(d)==objects[n],n;files[n]=m['sha256']
 decoder=(root/'userland/src/mfc_decoder.c').read_text();driver=(root/'drivers/media/mfc/hakios.exynos_mfc.c').read_text();inject=(root/'userland/src/inject_media.c').read_text();test=(root/'userland/src/mfc_vt.m').read_text()
 checks={
 'source_ABI_pinned_20F66':'16.5 (20F66)' in decoder,
 'private_registration':'VTRegisterVideoDecoderWithInfo_' in decoder,
 'derived_object':'CMDerivedObjectCreate_' in decoder,
 'decoder_vtable_version_3':'decoder_class = { 3,' in decoder,
 'device_absence_skips_registration':'access("/dev/hakios-mfc", F_OK)' in decoder,
 'creation_failure_retains_software_route':'return ERR_COULD_NOT_FIND;' in decoder,
 'constructor_device_wait':'wait_for_mfc' in inject and 'hakios_mfc_decoder_register();' in inject,
 'pool_NV12':'kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange' in decoder and 'CVPixelBufferPoolCreatePixelBuffer' in decoder,
 'ioctl_decode':'HAKIOS_MFC_DECODE' in decoder,
 'private_emission':'VTDecoderSessionEmitDecodedFrame_' in decoder,
 'parameter_sets':'CMVideoFormatDescriptionGetH264ParameterSetAtIndex' in decoder,
 'zero_copy_custom_surface':'HakiosMFCFrame' in decoder and 'hakios_surface_mfc_frame' in driver,
 'zero_copy_seed_change':'hakios_surface_written' in driver,
 'bounded_pending':'#define PENDING_MAX             64' in decoder,
 'drain_path':'finish_delayed(void *decoder)' in decoder,
 'kernel_expected_CRCs':'static const uint32_t test_crc[6]' in driver,
 'VT_test_compares_pixels':'crc_of(CVPixelBufferRef image)' in test and 'r->expected[index] == crc' in test,
 }
 assert all(checks.values()),checks
 # Fixtures ensure byte identity checks reject a changed file, even if text
 # still contains every architecture token. No upstream code is executed.
 sample=b'source\n';assert blobsha(sample)!=blobsha(sample+b' ');assert hashlib.sha256(sample).digest()!=hashlib.sha256(sample+b' ').digest()
 report={'passed':True,'commit':COMMIT,'source_checks':checks,'git_blob_and_sha256_checked_files':files,'integrity_negative_fixtures':2,'Scion_device_test_run':False,'River_private_ABI_qualified':False,'River_hardware_decode_proved':False,'hardware_access':False,'native_build':False}
 out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(report,indent=2)+'\n');print(f'PASS: {len(files)} Git blobs/SHA256; {len(checks)} source-path checks; 2 integrity fixtures; no hardware/ABI claim')
if __name__=='__main__':main()
