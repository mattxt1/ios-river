#include "PILBundle.h"

#include <CommonCrypto/CommonDigest.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static size_t load(const char *root, const char *filename, uint8_t **data)
{
    char path[4096];
    int n = snprintf(path, sizeof(path), "%s/%s", root, filename);
    assert(n > 0 && (size_t)n < sizeof(path));
    FILE *source = fopen(path, "rb");
    assert(source && fseek(source, 0, SEEK_END) == 0);
    long length = ftell(source);
    assert(length > 0 && length < 1024 * 1024 && fseek(source, 0, SEEK_SET) == 0);
    *data = malloc((size_t)length);
    assert(*data && fread(*data, 1, (size_t)length, source) == (size_t)length && !fclose(source));
    return (size_t)length;
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    static const char *names[] = {"venus.mdt", "venus.b02", "venus.b03", "venus.b04"};
    struct RiverVenusPILInput inputs[RiverVenusPILBundleFiles];
    uint8_t *sources[RiverVenusPILBundleFiles];
    for (unsigned i = 0; i < RiverVenusPILBundleFiles; i++) {
        inputs[i].length = load(argv[1], names[i], &sources[i]);
        inputs[i].bytes = sources[i];
    }
    uint8_t *output = malloc(RiverVenusPILImageBytes);
    assert(output);
    memset(output, 0x61, RiverVenusPILImageBytes);
    for (unsigned i = 0; i < RiverVenusPILBundleFiles; i++) {
        unsigned position = (unsigned)inputs[i].length / 2;
        sources[i][position] ^= 1;
        assert(!RiverVenusPackPILImage(inputs, output, RiverVenusPILImageBytes));
        assert(output[0] == 0x61 && output[0x4fffff] == 0x61);
        sources[i][position] ^= 1;
        inputs[i].length--;
        assert(!RiverVenusPackPILImage(inputs, output, RiverVenusPILImageBytes));
        inputs[i].length++;
    }
    inputs[1].bytes = output + 8;
    assert(!RiverVenusPackPILImage(inputs, output, RiverVenusPILImageBytes));
    inputs[1].bytes = sources[1];
    assert(RiverVenusPackPILImage(inputs, output, RiverVenusPILImageBytes));
    assert(!memcmp(output, sources[1], inputs[1].length));
    assert(!memcmp(output + 0x100000, sources[2], inputs[2].length));
    assert(!memcmp(output + 0x4ff000, sources[3], inputs[3].length));
    uint8_t hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(output, RiverVenusPILImageBytes, hash);
    static const uint8_t expected[] = {
        0x16,0x11,0xd5,0xf0,0xe8,0x99,0x09,0x89,0xda,0xce,0x9c,0x04,0xec,0x45,0xe2,0x48,
        0xaa,0x0b,0x0c,0x20,0x75,0x31,0xfa,0xf1,0x86,0x7a,0x76,0x7e,0x3e,0x91,0xfe,0x23,
    };
    assert(!memcmp(hash, expected, sizeof(hash)));
    for (unsigned i = 0; i < RiverVenusPILBundleFiles; i++) {
        free(sources[i]);
    }
    free(output);
    puts("The exact MDT and all three split digests matched. The fixed relocated reference has the expected SHA-256.");
}
