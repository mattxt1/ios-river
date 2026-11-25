#ifndef RIVER_VENUS_MEMORY_STAGE_XNU_H
#define RIVER_VENUS_MEMORY_STAGE_XNU_H

/* Include beside the existing River PIL code. No dispatch or sysctl is
 * installed by this header. */
enum {
    RI_VENUS_STAGE_PAGE = 0x4000,
    RI_VENUS_STAGE_BYTES = 0x500000,
    RI_VENUS_STAGE_MDT_BYTES = 6812,
};
#define RI_VENUS_STAGE_BASE UINT64_C(0x80000000)

enum ri_venus_stage_operation {
    RI_VENUS_STAGE_MDT, RI_VENUS_STAGE_IMAGE, RI_VENUS_STAGE_CLEAR,
};

struct ri_venus_stage_owner {
    bool (*access_held)(void *context, enum ri_venus_stage_operation operation);
    void *context;
};

static inline bool
ri_venus_stage_file_matches(enum ri_venus_stage_operation op, const void *data, size_t bytes)
{
    static const uint8_t mdt_sha[32] = {
        0x9a,0x9d,0xe4,0x5a,0x0d,0xbb,0x7f,0x20,0x2a,0x7c,0xa4,0x72,0x38,0xe8,0xf7,0xce,
        0x08,0x8e,0x24,0xbf,0xa1,0x8d,0x32,0xa8,0x95,0x39,0xfd,0x91,0x44,0xe4,0x94,0x4d,
    };
    static const uint8_t image_sha[32] = {
        0x16,0x11,0xd5,0xf0,0xe8,0x99,0x09,0x89,0xda,0xce,0x9c,0x04,0xec,0x45,0xe2,0x48,
        0xaa,0x0b,0x0c,0x20,0x75,0x31,0xfa,0xf1,0x86,0x7a,0x76,0x7e,0x3e,0x91,0xfe,0x23,
    };
    if (op == RI_VENUS_STAGE_CLEAR) {
        return !data && !bytes;
    }
    if (!data || (op == RI_VENUS_STAGE_MDT ? bytes != RI_VENUS_STAGE_MDT_BYTES : bytes != RI_VENUS_STAGE_BYTES)) {
        return false;
    }
    SHA256_CTX ctx;
    uint8_t hash[32];
    SHA256_Init(&ctx);
    SHA256_Update(&ctx, data, bytes);
    SHA256_Final(hash, &ctx);
    return memcmp(hash, op == RI_VENUS_STAGE_MDT ? mdt_sha : image_sha, sizeof(hash)) == 0;
}

/* The caller owns an immutable private input, this transaction's unique PAS9
 * session and proven XPU access for the current phase. After a partial write
 * this returns false and the caller quarantines the range. It must not retry,
 * clear or release unless its independent lifecycle proves those actions. */
static inline bool
ri_venus_stage_window(const struct ri_venus_stage_owner *owner, enum ri_venus_stage_operation op,
    const uint8_t *data, size_t bytes)
{
    if ((unsigned)op > RI_VENUS_STAGE_CLEAR || !owner || !owner->access_held ||
        !owner->access_held(owner->context, op) || PAGE_SIZE != RI_VENUS_STAGE_PAGE ||
        !ri_venus_stage_file_matches(op, data, bytes)) {
        return false;
    }
    unsigned extent = op == RI_VENUS_STAGE_MDT ? RI_VENUS_STAGE_PAGE : RI_VENUS_STAGE_BYTES;
    /* These checks require the explicit XNU RAM exclusion. The owner
     * separately proves secure access. */
    for (unsigned offset = 0; offset < extent; offset += RI_VENUS_STAGE_PAGE) {
        ppnum_t page = (ppnum_t)((RI_VENUS_STAGE_BASE + offset) / RI_VENUS_STAGE_PAGE);
        if (pmap_valid_page(page) || !pmap_is_bad_ram(page)) {
            return false;
        }
    }
    for (unsigned offset = 0; offset < extent; offset += RI_VENUS_STAGE_PAGE) {
        if (!owner->access_held(owner->context, op)) {
            return false;
        }
        vm_offset_t map = ml_io_map_unmappable(RI_VENUS_STAGE_BASE + offset,
            RI_VENUS_STAGE_PAGE, VM_WIMG_WCOMB);
        if (!map) {
            return false;
        }
        volatile uint32_t *dest = (volatile uint32_t *)map;
        for (unsigned word = 0; word < RI_VENUS_STAGE_PAGE / sizeof(uint32_t); word++) {
            uint32_t value = 0;
            size_t src = offset + word * sizeof(value);
            if (data && src < bytes) {
                memcpy(&value, data + src, sizeof(value));
            }
            dest[word] = value;
        }
        __asm__ volatile("dsb sy" ::: "memory");
        ml_io_unmap(map, RI_VENUS_STAGE_PAGE);
    }
    return true;
}

#endif
