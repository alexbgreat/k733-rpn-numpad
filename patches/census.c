/*
 * Segment census: in CAL mode, a knob click plays a calibration sequence on
 * the display for a video recording, to map every wire-buffer bit to a
 * physical segment.
 *
 * Bit index i = byte*8 + bit, byte = offset in the 13-byte wire buffer
 * (wire[0] is the byte stock firmware loads from 0x846D3C; wire[2..12] are
 * the digit shadow 0x847034..). 13*8 = 104 bits.
 *
 * Sequence:
 *   SYNC  : all on 0.8 s, off 0.4 s, all on 0.8 s, off 0.8 s
 *   mod 3 : frames r = 0..2, lighting bits with i % 3 == r
 *   mod 5 : frames r = 0..4
 *   mod 7 : frames r = 0..6
 *   SYNC
 * Each frame is 0.5 s lit + 0.15 s dark; 0.6 s dark between groups.
 * A segment lights exactly once per group; (i%3, i%5, i%7) identifies i by CRT.
 *
 * In PC mode the click is handed to the stock handler unchanged.
 */
#include "fw.h"

#define NBYTES 13
#define NBITS (NBYTES * 8)

static void fill(u8 *b, u8 v)
{
    for (int i = 0; i < NBYTES; i++)
        b[i] = v;
}

static void hold(u8 *b, u32 ms)
{
    fw_disp_send(0, b + NBYTES - 1, NBYTES);
    fw_delay_us(ms * 1000u);
}

static void sync(u8 *b)
{
    fill(b, 0xFF); hold(b, 800);
    fill(b, 0x00); hold(b, 400);
    fill(b, 0xFF); hold(b, 800);
    fill(b, 0x00); hold(b, 800);
}

static void frame_mod(u8 *b, int p, int r)
{
    int k = 0; /* k == i % p, kept incrementally (no divide on this core) */
    fill(b, 0);
    for (int i = 0; i < NBITS; i++) {
        if (k == r)
            b[i >> 3] |= (u8)(1u << (i & 7));
        if (++k == p)
            k = 0;
    }
}

static void census(void)
{
    u8 b[NBYTES];
    sync(b);
    for (int p = 3; p <= 7; p += 2) {
        for (int r = 0; r < p; r++) {
            frame_mod(b, p, r); hold(b, 500);
            fill(b, 0);         hold(b, 150);
        }
        hold(b, 600);
    }
    sync(b);
}

/* Returns nonzero if handled (stock handler skipped). */
int rpn_knob_click(void)
{
    if (FW_KBD_MODE != FW_MODE_CAL)
        return 0;
    if (FW_KEY_DOWN)
        census();
    FW_DISP_DIRTY = 1; /* repaint the normal display afterwards */
    return 1;
}
