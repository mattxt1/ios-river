"""Pure, conditional reproduction of the exact River HC scale17 100K B4250 path.

No I/O, defaults, hardware acquisition, or charging decisions. Qualification
records are caller attestations, not evidence this module can independently prove.
"""
from collections.abc import Mapping, Sequence

QUALIFICATIONS = ('identity', 'channel_configuration', 'conversion_completion',
                  'calibration_selection', 'calibration_validity', 'thermistor_path', 'battery_present')
EXPECTED = {'channel': 0x4a, 'adc_hc': True, 'is_pmic_5': True,
            'scale_function': 17, 'calibration_type': 'ADC_HC_RATIO_CAL',
            'cal_val': 0, 'prescaling': 0, 'decimation': 2,
            'hw_settle_time': 0, 'fast_avg_setup': 0, 'vref_mv': 1875,
            'full_scale_code': 0x70e4,
            'table': 'CONFIG_BAT_TEMP_100K_PU_B4250K'}


def unavailable(reason):
    return {'status': 'unavailable', 'reason': reason, 'charge_enable': False}


def convert(sample: Mapping, table: Sequence):
    """Return conditional decidegrees C only for fully qualified, in-table data.

    The caller must pass the pinned table (validated here against its fixed hash)
    and records bound to one externally qualified acquisition transaction.
    """
    import hashlib
    import json
    if not isinstance(sample, Mapping):
        return unavailable('sample')
    txn = sample.get('transaction')
    if not isinstance(txn, str) or not txn.strip():
        return unavailable('transaction')
    q = sample.get('qualification')
    for name in QUALIFICATIONS:
        r = q.get(name) if isinstance(q, Mapping) else None
        if (not isinstance(r, Mapping) or r.get('status') != 'qualified'
                or r.get('transaction') != txn
                or not isinstance(r.get('evidence'), str) or not r['evidence'].strip()):
            return unavailable('qualification.' + name)
    for name, value in EXPECTED.items():
        actual = sample.get(name)
        if type(actual) is not type(value) or actual != value:
            return unavailable('metadata.' + name)
    code = sample.get('raw_code')
    if type(code) is not int or not 0 <= code <= 0x7fff:
        return unavailable('raw_code')
    try:
        digest = hashlib.sha256(json.dumps(table, separators=(',', ':')).encode()).hexdigest()
    except (ValueError, TypeError):
        return unavailable('table')
    if digest != TABLE_SHA256:
        return unavailable('table')
    mv = code * sample['vref_mv'] // sample['full_scale_code']
    # Stock clamps outside the table. Report unavailable instead of an endpoint
    # temperature which could conceal an open/short/unqualified sensor path.
    if not table[-1][0] <= mv <= table[0][0]:
        return unavailable('voltage_outside_table')
    for i, (x, y) in enumerate(table):
        if x == mv:
            temp = y
            break
        if x < mv:
            px, py = table[i-1]
            # The stock interpolation numerator and denominator are negative:
            # their ratio is positive, so integer floor equals C truncation.
            temp = py + ((y-py) * (mv-px)) // (x-px)
            break
    return {'status': 'converted', 'temperature_decic': temp,
            'scaled_voltage_mv': mv, 'transaction': txn,
            'qualification': 'caller_supplied', 'charge_enable': False}

TABLE_SHA256 = '4e23bc3194b7bda4a84fd34f6d8966cdf57f3ca82fef5dccffc077781f9de458'
