/* The explicit Venus test can retain a board-normal CX floor and XO vote
 * for this temporary boot. It does not replace the shared voltage level. */
static unsigned ri_venus_floor_attempts, ri_venus_floor_acks;
static int ri_venus_floor_last_reply;

static bool ri_venus_floor_ready(void)
{
    lck_mtx_assert(&ri_adsp_lock, LCK_MTX_ASSERT_OWNED);
    return (ri_adsp_start.vote_attempts == 0xf && ri_adsp_start.vote_acks == 0xf) ||
        (ri_venus_floor_attempts == 0xf && ri_venus_floor_acks == 0xf);
}

static void ri_venus_floor_acquire(void)
{
    lck_mtx_assert(&ri_adsp_lock, LCK_MTX_ASSERT_OWNED);
    if (ri_venus_floor_ready() || ri_venus_floor_attempts || !river_smd_smem) {
        return;
    }
    vm_offset_t aux = ml_io_map_unmappable(0x60000, 0x8000, VM_WIMG_IO);
    vm_offset_t ipc = ml_io_map_unmappable(0x0b010000, 0x4000, VM_WIMG_IO);
    if (aux && ipc) {
        lck_mtx_lock(&ri_rpm_lock);
        if (ri_rpm_channel.ready && ri_rpm_layout(river_smd_smem)) {
            /* pm8953_s2_floor_level: both contexts, stock TURBO ceiling.
             * QCOM rpm-smd-regulator FLOOR_LEVEL key is the three-byte vfl. */
            const struct ri_rpm_kv floor = {0x006c6676, 384};
            const struct ri_rpm_kv xo = {0x62616e45, 1};
            for (unsigned i = 0; i < 4; i++) {
                bool clock = i >= 2;
                uint32_t id = 0;
                ri_venus_floor_attempts |= 1U << i;
                int result = ri_rpm_request_locked(aux, ipc + 0x1008, false, i & 1,
                    clock ? 0x306b6c63 : 0x61706d73, clock ? 0 : 2, clock ? &xo : &floor, 1, &id);
                ri_venus_floor_last_reply = result;
                if (result != RI_RPM_REPLY_ACK || !id) {
                    break;
                }
                ri_venus_floor_acks |= 1U << i;
            }
        }
        lck_mtx_unlock(&ri_rpm_lock);
    }
    if (aux) {
        ml_io_unmap(aux, 0x8000);
    }
    if (ipc) {
        ml_io_unmap(ipc, 0x4000);
    }
}
