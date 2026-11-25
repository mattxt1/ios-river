#include "HFIPictureTiming.h"

bool
RiverHFIReservePicture(struct RiverHFIPictureTiming *timing, uint64_t timestampUS,
    uint64_t clientPicture, uint64_t *wireTimestampUS)
{
    if (!timing || !clientPicture || !wireTimestampUS || timestampUS > INT64_MAX ||
        timing->lastWireTimestampUS >= INT64_MAX) {
        return false;
    }
    unsigned freeSlot = RiverHFIMaxPendingPictures;
    for (unsigned i = 0; i < RiverHFIMaxPendingPictures; i++) {
        const struct RiverHFIPendingPicture picture = timing->pending[i];
        if (picture.wireTimestampUS && picture.clientPicture == clientPicture) {
            return false;
        }
        if (!picture.wireTimestampUS && freeSlot == RiverHFIMaxPendingPictures) {
            freeSlot = i;
        }
    }
    if (freeSlot == RiverHFIMaxPendingPictures) {
        return false;
    }
    const uint64_t wire = timestampUS > timing->lastWireTimestampUS ?
        timestampUS : timing->lastWireTimestampUS + 1;
    timing->pending[freeSlot] = (struct RiverHFIPendingPicture){wire, clientPicture};
    timing->lastWireTimestampUS = wire;
    *wireTimestampUS = wire;
    return true;
}

static bool
take(struct RiverHFIPictureTiming *timing, uint64_t wireTimestampUS, uint64_t *clientPicture)
{
    if (!timing || !wireTimestampUS || !clientPicture) {
        return false;
    }
    for (unsigned i = 0; i < RiverHFIMaxPendingPictures; i++) {
        if (timing->pending[i].wireTimestampUS == wireTimestampUS) {
            *clientPicture = timing->pending[i].clientPicture;
            timing->pending[i] = (struct RiverHFIPendingPicture){0};
            return true;
        }
    }
    return false;
}

bool
RiverHFICancelUnpublishedPicture(struct RiverHFIPictureTiming *timing, uint64_t wireTimestampUS)
{
    uint64_t unused;
    return take(timing, wireTimestampUS, &unused);
}

bool
RiverHFITakePicture(struct RiverHFIPictureTiming *timing, const struct RiverHFICompletedFrame *frame,
    uint64_t *clientPicture)
{
    if (!frame || !frame->payloadBytes || frame->error ||
        (frame->flags & (RiverHFIOutputTimestampInvalid | RiverHFIOutputCodecConfig))) {
        return false;
    }
    return take(timing, frame->timestampUS, clientPicture);
}
