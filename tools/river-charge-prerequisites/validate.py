#!/usr/bin/env python3
"""Pure reported-evidence validation. No hardware, clocks, policy writes or approvals."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any

REGISTERS = frozenset({'batif_rt','qg_status1','typec_misc','typec_snk',
                      'apsd_status','apsd_result','icl_status','icl_max_status',
                      'usb_icl_cfg','jeita_cfg'})
STATES = frozenset({'reported','unavailable','indeterminate'})
REASONS = frozenset({'not_collected','read_failed','identity_unverified',
                     'changed_during_sample','stale','unsupported'})

@dataclass(frozen=True)
class Reading:
    state: str
    raw: int | None = None
    reason: str | None = None

    @classmethod
    def from_data(cls, data: Any) -> 'Reading':
        if not isinstance(data,dict) or data.get('state') not in STATES:
            raise ValueError('Reading requires an explicit evidence state')
        state=data['state']
        if state=='reported':
            if set(data)!={'state','raw'} or type(data['raw']) is not int or not 0<=data['raw']<=255:
                raise ValueError('Reported reading requires exactly one byte')
            return cls(state,data['raw'])
        if set(data)!={'state','reason'} or data['reason'] not in REASONS:
            raise ValueError('Unavailable/indeterminate reading requires a known reason and no raw value')
        return cls(state,reason=data['reason'])

def missing_sample() -> dict:
    return {'schema':1,'context':{'identity':'unavailable','stable':None},
            'registers':{k:{'state':'unavailable','reason':'not_collected'} for k in sorted(REGISTERS)}}

def _group(readings: dict[str,Reading], keys: list[str], context: str | None) -> dict:
    cells=[readings[k] for k in keys]
    uncertain=[c.reason for c in cells if c.state=='indeterminate']
    if uncertain:
        return {'state':'indeterminate','reasons':sorted(set(uncertain))}
    absent=[k for k in keys if readings[k].state=='unavailable']
    if absent:
        return {'state':'unavailable','missing_registers':absent}
    if context:
        return {'state':'indeterminate','reason':context}
    return {'state':'reported'}

def validate(data: Any) -> dict:
    if not isinstance(data,dict) or set(data)!={'schema','context','registers'} or type(data['schema']) is not int or data['schema']!=1:
        raise ValueError('Unsupported evidence schema')
    ctx=data['context']
    if not isinstance(ctx,dict) or set(ctx)!={'identity','stable'} or ctx['identity'] not in {'verified','unavailable','indeterminate'} or ctx['stable'] is not None and type(ctx['stable']) is not bool:
        raise ValueError('Explicit identity and bracket status required')
    if not isinstance(data['registers'],dict) or set(data['registers'])!=REGISTERS:
        raise ValueError('Only the fixed passive register shortlist is accepted')
    r={k:Reading.from_data(v) for k,v in data['registers'].items()}
    context=None if ctx['identity']=='verified' and ctx['stable'] is True else 'identity_or_bracket_not_verified'
    presence=_group(r,['batif_rt','qg_status1'],context)
    if presence['state']=='reported':
        missing=r['batif_rt'].raw&0x30;qg=bool(r['qg_status1'].raw&1)
        presence.update(missing_flags=missing,qg_present=qg)
        if qg != (missing==0):
            presence.update(state='indeterminate',reason='presence_sources_disagree')
        else:
            presence['agreement']='present' if qg else 'absent'
    typec=_group(r,['typec_misc','typec_snk'],context)
    if typec['state']=='reported':
        misc=r['typec_misc'].raw;attached=bool(misc&1);source_role=bool(misc&0x40)
        typec.update(attached=attached,orientation_bit=bool(misc&2),source_role_bit=source_role,vbus_error_flag=bool(misc&0x10),role=('source/DFP' if source_role else 'sink/UFP') if attached else 'not_qualified_detached')
        if not attached:
            typec['rp_advertisement']='not_applicable_detached'
        elif source_role:
            typec['rp_advertisement']='not_applicable_source_role'
        else:
            mask=r['typec_snk'].raw&15
            value={8:'default',4:'Rp1.5A',2:'Rp3A',1:'short/noncompliant'}.get(mask)
            if value is None:
                typec.update(state='indeterminate',reason='unrecognized_or_combined_Rp_bits',rp_bits=mask)
            else:
                typec['rp_advertisement']=value
        typec['usable_current_budget_uA']=None
    apsd=_group(r,['apsd_status','apsd_result'],context)
    if apsd['state']=='reported':
        apsd.update(done=bool(r['apsd_status'].raw&1),result_masked_raw=r['apsd_result'].raw&0x7f)
        if not apsd['done']:
            apsd.update(state='indeterminate',reason='apsd_not_complete')
        apsd['charger_type']='not_inferred_from_raw_bits'
    limits={}
    for label,key in [('configured','usb_icl_cfg'),('settled','icl_status'),('maximum_status','icl_max_status')]:
        value=_group(r,[key],context)
        if value['state']=='reported':
            raw=r[key].raw
            value['raw']=raw
            if raw>60:
                value.update(state='indeterminate',reason='outside_exact_PMI632_parameter_range',limit_uA=None)
            else:
                value['limit_uA']=raw*50000
        value['kind']='input_limit_register_not_measured_current'
        limits[label]=value
    configured=limits['configured'];settled=limits['settled']
    if configured['state']=='reported' and settled['state']=='reported':
        relationship='equal' if configured['limit_uA']==settled['limit_uA'] else 'different'
    else:
        relationship='indeterminate'
    jeita=_group(r,['jeita_cfg'],context)
    if jeita['state']=='reported':
        jeita['soft_compensation_enable_bits_raw']=r['jeita_cfg'].raw&15
    return {'schema':1,'context_claims_validated_from_input':ctx.copy(),
            'context_independently_verified_by_component':False,
            'presence':presence,'typec':typec,'apsd':apsd,
            'input_limits':limits,'configured_vs_settled':relationship,
            'jeita_configuration':jeita,
            'actual_pack_temperature':'unavailable_not_measured_by_this_component',
            'actual_input_current':'unavailable_not_measured_by_this_component',
            'usable_input_budget':'indeterminate_requires_full_source_and_thermal_policy',
            'installed_pack_profile':'indeterminate_requires_selector_and_pack_evidence',
            'charge_enable_approved':False}

if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('snapshot',type=Path)
    args=p.parse_args();print(json.dumps(validate(json.loads(args.snapshot.read_text())),indent=2))
