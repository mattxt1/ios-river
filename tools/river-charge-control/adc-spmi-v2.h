#ifndef RIVER_CHARGE_ADC_SPMI_V2_H
#define RIVER_CHARGE_ADC_SPMI_V2_H

#include <stdbool.h>
#include <stdint.h>

enum river_adc_write {
    RIVER_ADC_START,
    RIVER_ADC_DISABLE,
    RIVER_ADC_RESTORE,
};

struct river_adc_spmi_frame {
    uint32_t command;
    uint32_t data0;
    uint32_t data1;
    bool uses_data1;
};

/* Frame for the already qualified PMI632 ADC USR write channel only. */
bool river_adc_spmi_frame(enum river_adc_write action, const uint8_t configuration[6],
    struct river_adc_spmi_frame *frame);

#endif
