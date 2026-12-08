#include "overlay.h"
#include "rpn.h"
#include "rpnmem.h"

/* Lay the overlay over a 13-byte wire buffer (segment map: DECOMP 7.3). */
static void apply(volatile u8 *w)
{
    volatile struct rpn_state *st = RPN_ST;
    for (int k = 0; k < 10; k++) /* wire[11] = leftmost digit ... wire[2] = rightmost */
        w[11 - k] = st->ov_glyph[k];
    u8 m = st->ov_seps; /* sep 1-2: wire[12] bits 6-7; sep 3-7: wire[0] bits 0-4 */
    w[0] = (u8)((w[0] & ~0x1F) | ((m >> 2) & 0x1F));
    w[12] = (u8)((w[12] & 0x3F) | ((m & 1) ? 0x40 : 0) | ((m & 2) ? 0x80 : 0));
}

int ov_active(void)
{
    volatile struct rpn_state *st = RPN_ST;
    return st->magic == RPN_MAGIC && st->ov_active;
}

void ov_set(const u8 glyph[10], u8 sepmask, u8 kind)
{
    volatile struct rpn_state *st = RPN_ST;
    for (int k = 0; k < 10; k++)
        st->ov_glyph[k] = glyph[k];
    st->ov_seps = sepmask;
    st->ov_kind = kind;
    st->ov_fifo_w = FW_CALC_FIFO_W;
    st->ov_active = 1;
}

void ov_send_now(void)
{
    apply(FW_WIRE);
    fw_disp_send(0, (u8 *)FW_WIRE + 12, 13);
}

void ov_clear(void)
{
    RPN_ST->ov_active = 0;
    FW_DISP_DIRTY = 1; /* repaint the calculator */
}

void rpn_disp_send(int start, u8 *last, int n)
{
    volatile struct rpn_state *st = RPN_ST;
    if (st->magic == RPN_MAGIC) {
        if (FW_KBD_MODE != FW_MODE_CAL) {
            st->ov_active = 0; /* PC mode: never overlay */
            st->menu_open = 0;
        } else if (st->rpn_on) {
            if (!st->ov_active)
                rpn_render(); /* e.g. just switched back to CAL mode */
            apply(last - 12);
        } else if (st->ov_active) {
            if (FW_CALC_FIFO_W != st->ov_fifo_w) {
                st->ov_active = 0; /* calculator key: let the stock calculator show */
                st->menu_open = 0;
            } else {
                apply(last - 12);
            }
        }
    }
    fw_disp_send(start, last, n);
}
