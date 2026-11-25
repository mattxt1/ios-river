#ifndef RIVER_VENUS_HFI_PICTURE_TIMING_H
#define RIVER_VENUS_HFI_PICTURE_TIMING_H

#include "HFIDecode.h"

enum { RiverHFIMaxPendingPictures = 32 };

struct RiverHFIPendingPicture {
    uint64_t wireTimestampUS;
    uint64_t clientPicture;
};

struct RiverHFIPictureTiming {
    uint64_t lastWireTimestampUS;
    struct RiverHFIPendingPicture pending[RiverHFIMaxPendingPictures];
};

/* Used by one serialized H.264 session owner. Assign each submitted
 * picture a distinct HFI timestamp. Keep original PTS and duration in
 * the caller's picture record, indexed by clientPicture. */
bool RiverHFIReservePicture(struct RiverHFIPictureTiming *timing, uint64_t timestampUS,
    uint64_t clientPicture, uint64_t *wireTimestampUS);

/* A definitely unpublished command can release its reservation. For
 * ambiguous publication the owner must quarantine until proven shutdown. */
bool RiverHFICancelUnpublishedPicture(struct RiverHFIPictureTiming *timing, uint64_t wireTimestampUS);

/* Consume a validated FBD's correlation, independent of ETB completion
 * and output buffer order. The caller still owns output DMA and decides
 * whether to display a matched picture. */
bool RiverHFITakePicture(struct RiverHFIPictureTiming *timing, const struct RiverHFICompletedFrame *frame,
    uint64_t *clientPicture);

#endif
