#ifndef RIVER_CHARGE_ADC_CONTROL_H
#define RIVER_CHARGE_ADC_CONTROL_H

#include <stdbool.h>
#include <stdint.h>

enum {
    RIVER_HC_STATUS = 0x08,
    RIVER_HC_CONFIG = 0x42,
    RIVER_HC_DATA = 0x50,
};

struct river_adc_io {
    /* Claim only after qualifying the PMI632 USR bank, calibration and
     * coexistence with other requesters. Keep the claim until release.
     */
    bool (*claim)(void *context, uint64_t deadline_us);
    void (*release)(void *context, bool unusable);
    uint64_t (*now_us)(void *context);
    bool (*read)(void *context, uint8_t address, uint8_t *bytes, uint8_t length,
        uint64_t deadline_us);
    bool (*start)(void *context, const uint8_t configuration[6], uint64_t deadline_us);
    void (*wait)(void *context, uint32_t duration_us);
    /* Finish or cancel the claimed operation. This must be bounded even if
     * the measurement deadline elapsed or the original write was ambiguous.
     * Verify the USR bank is disabled and restore its non-trigger config.
     * The ADC_TM, CAL and charger banks are outside this interface.
     */
    bool (*finish)(void *context, const uint8_t previous[6]);
};

enum river_adc_outcome {
    RIVER_ADC_COMPLETE,
    RIVER_ADC_UNAVAILABLE,
    RIVER_ADC_STATE_UNCONFIRMED,
};

/* Only a fresh completion in a claimed transaction produces a result. A
 * successful callback set needs actual PMI632 hardware qualification.
 */
enum river_adc_outcome river_adc_read_pack(const struct river_adc_io *io,
    void *context, uint64_t deadline_us, uint16_t *code);

#endif
