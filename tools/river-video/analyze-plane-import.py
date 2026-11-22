#!/usr/bin/env python3
"""Fail closed when interpreting the isolated probe's bounded JSON output."""
import argparse,json
from pathlib import Path

RGB=[[224,32,64,255],[48,208,80,255],[64,96,224,255],[192,160,48,255]]
Y=[[32,80,144,208],[64,112,176,224]]
UV=[[[40,200],[72,168],[104,136],[136,104]],[[216,56],[184,88],[152,120],[120,152]]]
BOOLEAN_FIELDS={'file_hash_matches','uuid_matches','method_owner_matches','dispatch_owner_matches',
 'gl_symbols_owner_matches','expected_gpu','pass','accepted','direct_rgba','bgra_iosurface',
 'buffer_available','surface_available','base_available','cv_planar','layout_valid','base_matches','offset_valid'}

def wire_bool(value):
    if type(value) is bool:return value
    if type(value) is int and value in (0,1):return bool(value)
    raise ValueError('invalid boolean wire value')

def expected(case,phase,plane):
    if case in ('direct_rgba_control','bgra_iosurface_control'):return RGB
    return [[*(UV[phase==2][q] if plane else [Y[phase>0][q],0]),0,255] for q in range(4)]

def analyze(raw,manifest,exit_code):
    result={'result':'indeterminate','exit':21,'device_rendering_success':False,
            'scope':'isolated offscreen components; no decode/display/AVPlayer conclusion'}
    try:
        assert len(raw)<=65536,'readback exceeded cap'
        if exit_code==124:return dict(result,reason='hard_deadline',process_exit=124)
        records=[];own_bytes=0
        for line in raw.splitlines():
            try:r=json.loads(line)
            except (ValueError,UnicodeDecodeError):continue
            if not isinstance(r,dict) or r.get('token')!=manifest['token']:continue
            assert len(line)<=4096,'record exceeded cap'
            for key in BOOLEAN_FIELDS & r.keys():r[key]=wire_bool(r[key])
            records.append(r);own_bytes+=len(line)+1
        assert own_bytes<=32768 and len(records)<=100,'own output exceeded cap'
        def events(event):return [r for r in records if r.get('event')==event]
        summaries=events('summary');assert len(summaries)==1,'missing/duplicate summary'
        summary=summaries[0];assert records[-1] is summary,'summary not final'
        assert summary['exit']==exit_code and exit_code in (0,20,21),'exit/summary mismatch'
        if exit_code==21:return dict(result,reason='probe_reported_indeterminate',process_exit=exit_code,
            last_stage=summary.get('last_stage'),layout_failures={r.get('case'):r.get('layout_failures') for r in events('geometry_allocation')})
        assert not events('exception') and not events('indeterminate'),'probe error recorded'
        identity=events('renderer_identity');assert len(identity)==1
        assert identity[0]['path']==manifest['renderer_path'] and identity[0]['expected_sha256']==manifest['renderer_sha256'] and identity[0]['file_hash_matches'] is True,'renderer file identity'
        image=events('loaded_image');assert len(image)==1 and image[0]['uuid_matches'] is True and image[0]['uuid']==manifest['renderer_uuid'],'loaded UUID'
        loaded=events('loaded_renderer');assert len(loaded)==1
        for field in ('method_owner_matches','dispatch_owner_matches','gl_symbols_owner_matches','expected_gpu'):assert loaded[0][field] is True,'renderer ownership'
        assert 'FD506' in loaded[0]['renderer'],'unexpected GPU'
        allocation=events('allocation');assert len(allocation)==1 and allocation[0]['bgra_status']==allocation[0]['nv12_status']==0,'allocation failed'
        geometry=events('geometry');assert len(geometry)==3,'missing plane geometry'
        roots=events('geometry_allocation');assert len(roots)==2 and {r['case'] for r in roots}=={'bgra','nv12'},'missing allocation metadata'
        root_by_case={r['case']:r for r in roots}
        for r in roots:
            bgra=r['case']=='bgra';fmt=0x42475241 if bgra else 0x34323076
            for field in ('buffer_available','surface_available','base_available','layout_valid'):assert r[field] is True,'invalid root geometry'
            assert r['lock_status']==r['unlock_status']==r['layout_failures']==0,'layout/lock failure'
            assert r['cv_planes']==(0 if bgra else 2) and r['surface_planes'] in ((0,1) if bgra else (2,)) and r['cv_planar'] is (not bgra),'invalid plane-count view'
            assert r['cv_width']==r['surface_width']==128 and r['cv_height']==r['surface_height']==256
            assert r['cv_format']==r['surface_format']==fmt
        for r in geometry:
            bgra=r['format']==0x42475241;assert bgra or r['format']==0x34323076
            assert r['case']==('bgra' if bgra else 'nv12');root=root_by_case[r['case']]
            plane=r['plane'];assert plane in ((0,) if bgra else (0,1))
            assert r['width']==128//(2 if plane else 1) and r['height']==256//(2 if plane else 1)
            assert r['bpe']==(4 if bgra else 2 if plane else 1)
            assert r['cv_width']==r['width'] and r['cv_height']==r['height'] and r['cv_stride']==r['stride']
            assert r['element_width']==r['element_height']==1
            assert r['base_available'] is r['base_matches'] is r['offset_valid'] is True
            assert r['allocation']==root['allocation']
            assert r['stride']>=r['width']*r['bpe'] and 0<=r['offset'] and r['offset']+r['height']*r['stride']<=r['allocation']
            if bgra:assert r['offset']==0 and root['root_stride']==r['stride'] and root['root_bpe']==4 and root['root_element_width']==root['root_element_height']==1,'packed root mismatch'
        assert len({(r['format'],r['plane']) for r in geometry})==3,'duplicate geometry'
        y=next(r for r in geometry if r['case']=='nv12' and r['plane']==0);uv=next(r for r in geometry if r['case']=='nv12' and r['plane']==1)
        assert uv['offset']>=32768 and uv['offset']>=y['offset']+y['stride']*y['height'],'overlapping/small UV displacement'
        reads=events('readback');imports=events('import');checked=[]
        for r in reads:
            case,phase,plane=r['case'],r['phase'],r['plane'];assert phase in (0,1,2) and plane in (0,1)
            assert case in ('direct_rgba_control','bgra_iosurface_control','luminance_alpha','red_rg')
            want=expected(case,phase,plane)
            assert r['expected']==want,'unexpected reference'
            actual=r['actual'];assert len(actual)==4 and all(len(v)==4 for v in actual),'sample shape'
            assert all(type(v) is int and 0<=v<=255 for pixel in actual for v in pixel),'sample range'
            assert all(abs(a-b)<=2 for actual_pixel,want_pixel in zip(actual,want) for a,b in zip(actual_pixel,want_pixel)),'component mismatch'
            assert r['pass'] is True and r['gl_error']==r['mismatches']==0,'readback error'
            checked.append((case,phase,plane))
        assert len(set(checked))==len(checked),'duplicate component sample'
        for case in ('direct_rgba_control','bgra_iosurface_control'):assert checked.count((case,0,0))==1,'missing control'
        control_import=[r for r in imports if r['case']=='bgra_iosurface_control']
        assert len(control_import)==1 and control_import[0]['accepted'] is True and control_import[0]['gl_error']==0,'BGRA import failed'
        states=[]
        for case,formats in [('luminance_alpha',(0x1909,0x190a)),('red_rg',(0x1903,0x8227))]:
            rows=[r for r in imports if r['case']==case]
            assert len(rows)==2 and {r['plane'] for r in rows}=={0,1},'missing/duplicate plane import'
            for r in rows:
                assert r['phase']==0 and r['gl_format']==formats[r['plane']] and r['gl_error']==0,'import error/reimport'
                assert type(r['accepted']) is bool
            rejected=any(r['accepted'] is False for r in rows)
            samples=[v for v in checked if v[0]==case]
            if rejected:
                assert not samples,'readback after rejected import'
                markers=[r for r in events('mapping') if r['case']==case]
                assert len(markers)==1 and markers[0]['result']=='rejected' and markers[0]['updates']=='not_run_due_initial_import_failure'
                states.append(2)
            else:
                assert set(samples)=={(case,p,i) for p in range(3) for i in range(2)},'incomplete update/component cases'
                states.append(1)
        assert len(imports)==5 and len(reads)==2+6*states.count(1),'unexpected extra cases'
        cpu=events('cpu_pattern');assert all(r['pass'] is True for r in cpu),'CPU pattern failed'
        assert len([r for r in cpu if r['format']==0x42475241 and r['phase']==0])==1
        expected_phases=[]
        for state in states:expected_phases+=list(range(3)) if state==1 else [0]
        nv=[r for r in cpu if r['format']==0x34323076]
        assert [r['phase'] for r in nv]==expected_phases,'missing CPU update phase'
        at=0
        for state in states:
            n=3 if state==1 else 1;seeds=[r['seed'] for r in nv[at:at+n]]
            assert len(set(seeds))==n,'seed did not change';at+=n
        controls=events('controls');assert len(controls)==1
        cleanup=events('resource_cleanup');assert len(cleanup)==1 and cleanup[0]['gl_error']==0,'resource cleanup error'
        assert controls[0]['direct_rgba'] is controls[0]['bgra_iosurface'] is True
        assert [controls[0]['legacy_mapping'],controls[0]['rg_mapping']]==states,'mapping result mismatch'
        code=20 if states==[2,2] else 0;name='rejected' if code==20 else 'pass'
        assert exit_code==code and summary['result']==name,'classification mismatch'
        return dict(result,result=name,exit=code,reason='both_mapping_imports_rejected' if code==20 else 'offscreen_component_updates_verified',
                    controls_passed=True,mapping_states=states,readbacks_validated=len(reads),renderer_identity_verified=True,
                    updates_tested=states.count(1)>0)
    except (AssertionError,KeyError,TypeError,ValueError,IndexError) as e:
        return dict(result,reason=str(e) or 'malformed_or_incomplete_evidence',process_exit=exit_code)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('manifest',type=Path);p.add_argument('capture',type=Path);p.add_argument('exit_code',type=int);args=p.parse_args()
    print(json.dumps(analyze(args.capture.read_bytes(),json.loads(args.manifest.read_text()),args.exit_code),indent=2))
