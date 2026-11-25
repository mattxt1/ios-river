/* Read only the exact one-boot factory comparison record. The stock
 * River DTBOs all describe the same reserved pmsg zone. Never export
 * other pstore data or write persistent RAM. */
#ifndef RIVER_FACTORY_PMSG_HOST
#include <kern/kalloc.h>
extern boolean_t pmap_valid_page(ppnum_t page);
#endif

static int
ri_factory_pmsg_sysctl SYSCTL_HANDLER_ARGS
{
    if (req->newptr || !kauth_cred_issuser(kauth_cred_get())) {
        return EPERM;
    }
    if (!req->oldptr || req->oldlen < 8192) {
        return EINVAL;
    }
    const vm_offset_t base = 0xef060000;
    const unsigned mapping_bytes = 0x4000;
    if (pmap_valid_page((ppnum_t)(base / PAGE_SIZE))) {
        return ENOTSUP;
    }
    vm_offset_t page = ml_io_map_unmappable(base, mapping_bytes, VM_WIMG_IO);
    if (!page) {
        return ENXIO;
    }
    int error = ENODATA;
    const char first[] = "RIVER-PMSG-CHARGE-V1-47e399c277\n";
    const char last[] = "END-PMSG-47e399c277\n";
    uint32_t length = ri_rd(page, 8);
    if (ri_rd(page, 0) == 0x43474244 && ri_rd(page, 4) == length &&
        length > sizeof(first) + sizeof(last) && length < 8192) {
        const volatile unsigned char *data = (const volatile unsigned char *)(page + 12);
        bool expected = true;
        for (unsigned i = 0; i < sizeof(first) - 1; i++) {
            expected &= data[i] == (unsigned char)first[i];
        }
        for (unsigned i = 0; i < sizeof(last) - 1; i++) {
            expected &= data[length - sizeof(last) + 1 + i] == (unsigned char)last[i];
        }
        if (expected) {
            char *record = kalloc_data(length + 1, Z_WAITOK);
            if (record) {
                for (unsigned i = 0; i < length; i++) {
                    unsigned char byte = data[i];
                    if (byte != '\n' && (byte < 32 || byte > 126)) {
                        expected = false;
                    }
                    record[i] = (char)byte;
                }
                record[length] = 0;
                if (expected && !memcmp(record, first, sizeof(first) - 1) &&
                    !memcmp(record + length - sizeof(last) + 1, last, sizeof(last) - 1) &&
                    ri_rd(page, 0) == 0x43474244 && ri_rd(page, 4) == length && ri_rd(page, 8) == length) {
                    error = SYSCTL_OUT(req, record, length + 1);
                }
                kfree_data(record, length + 1);
            } else {
                error = ENOMEM;
            }
        }
    }
    ml_io_unmap(page, mapping_bytes);
    return error;
}

SYSCTL_PROC(_debug, OID_AUTO, river_factory_charge_report, CTLTYPE_STRING | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, ri_factory_pmsg_sysctl, "A", "Read the one marked factory charger report from reserved RAM");
