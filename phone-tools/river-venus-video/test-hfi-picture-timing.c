#include "HFIPictureTiming.h"
#include <assert.h>
#include <stdio.h>

int
main(void)
{
    struct RiverHFIPictureTiming timing = {0};
    uint64_t wire[RiverHFIMaxPendingPictures];
    uint64_t current = 0;
    for (unsigned i = 0; i < RiverHFIMaxPendingPictures; i++) {
        assert(RiverHFIReservePicture(&timing, i % 2 ? 50 : 52, i + 1, wire + i));
        assert(wire[i] == 52 + i);
    }
    assert(!RiverHFIReservePicture(&timing, 55, 80, &current) && !current);
    for (unsigned i = RiverHFIMaxPendingPictures; i > 0; i--) {
        struct RiverHFICompletedFrame frame = {.timestampUS = wire[i - 1]};
        assert(!RiverHFITakePicture(&timing, &frame, &current));
        frame.payloadBytes = 4096;
        frame.flags = RiverHFIOutputTimestampInvalid;
        assert(!RiverHFITakePicture(&timing, &frame, &current));
        frame.flags = RiverHFIOutputCodecConfig;
        assert(!RiverHFITakePicture(&timing, &frame, &current));
        frame.flags = 0;
        assert(RiverHFITakePicture(&timing, &frame, &current) && current == i);
        assert(!RiverHFITakePicture(&timing, &frame, &current));
    }
    assert(RiverHFIReservePicture(&timing, 52, 1, &current) && current > wire[31]);
    uint64_t canceled = current;
    assert(!RiverHFIReservePicture(&timing, 100, 1, &current) && canceled == current);
    assert(RiverHFICancelUnpublishedPicture(&timing, current));
    assert(!RiverHFICancelUnpublishedPicture(&timing, current));
    assert(RiverHFIReservePicture(&timing, INT64_MAX, 1, &current) && current == INT64_MAX);
    assert(!RiverHFIReservePicture(&timing, 1, 2, &current));
    puts("PASS: reordered and duplicate PTS, invalid/repeated FBD, capacity, cancel and wrap");
}
