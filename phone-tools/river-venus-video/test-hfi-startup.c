#include "HFIStartup.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    const uint8_t init[] = {12, 0, 0, 0, 1, 0, 1, 0, 1, 0, 0, 0};
    const uint8_t query[] = {16, 0, 0, 0, 6, 0, 1, 0, 1, 0, 0, 0, 6, 0, 0, 0};
    uint8_t command[RiverHFIVersionRequestBytes];
    RiverHFIEncodeInit(command);
    assert(memcmp(init, command, sizeof(init)) == 0);
    RiverHFIEncodeVersionRequest(command);
    assert(memcmp(query, command, sizeof(query)) == 0);

    uint8_t ready[] = {20, 0, 0, 0, 1, 0, 2, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0};
    struct RiverHFIInitResponse response = {42, 42};
    for (size_t length = 0; length < sizeof(ready); length++) {
        assert(!RiverHFIReadInit(ready, length, &response));
        assert(response.error == 42 && response.propertyCount == 42);
    }
    assert(RiverHFIReadInit(ready, sizeof(ready), &response));
    assert(response.error == 0 && response.propertyCount == 1);
    ready[12] = 0;
    assert(!RiverHFIReadInit(ready, sizeof(ready), &response));
    ready[8] = 3;
    assert(RiverHFIReadInit(ready, sizeof(ready), &response));
    assert(response.error == 3 && response.propertyCount == 0);
    ready[12] = 2;
    assert(!RiverHFIReadInit(ready, sizeof(ready), &response));
    ready[12] = 1;
    ready[4] = 10;
    assert(!RiverHFIReadInit(ready, sizeof(ready), &response));

    uint8_t property[16 + RiverHFIVersionBytes] = {144, 0, 0, 0, 10, 0, 2, 0, 1, 0, 0, 0, 6, 0, 0, 0};
    char version[RiverHFIVersionBytes + 1];
    memset(version, ':', sizeof(version));
    assert(!RiverHFIReadVersion(property, sizeof(property), version) && version[0] == ':');
    memcpy(property + 17, "TEST", 4);
    for (size_t length = 0; length < sizeof(property); length++) {
        assert(!RiverHFIReadVersion(property, length, version) && version[0] == ':');
    }
    assert(RiverHFIReadVersion(property, sizeof(property), version));
    assert(!memcmp(version, " TEST ", 6) && version[RiverHFIVersionBytes] == '\0');
    property[25] = '\n';
    assert(!RiverHFIReadVersion(property, sizeof(property), version) && version[0] == ' ');
    property[25] = 0;
    property[12] = 7;
    assert(!RiverHFIReadVersion(property, sizeof(property), version));
    property[12] = 6;
    property[8] = 2;
    assert(!RiverHFIReadVersion(property, sizeof(property), version));
    puts("River HFI3xx startup packets, truncation, failure status and version tests passed.");
}
