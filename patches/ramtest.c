/*
 * SRAM usage check for the planned RPN stack region 0x845500..0x845BFF
 * (1792 B; no literal-pool references in stock code, not zeroed by startup).
 *
 * In CAL mode, each knob click:
 *   1. compares the region against a position-dependent pattern,
 *   2. shows the result,
 *   3. rewrites the pattern.
 * So a click reports what happened to the region since the previous click.
 * The first click after power-up always reports ~1792 bad bytes (never filled).
 *
 * Display:
 *   "Good"            all 7 separators lit (also tests the separator map)
 *   "bAd.NNNN.OOO"    NNNN = bad byte count (decimal), OOO = first bad offset (hex)
 *
 * In PC mode the click goes to the stock handler.
 */
#include "fw.h"
#include "disp.h"

#define RT_BASE ((volatile u8 *)0x00845500)
#define RT_LEN 0x700u

static u8 pattern(u32 k)
{
    return (u8)((k * 0x9Du + 0x5Au) ^ (k >> 8));
}

/* Decimal without a divide instruction (none on this core). */
static void put_dec4(u8 *s, u32 v)
{
    static const u16 pow10[4] = {1000, 100, 10, 1};
    if (v > 9999)
        v = 9999;
    for (int i = 0; i < 4; i++) {
        u8 d = 0;
        while (v >= pow10[i]) {
            v -= pow10[i];
            d++;
        }
        s[i] = disp_hex[d];
    }
}

int rpn_knob_click(void)
{
    if (FW_KBD_MODE != FW_MODE_CAL)
        return 0;
    if (!FW_KEY_DOWN)
        return 1; /* swallow the key-up */

    u32 bad = 0, first = 0;
    for (u32 k = 0; k < RT_LEN; k++) {
        if (RT_BASE[k] != pattern(k)) {
            if (!bad)
                first = k;
            bad++;
        }
    }

    u8 s[10];
    for (int i = 0; i < 10; i++)
        s[i] = SEG_BLANK;
    if (!bad) {
        s[0] = SEG_G_; s[1] = SEG_O_; s[2] = SEG_O_; s[3] = SEG_D_;
        disp_show(s, 0x7F);
    } else {
        s[0] = SEG_B_; s[1] = SEG_A_; s[2] = SEG_D_ | SEG_DP;
        put_dec4(s + 3, bad);
        s[6] |= SEG_DP;
        s[7] = disp_hex[(first >> 8) & 0xF];
        s[8] = disp_hex[(first >> 4) & 0xF];
        s[9] = disp_hex[first & 0xF];
        disp_show(s, 0);
    }

    for (u32 k = 0; k < RT_LEN; k++)
        RT_BASE[k] = pattern(k);
    return 1;
}
