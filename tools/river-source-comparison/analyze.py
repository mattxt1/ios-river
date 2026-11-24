"""Offline source comparison of reported indicators and fixed passive snapshots.

No collector, hardware operations, source policy, PD inference or current estimate.
"""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    'river_passive_validation', Path(__file__).resolve().parents[1] / 'river-charge-prerequisites/validate.py')
_validator = importlib.util.module_from_spec(_spec)
import sys
sys.modules[_spec.name] = _validator
_spec.loader.exec_module(_validator)

FIELDS = {'label', 'runtime', 'boot_id', 'cable_id', 'device_port_id',
          'source_port_id', 'observation', 'passive_snapshot'}
INDICATORS = {'unknown', 'charging_indication', 'battery_ok_without_charging_indication'}


def _record(record):
    if not isinstance(record, dict) or set(record) != FIELDS:
        raise ValueError('Explicit comparison record fields required')
    if not isinstance(record['label'], str) or not record['label'].strip():
        raise ValueError('Source label required')
    if record['runtime'] not in {'fastboot', 'xnu', 'unknown'}:
        raise ValueError('Unsupported runtime')
    for field in ['boot_id', 'cable_id', 'device_port_id', 'source_port_id']:
        value = record[field]
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError('Unknown provenance must be None')
    obs = record['observation']
    if (not isinstance(obs, dict) or set(obs) != {'kind', 'indicator', 'reference'}
            or obs['kind'] not in {'user_report', 'imported_log', 'unavailable'}
            or obs['indicator'] not in INDICATORS
            or not isinstance(obs['reference'], str) or not obs['reference'].strip()
            or obs['kind'] == 'unavailable' and obs['indicator'] != 'unknown'):
        raise ValueError('Explicit observation provenance required')
    return _validator.validate(record['passive_snapshot'])


def compare(left, right):
    l, r = _record(left), _record(right)
    controls = {}
    for key in ['runtime', 'boot_id', 'cable_id', 'device_port_id']:
        a, b = left[key], right[key]
        controls[key] = ('unknown' if a is None or b is None or a == 'unknown' or b == 'unknown'
                         else 'same_reported' if a == b else 'different_reported')
    comparisons = {}
    fields = [('presence', l['presence'], r['presence']),
              ('typec', l['typec'], r['typec']), ('apsd', l['apsd'], r['apsd'])]
    fields += [('icl_' + k, l['input_limits'][k], r['input_limits'][k])
               for k in ['configured', 'settled', 'maximum_status']]
    for name, a, b in fields:
        if a['state'] == b['state'] == 'reported':
            comparisons[name] = {'state': 'comparable_reported',
                                 'relationship': 'equal' if a == b else 'different',
                                 'left': a, 'right': b}
        else:
            comparisons[name] = {'state': 'unavailable_or_indeterminate',
                                 'left': a, 'right': b}
    a, b = left['observation']['indicator'], right['observation']['indicator']
    indicator = 'unknown' if 'unknown' in [a, b] else 'same_reported' if a == b else 'different_reported'
    return {'schema': 1, 'labels': [left['label'], right['label']],
            'reported_indicator_relationship': indicator,
            'observations': [left['observation'].copy(), right['observation'].copy()],
            'controls': controls, 'passive_comparisons': comparisons,
            'source_port_provenance': [left['source_port_id'], right['source_port_id']],
            'causal_attribution': 'undetermined_source_port_cable_role_and_runtime_policy',
            'usb_pd': 'not_established', 'net_battery_current': 'unavailable',
            'input_limit_is_measured_current': False,
            'bootloader_ui_is_net_current_measurement': False,
            'context_independently_verified': False, 'charge_enable_approved': False}


if __name__ == '__main__':
    import argparse, json
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pair', type=Path)
    a = p.parse_args()
    pair = json.loads(a.pair.read_text())
    if not isinstance(pair, list) or len(pair) != 2:
        raise ValueError('Exactly two comparison records required')
    print(json.dumps(compare(*pair), indent=2))
