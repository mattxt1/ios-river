/* Exercise the actual transport against synthetic SMEM and socket buffers. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <termios.h>

typedef uintptr_t vm_offset_t;
typedef void *kern_ctl_ref;
typedef int errno_t;
typedef int thread_t, wait_result_t;
typedef void *vnode_t, *proc_t, *kauth_cred_t;
typedef struct {
    const uint8_t *bytes;
    size_t length;
    unsigned frees;
} *mbuf_t;
struct sockaddr_ctl { uint32_t sc_unit; };
struct kern_ctl_reg {
    char ctl_name[96];
    unsigned ctl_flags, ctl_sendsize, ctl_recvsize;
    errno_t (*ctl_connect)(kern_ctl_ref, struct sockaddr_ctl *, void **);
    errno_t (*ctl_disconnect)(kern_ctl_ref, uint32_t, void *);
    errno_t (*ctl_send)(kern_ctl_ref, uint32_t, void *, mbuf_t, int);
    errno_t (*ctl_getopt)(kern_ctl_ref, uint32_t, void *, int, void *, size_t *);
    errno_t (*ctl_setopt)(kern_ctl_ref, uint32_t, void *, int, void *, size_t);
};

#define LCK_GRP_DECLARE(a, b) int a __attribute__((unused))
#define LCK_MTX_DECLARE(a, b) int a
#define THREAD_NULL 0
#define KERN_SUCCESS 0
#define CTL_FLAG_REG_SOCK_STREAM 4
#define NULLVP NULL
#define VNODE_LOOKUP_NOFOLLOW 0
#define SYSCTL_INT(...) typedef int fixture_sysctl_declaration
#define os_atomic_store(where, value, order) (*(where) = (value))
#define os_atomic_load(where, order) (*(where))
#define MIN(a, b) ((a) < (b) ? (a) : (b))

static uint8_t memory[0x10000];
static uint32_t doorbell;
static const vm_offset_t smem = (vm_offset_t)memory;
enum { cmd = 0x100, acl = 0x140, cmd_fifo = 0x1000, acl_fifo = 0x5000 };

static uint32_t ri_rd(vm_offset_t base, uint32_t off) {
    uint32_t value;
    memcpy(&value, (const void *)(base + off), sizeof(value));
    return value;
}
static void ri_wr(vm_offset_t base, uint32_t off, uint32_t value) {
    memcpy((void *)(base + off), &value, sizeof(value));
}
static uint32_t river_smd_word(vm_offset_t base, unsigned fifo, unsigned tail) {
    uint32_t value = 0;
    for (unsigned i = 0; i < 4; i++)
        value |= (uint32_t)*(uint8_t *)(base + fifo + ((tail + i) & 8191)) << (8 * i);
    return value;
}
static void lck_mtx_lock(int *lock) { assert(!*lock); *lock = 1; }
static void lck_mtx_unlock(int *lock) { assert(*lock); *lock = 0; }

static unsigned mode = 2, simulated_uid, stalled_channel, wait_count;
static unsigned peer_close_pause, stall_min_local_state;
static bool model_reopen, keep_peer_cursors;
static bool PE_parse_boot_argn(const char *name, void *value, unsigned size) {
    assert(!strcmp(name, "rivbt") && size == sizeof(mode));
    *(uint32_t *)value = mode;
    return true;
}
static kauth_cred_t kauth_cred_get(void) { return NULL; }
static uid_t kauth_cred_getuid(kauth_cred_t unused) { return simulated_uid; }
static int stock_binary, other_binary, native_binary;
static vnode_t simulated_executable;
static proc_t current_proc(void) { return NULL; }
static int proc_pid(proc_t unused) { return 42; }
static uint64_t proc_uniqueid(proc_t process) { return process ? 101 : 100; }
static vnode_t proc_getexecutablevnode(proc_t unused) { return simulated_executable; }
static void *vfs_context_kernel(void) { return NULL; }
static int vnode_lookup(const char *path, int flags, vnode_t *binary, void *context) {
    *binary = !strcmp(path, "/usr/sbin/bluetoothd") ? &stock_binary :
        !strcmp(path, "/usr/local/bin/river-bluetooth-native") ? &native_binary : NULL;
    return *binary ? 0 : ENOENT;
}
static void vnode_put(vnode_t unused) {}

static size_t mbuf_pkthdr_len(mbuf_t data) { return data->length; }
static int mbuf_copydata(mbuf_t data, size_t offset, size_t size, void *output) {
    assert(offset <= data->length && size <= data->length - offset);
    memcpy(output, data->bytes + offset, size);
    return 0;
}
static void mbuf_freem(mbuf_t data) { data->frees++; }
static unsigned registrations;
static int ctl_register(struct kern_ctl_reg *entry, kern_ctl_ref *ref) {
    assert(!strcmp(entry->ctl_name, "com.apple.uart.bluetooth"));
    assert(entry->ctl_flags == CTL_FLAG_REG_SOCK_STREAM);
    *ref = &registrations;
    registrations++;
    return 0;
}
static int ctl_deregister(kern_ctl_ref ref) { assert(ref == &registrations); return 0; }
static int kernel_thread_start(void (*start)(void *, wait_result_t), void *arg, thread_t *thread) {
    *thread = 1;
    return 0;
}
static void thread_deallocate(thread_t thread) { assert(thread == 1); }

static uint8_t delivered[4101];
static unsigned delivered_count;
static int socket_error;
static int ctl_enqueuedata(kern_ctl_ref ref, uint32_t unit, void *data, size_t length, unsigned flags) {
    assert(ref == &registrations && unit != 0 && flags == 0);
    assert(length <= sizeof(delivered));
    if (socket_error) return socket_error;
    memcpy(delivered, data, length);
    delivered_count = (unsigned)length;
    return 0;
}

/* Use the same item and ring sizes as the controller probe. */
enum { RIVER_BT_FIFO_HALF = 8192, RIVER_BT_FIFO_MASK = 8191, RIVER_BT_SMD_HEADER = 20 };
struct river_bt_smd_item { uint32_t offset, size; };
static bool river_bt_lookup(vm_offset_t base, struct river_bt_smd_item *items) {
    const unsigned offsets[] = { 0x200, cmd, cmd_fifo, acl, acl_fifo };
    assert(base == smem);
    for (unsigned i = 0; i < 5; i++) items[i].offset = offsets[i];
    return true;
}
static bool river_bt_named_channel(vm_offset_t base, uint32_t table, unsigned channel, const char *name) {
    return (channel == 7 && !strcmp(name, "APPS_RIVA_BT_CMD")) ||
        (channel == 8 && !strcmp(name, "APPS_RIVA_BT_ACL"));
}
static void river_bt_state(vm_offset_t base, vm_offset_t bell, uint32_t info, uint32_t state) {
    ri_wr(base, info, state);
    ri_wr(bell, 0, 1u << 17);
}
static void ri_wait(unsigned ms) {
    assert(ms == 5);
    wait_count++;
    if (peer_close_pause) {
        if (--peer_close_pause) return;
        for (unsigned info = cmd; info <= acl; info += acl - cmd) {
            /* Match River 0361: the remote stops at CLOSING with the prior
             * cursors until a new locally owned OPENING transition. */
            assert(ri_rd(smem, info) == 0);
            ri_wr(smem, info + 20, 4);
            ri_wr(smem, info + 28, 0x01010101);
        }
        return;
    }
    if (model_reopen) {
        for (unsigned info = cmd; info <= acl; info += acl - cmd) {
            if (ri_rd(smem, info) != 1 || stalled_channel == info) continue;
            assert(!ri_rd(smem, info + 16) && !ri_rd(smem, info + 32));
            assert(ri_rd(smem, info + 28) == 0x01000101);
            if (!keep_peer_cursors) {
                ri_wr(smem, info + 12, 0);
                ri_wr(smem, info + 36, 0);
            }
            ri_wr(smem, info + 20, 2);
        }
        return;
    }
    for (unsigned info = cmd; info <= acl; info += acl - cmd) {
        uint32_t local = ri_rd(smem, info);
        if (stalled_channel != info || local < stall_min_local_state)
            ri_wr(smem, info + 20, local);
    }
}
static unsigned publications;
bool RiverBluetoothPublish(void) {
    publications++;
    return true;
}
#include "river_bt_stream.h"

static uint8_t published_address[6];
static unsigned address_publications;
static bool fail_address_publication;
bool RiverBluetoothSetAddress(const uint8_t *address) {
    assert(!river_bt.opened && !river_bt_native_ready);
    assert(!ri_rd(smem, cmd) && !ri_rd(smem, acl));
    address_publications++;
    if (fail_address_publication) return false;
    memcpy(published_address, address, sizeof(published_address));
    return true;
}

static int send_bytes(uint32_t unit, const uint8_t *data, size_t length) {
    __typeof__(*(mbuf_t)0) m = { .bytes = data, .length = length };
    int result = river_bt_send(river_bt.control, unit, &river_bt, &m, 0);
    assert(m.frees == 1);
    return result;
}

static void stage_rx(unsigned info, unsigned fifo, unsigned tail, const uint8_t *payload, unsigned length) {
    ri_wr(smem, info + 32, tail);
    for (unsigned i = 0; i < length + 20; i++) {
        memory[fifo + 8192 + ((tail + i) & 8191)] =
            i < 4 ? (uint8_t)(length >> (8 * i)) : i < 20 ? 0 : payload[i - 20];
    }
    ri_wr(smem, info + 36, (tail + 20 + length) & 8191);
}

int main(void) {
    mode = 1;
    river_bt_register_stream(smem, (vm_offset_t)&doorbell);
    assert(registrations == 0);
    mode = 2;
    river_bt_register_stream(smem, (vm_offset_t)&doorbell);
    assert(registrations == 1 && river_bt.available);
    ri_wr(smem, cmd + 12, 8190);
    ri_wr(smem, cmd + 16, 8190);

    struct sockaddr_ctl owner = { .sc_unit = 11 }, competitor = { .sc_unit = 12 };
    void *owner_context = NULL, *competitor_context = NULL;
    simulated_uid = 501;
    simulated_executable = &other_binary;
    assert(river_bt_connect(river_bt.control, &owner, &owner_context) == EPERM);
    simulated_executable = &stock_binary;
    assert(river_bt_connect(river_bt.control, &owner, &owner_context) == 0 && river_bt.opened);
    assert(river_bt_connect(river_bt.control, &competitor, &competitor_context) == EBUSY);
    river_bt_disconnect(river_bt.control, competitor.sc_unit, competitor_context);
    assert(river_bt.opened && river_bt.unit == owner.sc_unit);

    struct termios term = { .c_ospeed = 3000000 }, roundtrip;
    size_t length = sizeof(roundtrip);
    assert(river_bt_setopt(river_bt.control, owner.sc_unit, owner_context, (int)TIOCSETA, &term, sizeof(term)) == 0);
    assert(river_bt_getopt(river_bt.control, owner.sc_unit, owner_context, (int)TIOCGETA, &roundtrip, &length) == 0);
    assert(length == sizeof(term) && roundtrip.c_ospeed == term.c_ospeed);

    /* Fragmentation and wrap in both the stream queue and SMD command FIFO. */
    river_bt.tx.head = RIVER_H4_QUEUE - 1;
    const uint8_t version[] = {1, 0x01, 0x10, 0};
    assert(send_bytes(owner.sc_unit, version, 1) == 0);
    assert(river_bt_transfer_tx() && river_bt.tx.count == 1 && !river_bt.sent[0]);
    assert(send_bytes(owner.sc_unit, version + 1, 3) == 0);
    assert(river_bt_transfer_tx() && !river_bt.tx.count && river_bt.sent[0] == 1);
    assert(river_smd_word(smem, cmd_fifo, 8190) == 3);
    assert((river_smd_word(smem, cmd_fifo, 18) & 0xffffff) == 0x1001);
    assert(ri_rd(smem, cmd + 16) == 21);
    ri_wr(smem, cmd + 12, 21);

    /* ACL still queues when its ring is full. No data spill to BT_CMD. */
    const uint8_t tx_acl[] = {2, 0x01, 0x20, 2, 0, 0x23, 0x45};
    ri_wr(smem, acl + 12, 8);
    ri_wr(smem, acl + 16, 0);
    assert(send_bytes(owner.sc_unit, tx_acl, sizeof(tx_acl)) == 0);
    assert(river_bt_transfer_tx() && river_bt.tx.count == sizeof(tx_acl) && !river_bt.sent[1]);
    ri_wr(smem, acl + 12, 0);
    assert(river_bt_transfer_tx() && !river_bt.tx.count && river_bt.sent[1] == 1);
    assert(river_smd_word(smem, acl_fifo, 0) == 6 && ri_rd(smem, cmd + 16) == 21);
    assert(memory[acl_fifo + 20] == 1 && memory[acl_fifo + 25] == 0x45);
    ri_wr(smem, acl + 12, ri_rd(smem, acl + 16));
    assert(send_bytes(owner.sc_unit, tx_acl, RIVER_H4_QUEUE + 1) == ENOBUFS);

    /* SMD RX re-adds the H4 type. Full socket and partial packet retain the
     * peer's tail without losing bytes or delivering duplicates. */
    const uint8_t event[] = {0x0e, 4, 1, 1, 0x10, 0};
    stage_rx(cmd, cmd_fifo, 8177, event, sizeof(event));
    ri_wr(smem, cmd + 36, 7);
    assert(river_bt_transfer_rx(0) && ri_rd(smem, cmd + 32) == 8177 && !delivered_count);
    ri_wr(smem, cmd + 36, 11);
    socket_error = ENOBUFS;
    assert(river_bt_transfer_rx(0) && ri_rd(smem, cmd + 32) == 8177 && !delivered_count);
    socket_error = 0;
    assert(river_bt_transfer_rx(0) && ri_rd(smem, cmd + 32) == 11 && river_bt.received[0] == 1);
    assert(delivered[0] == 4 && delivered_count == sizeof(event) + 1 && !memcmp(delivered + 1, event, sizeof(event)));
    assert(river_bt_transfer_rx(0) && river_bt.received[0] == 1);

    stage_rx(acl, acl_fifo, 8180, tx_acl + 1, sizeof(tx_acl) - 1);
    assert(river_bt_transfer_rx(1) && river_bt.received[1] == 1);
    assert(delivered_count == sizeof(tx_acl) && !memcmp(delivered, tx_acl, sizeof(tx_acl)));

    /* Invalid H4 frames fail without moving a modem cursor. */
    const uint8_t bad_command[] = {3};
    assert(send_bytes(owner.sc_unit, bad_command, 1) == 0 && !river_bt_transfer_tx());
    assert(ri_rd(smem, cmd + 16) == 21);
    unsigned acl_rx_head = ri_rd(smem, acl + 36);
    unsigned acl_tx_tail = ri_rd(smem, acl + 12);
    river_bt_disconnect(river_bt.control, owner.sc_unit, owner_context);
    assert(!ri_rd(smem, cmd) && !ri_rd(smem, acl) && !river_bt.unit);
    assert(ri_rd(smem, cmd + 16) == 21 && ri_rd(smem, cmd + 32) == 11);
    assert(ri_rd(smem, acl + 16) == acl_tx_tail && ri_rd(smem, acl + 32) == acl_rx_head);
    assert(ri_rd(smem, cmd + 12) == 21 && ri_rd(smem, cmd + 36) == 11);
    assert(ri_rd(smem, acl + 12) == acl_tx_tail && ri_rd(smem, acl + 36) == acl_rx_head);
    assert(ri_rd(smem, cmd + 20) == 2 && ri_rd(smem, acl + 20) == 2);
    assert(send_bytes(owner.sc_unit, tx_acl, sizeof(tx_acl)) == ENOTCONN);

    /* The peer leaves OPENED after four polls, acknowledges the old close
     * with CLOSING, then opens only after the host publishes OPENING. */
    model_reopen = true;
    peer_close_pause = 4;
    wait_count = 0;
    assert(river_bt_connect(river_bt.control, &competitor, &competitor_context) == 0);
    assert(river_bt.opened && wait_count == 5);
    assert(ri_rd(smem, cmd) == 2 && ri_rd(smem, acl) == 2);
    river_bt_disconnect(river_bt.control, competitor.sc_unit, competitor_context);

    /* Stale peer OPENED cannot acknowledge a new open. */
    wait_count = 0;
    doorbell = 0;
    assert(river_bt_connect(river_bt.control, &owner, &owner_context) == EIO);
    assert(wait_count == 80 && !doorbell && !river_bt.opened);
    river_bt_disconnect(river_bt.control, owner.sc_unit, owner_context);

    /* Corrupted peer cursor fails without touching either local endpoint. */
    ri_wr(smem, acl + 20, 4);
    ri_wr(smem, acl + 36, RIVER_BT_FIFO_HALF);
    wait_count = 0;
    assert(river_bt_connect(river_bt.control, &owner, &owner_context) == EIO);
    assert(!wait_count && !doorbell && !ri_rd(smem, cmd) && !ri_rd(smem, acl));
    river_bt_disconnect(river_bt.control, owner.sc_unit, owner_context);
    ri_wr(smem, acl + 36, 0);

    /* Reopen waits for both matching peer generations and cursor resets.
     * A peer that stalls or returns OPENED with stale cursors is rejected. */
    for (unsigned scenario = 0; scenario < 2; scenario++) {
        ri_wr(smem, cmd + 20, 4);
        ri_wr(smem, acl + 20, 4);
        ri_wr(smem, cmd + 28, 0x01010101);
        ri_wr(smem, acl + 28, 0x01010101);
        ri_wr(smem, cmd + 12, 69);
        ri_wr(smem, cmd + 36, 99);
        stalled_channel = scenario == 0 ? acl : 0;
        keep_peer_cursors = scenario == 1;
        wait_count = 0;
        assert(river_bt_connect(river_bt.control, &owner, &owner_context) == EIO);
        assert(wait_count == 80 && !river_bt.opened && !ri_rd(smem, cmd) && !ri_rd(smem, acl));
        if (keep_peer_cursors) assert(ri_rd(smem, cmd + 12) == 69 && ri_rd(smem, cmd + 36) == 99);
        river_bt_disconnect(river_bt.control, owner.sc_unit, owner_context);
        assert(!river_bt.unit);
    }
    model_reopen = false;
    stalled_channel = acl;
    ri_wr(smem, cmd + 12, 0);
    ri_wr(smem, cmd + 36, 0);

    /* The proven cold-open handshake still fails closed in either phase. */
    for (unsigned phase = 1; phase <= 2; phase++) {
        river_bt.reopen = false;
        ri_wr(smem, cmd + 20, 0);
        ri_wr(smem, acl + 20, 0);
        stall_min_local_state = phase;
        wait_count = 0;
        assert(river_bt_connect(river_bt.control, &owner, &owner_context) == EIO);
        assert(wait_count == 79 + phase && !river_bt.opened);
        assert(!ri_rd(smem, cmd) && !ri_rd(smem, acl));
        assert(!ri_rd(smem, cmd + 16) && !ri_rd(smem, cmd + 32));
        assert(!ri_rd(smem, acl + 16) && !ri_rd(smem, acl + 32));
        river_bt_disconnect(river_bt.control, owner.sc_unit, owner_context);
        assert(!river_bt.unit);
    }
    /* Native mode must report actual Pronto identity, never a mode flag. */
    memset(memory, 0, sizeof(memory));
    memset(&river_bt, 0, sizeof(river_bt));
    mode = 3;
    model_reopen = false;
    stalled_channel = 0;
    socket_error = 0;
    river_bt_register_stream(smem, (vm_offset_t)&doorbell);
    assert(registrations == 2 && publications == 1 && !river_bt_native_ready);
    simulated_executable = &native_binary;
    assert(river_bt_connect(river_bt.control, &owner, &owner_context) == 0);
    const uint8_t identity[] = {0x0e, 12, 1, 0x01, 0x10, 0, 9, 0, 0, 9, 0x1d, 0, 0xd3, 7};
    stage_rx(cmd, cmd_fifo, 0, identity, sizeof(identity));
    assert(river_bt_transfer_rx(0) && !river_bt_native_ready);
    uint8_t address[] = {0x0e, 10, 1, 0x09, 0x10, 0, 0, 0, 0, 0, 0, 0};
    unsigned tail = ri_rd(smem, cmd + 32);
    stage_rx(cmd, cmd_fifo, tail, address, sizeof(address));
    assert(river_bt_transfer_rx(0) && !river_bt_native_ready);
    address[6] = 0x10;
    address[11] = 0x34;
    tail = ri_rd(smem, cmd + 32);
    stage_rx(cmd, cmd_fifo, tail, address, sizeof(address));
    socket_error = ENOBUFS;
    assert(river_bt_transfer_rx(0) && river_bt.identity_tests == 1);
    assert(ri_rd(smem, cmd + 32) == tail && !address_publications);
    socket_error = 0;
    assert(river_bt_transfer_rx(0) && river_bt.identity_tests == 3);
    assert(!river_bt_native_ready && !address_publications);

    /* The unsupported vendor reply preserves backpressure and never
     * writes the Qualcomm command FIFO. */
    const uint8_t vendor[] = {1, 0x18, 0xfc, 0};
    assert(send_bytes(owner.sc_unit, vendor, sizeof(vendor)) == 0);
    socket_error = ENOBUFS;
    assert(river_bt_transfer_tx() && river_bt.tx.count == sizeof(vendor));
    assert(!ri_rd(smem, cmd + 16));
    socket_error = 0;
    assert(river_bt_transfer_tx() && !river_bt.tx.count && !ri_rd(smem, cmd + 16));
    const uint8_t unsupported[] = {4, 0x0e, 4, 1, 0x18, 0xfc, 1};
    assert(delivered_count == sizeof(unsupported) && !memcmp(delivered, unsupported, sizeof(unsupported)));
    river_bt_disconnect(river_bt.control, owner.sc_unit, owner_context);
    const uint8_t registry_address[] = {0x34, 0, 0, 0, 0, 0x10};
    assert(!river_bt.opened && river_bt_native_ready && address_publications == 1);
    assert(!memcmp(registry_address, published_address, sizeof(registry_address)));

    model_reopen = true;
    keep_peer_cursors = false;
    peer_close_pause = 1;
    assert(river_bt_connect(river_bt.control, &owner, &owner_context) == 0);
    assert(!river_bt_native_ready);
    stage_rx(cmd, cmd_fifo, 0, identity, sizeof(identity));
    assert(river_bt_transfer_rx(0));
    stage_rx(cmd, cmd_fifo, ri_rd(smem, cmd + 32), address, sizeof(address));
    assert(river_bt_transfer_rx(0) && river_bt.identity_tests == 3);
    fail_address_publication = true;
    river_bt_disconnect(river_bt.control, owner.sc_unit, owner_context);
    assert(!river_bt.opened && !river_bt_native_ready && address_publications == 2);

    memset(memory, 0, sizeof(memory));
    memset(&river_bt, 0, sizeof(river_bt));
    mode = 4;
    model_reopen = false;
    river_bt_register_stream(smem, (vm_offset_t)&doorbell);
    assert(river_bt.native && river_bt.trace && !river_bt_trace_sessions);
    assert(river_bt_connect(river_bt.control, &owner, &owner_context) == 0);
    assert(!river_bt.trace_pid && !river_bt_trace_sessions);
    river_bt_disconnect(river_bt.control, owner.sc_unit, owner_context);

    simulated_executable = &stock_binary;
    model_reopen = true;
    peer_close_pause = 1;
    assert(river_bt_connect(river_bt.control, &owner, &owner_context) == 0);
    assert(river_bt.trace_pid == 42 && river_bt_trace_sessions == 1);
    const uint8_t reset[] = {1, 0x03, 0x0c, 0};
    assert(send_bytes(owner.sc_unit, reset, sizeof(reset)) == 0 && river_bt_transfer_tx());
    assert(send_bytes(owner.sc_unit, vendor, sizeof(vendor)) == 0 && river_bt_transfer_tx());
    const uint8_t complete[] = {0x0e, 4, 1, 0x03, 0x0c, 12};
    const uint8_t status[] = {0x0f, 4, 22, 1, 0x01, 0x04};
    const uint8_t private_event[] = {0xff, 2, 0xa9, 0xbc};
    stage_rx(cmd, cmd_fifo, 0, complete, sizeof(complete));
    socket_error = ENOBUFS;
    assert(river_bt_transfer_rx(0) && river_bt.trace_records == 2);
    socket_error = 0;
    assert(river_bt_transfer_rx(0));
    stage_rx(cmd, cmd_fifo, ri_rd(smem, cmd + 32), status, sizeof(status));
    assert(river_bt_transfer_rx(0));
    uint8_t capabilities[70] = {0x0e, 68, 1, 0x02, 0x10, 0};
    capabilities[6 + 17] = 0x91;
    capabilities[6 + 18] = 0x83;
    capabilities[6 + 19] = 0x42;
    stage_rx(cmd, cmd_fifo, ri_rd(smem, cmd + 32), capabilities, sizeof(capabilities));
    socket_error = ENOBUFS;
    assert(river_bt_transfer_rx(0) && river_bt.trace_records == 4);
    socket_error = 0;
    assert(river_bt_transfer_rx(0) && river_bt.trace_records == 5);
    assert(delivered_count == 71 && delivered[0] == 4);
    assert(!memcmp(delivered + 1, capabilities, sizeof(capabilities)));
    capabilities[5] = 1;
    stage_rx(cmd, cmd_fifo, ri_rd(smem, cmd + 32), capabilities, sizeof(capabilities));
    assert(river_bt_transfer_rx(0));
    const uint8_t short_capabilities[] = {0x0e, 4, 1, 0x02, 0x10, 0};
    stage_rx(cmd, cmd_fifo, ri_rd(smem, cmd + 32), short_capabilities, sizeof(short_capabilities));
    assert(river_bt_transfer_rx(0));
    for (unsigned i = 0; i < 65; i++) {
        stage_rx(cmd, cmd_fifo, ri_rd(smem, cmd + 32), private_event, sizeof(private_event));
        assert(river_bt_transfer_rx(0));
    }
    assert(river_bt.trace_records == 64 && river_bt.received[0] == 70);
    river_bt_disconnect(river_bt.control, owner.sc_unit, owner_context);
    river_bt_trace_exit(&other_binary, 1, 0, 0, 0);
    river_bt_trace_exit(current_proc(), 3, 0, 7, 0x123);
    puts("PASS River H4 transport, native identity, and bounded startup trace and exit correlation");
}
