#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uintptr_t vm_offset_t;
static uint32_t ri_rd(vm_offset_t base, uint32_t off) {
    uint32_t word;
    memcpy(&word, (const void *)(base + off), sizeof(word));
    return word;
}
static void ri_wr(vm_offset_t base, uint32_t off, uint32_t word) {
    memcpy((void *)(base + off), &word, sizeof(word));
}
static bool PE_parse_boot_argn(const char *name, void *value, unsigned size) {
    assert(strcmp(name, "rivbt") == 0 && size == 4);
    *(uint32_t *)value = 1;
    return true;
}
static void ri_wait(unsigned ms) { assert(ms == 10); }
static uint32_t river_smd_word(vm_offset_t base, unsigned fifo, unsigned off) {
    uint32_t word = 0;
    for (unsigned n = 0; n < 4; n++)
        word |= (uint32_t)*(uint8_t *)(base + fifo + ((off + n) & 8191)) << (8 * n);
    return word;
}
static void river_dxe_poll(void);
#include "river_bt_probe.h"
static uint8_t memory[0x100000];
static uint32_t bell;
static uint32_t info, fifo;
static vm_offset_t const smem = (vm_offset_t)memory;
static unsigned scenario;
static void river_dxe_poll(void) {
    uint32_t local = ri_rd(smem, info);
    uint32_t head = ri_rd(smem, info + 16);
    uint32_t tail = ri_rd(smem, info + 12);
    if (scenario == 1) return;
    ri_wr(smem, info + 20, local);
    if (local != 2 || head == tail || scenario == 2) return;
    assert(river_smd_word(smem, fifo, tail) == 3);
    assert(river_smd_word(smem, fifo, (tail + 20) & 8191) % (1 << 24) == 0x1001);
    ri_wr(smem, info + 12, head);
    uint8_t packet[] = {14,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0,
                        0x0e,12,1,1,0x10,0,7,0x34,0x12,7,0x1d,0,0x78,0x56};
    if (scenario == 3) packet[21] = 11;
    uint32_t pos = ri_rd(smem, info + 36);
    for (size_t i = 0; i < sizeof(packet); i++)
        memory[fifo + 8192 + ((pos + i) & 8191)] = packet[i];
    ri_wr(smem, info + 36, (pos + sizeof(packet)) & 8191);
}
static uint32_t item(uint32_t pos, unsigned id, unsigned size) {
    ri_wr(smem, pos, (id << 16) | 0xa5a5);
    ri_wr(smem, pos + 4, size);
    return pos + 16;
}
static void setup(void) {
    memset(memory, 0, sizeof(memory));
    bell = 0;
    unsigned table = sizeof(memory) - 0x1000, part = 0x5a000, size = 0x2c000;
    ri_wr(smem, table, 0x434f5424);
    ri_wr(smem, table + 4, 1);
    ri_wr(smem, table + 8, 1);
    ri_wr(smem, table + 32, part);
    ri_wr(smem, table + 36, size);
    ri_wr(smem, table + 44, 4u << 16);
    ri_wr(smem, part, 0x54525024);
    ri_wr(smem, part + 4, 4u << 16);
    ri_wr(smem, part + 8, size);
    unsigned alloc = item(part + 32, 13, 2048);
    info = item(alloc + 2048, 21, 40);
    fifo = item(info + 40, 345, 16384);
    unsigned acl = item(fifo + 16384, 22, 40);
    unsigned acl_fifo = item(acl + 40, 346, 16384);
    ri_wr(smem, part + 12, acl_fifo + 16384 - part);
    for (unsigned cid = 7; cid < 9; cid++) {
        unsigned at = alloc + cid * 32;
        strcpy((char *)memory + at, cid == 7 ? "APPS_RIVA_BT_CMD" : "APPS_RIVA_BT_ACL");
        ri_wr(smem, at + 20, cid);
        ri_wr(smem, at + 24, 0x206);
        ri_wr(smem, at + 28, 1);
    }
    ri_wr(smem, info + 12, 8190);
    ri_wr(smem, info + 16, 8190);
    ri_wr(smem, info + 32, 8180);
    ri_wr(smem, info + 36, 8180);
}
int main(void) {
    for (scenario = 0; scenario < 4; scenario++) {
        setup();
        river_bt_probe(smem, (vm_offset_t)&bell);
        assert(ri_rd(smem, info) == 0 && bell == (1u << 17));
        assert(ri_rd(smem, info + 16) == (scenario == 1 ? 8190 : 21));
        assert(ri_rd(smem, info + 32) == (scenario <= 0 || scenario == 3 ? 22 : 8180));
        assert(ri_rd(smem, fifo + 16384 + 16) == 0);
    }
    setup();
    ri_wr(smem, 0x5a000 + 12, UINT32_MAX);
    river_bt_probe(smem, (vm_offset_t)&bell);
    assert(!bell);
    puts("River BT host fixture passed");
}
