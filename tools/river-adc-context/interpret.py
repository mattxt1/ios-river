"""Pure version-aware interpretation of pinned stock controller/config metadata.

No hardware access; supplied raw metadata is not independently authenticated.
"""
def interpret(version, apid, owner_raw, status, digital, avg, channel, settle,
              enable, request, thermal_sources, batif_channels):
    numbers=[version,apid,owner_raw,status,digital,avg,channel,settle,enable,request,thermal_sources,batif_channels]
    if any(type(x) is not int for x in numbers):
        raise ValueError('Only integer reported metadata accepted')
    if not 0<=version<=0xffffffff or not 0<=owner_raw<=0xffffffff or not 0<=apid<256 or any(not 0<=x<=255 for x in numbers[3:]):
        raise ValueError('Reported metadata out of range')
    if not 0x20010000<=version<0x50000000:
        return {'state':'unavailable','reason':'unsupported_arbiter_version','ownership_verified':False,'charge_enable_approved':False}
    owner=owner_raw&7
    v2=version<0x30000000
    return {'state':'reported_configuration_only','stock_version_family':'v2' if v2 else 'v3',
            'stock_dt_ee':0,'adc_apid':apid,'owner_field':owner,
            'owner_field_role':'stock_irq_owner_and_write_owner_cache',
            'stock_linux_write_mode_allowed':owner==0 if v2 else True,
            'stock_linux_mode_basis':'owner_equals_EE' if v2 else 'unconditional_0600',
            'exclusive_owner':None,'ownership_verified':False,
            'adc_status_req_eoc_raw':status&3,'adc_cal_val':(digital>>6)&1,
            'adc_cal_selection':(digital>>4)&3,'adc_decimation':(digital>>2)&3,
            'adc_average':avg&7,'adc_channel':channel,'adc_settle':settle&15,
            'adc_enable_bit':bool(enable&128),'adc_request_bit':bool(request&128),
            'thermreg_die_adc_selected':bool(thermal_sources&2),
            'thermreg_die_comparator_selected':bool(thermal_sources&1),
            'thermreg_connector_adc_selected':bool(thermal_sources&16),
            'batif_die_channel_enabled':bool(batif_channels&4),
            'batif_connector_channel_enabled':bool(batif_channels&16),
            'battery_thermal_protection_verified':False,
            'calibration_validity_verified':False,'fresh_temperature':'unavailable',
            'permission_metadata_is_exclusivity':False,'charge_enable_approved':False}
