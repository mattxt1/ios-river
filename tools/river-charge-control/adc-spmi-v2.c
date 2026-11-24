#include "adc-spmi-v2.h"
#include "adc-control.h"

static uint32_t
pack4(const uint8_t data[4])
{
    return (uint32_t)data[0] | (uint32_t)data[1] << 8 |
        (uint32_t)data[2] << 16 | (uint32_t)data[3] << 24;
}

bool
river_adc_spmi_frame(enum river_adc_write action, const uint8_t configuration[6],
    struct river_adc_spmi_frame *frame)
{
    if (!frame) {
        return false;
    }
    struct river_adc_spmi_frame command = {0};
    /* The stock v2 EXT_WRITEL opcode is zero. The selected channel
     * supplies the SID and peripheral, leaving offset and byte count here.
     */
    switch (action) {
    case RIVER_ADC_START:
        if (!configuration || (configuration[0] & 0x7c) != 0x18 ||
            (configuration[1] & 7) || configuration[2] != 0x4a ||
            (configuration[3] & 0x0f) || configuration[4] != 0x80 ||
            !(configuration[5] & 0x80)) {
            return false;
        }
        command.command = (RIVER_HC_CONFIG << 4) | (6 - 1);
        command.data0 = pack4(configuration);
        command.data1 = (uint32_t)configuration[4] | (uint32_t)configuration[5] << 8;
        command.uses_data1 = true;
        break;
    case RIVER_ADC_DISABLE:
        command.command = 0x46 << 4;
        break;
    case RIVER_ADC_RESTORE:
        if (!configuration || configuration[4] != 0 || (configuration[5] & 0x80)) {
            return false;
        }
        command.command = (RIVER_HC_CONFIG << 4) | (4 - 1);
        command.data0 = pack4(configuration);
        break;
    default:
        return false;
    }
    *frame = command;
    return true;
}
