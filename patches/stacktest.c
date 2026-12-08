/*
 * RAM survey, round 2 (round 1 found 0x845500.. is the instruction cache).
 *
 * In CAL mode, each knob click shows   U nnnn c mmmm   ("Unnnncmmmm"):
 *
 *   nnnn  Main-stack high-water mark, in bytes below 0x848000, since the
 *         previous click. The free stack area 0x847460..(SP-256) is painted
 *         with a pattern on every click; the next click finds the lowest
 *         byte that no longer matches. Painting only ever touches memory
 *         below the live stack pointer, so it cannot disturb anything.
 *         The first click after power-up shows ~2976 (never painted).
 *
 *   mmmm  Read-only look at the unreferenced gap 0x8425D0..0x844647
 *         (8312 B between the RAM code and the first variable): how many
 *         bytes equal the flash byte at the same offset. ~8312 means the gap
 *         is more RAM code; ~32 (1 in 256) means it is not a code copy.
 *         Nothing is written to the gap.
 *
 * A decimal point after nnnn means it was capped at 9999.
 * In PC mode the click goes to the stock handler.
 */
#include "fw.h"
#include "disp.h"

#define STACK_LO 0x00847460u /* first byte above .bss end 0x847459, word aligned */
#define STACK_TOP 0x00848000u
#define GAP_LO 0x008425D0u
#define GAP_HI 0x00844648u

#define SEG_U_ 0x3E
#define SEG_C_ 0x58 /* c */

static u8 pattern(u32 a)
{
    return (u8)((a * 0x9Du + 0x5Au) ^ (a >> 8));
}

static u32 get_sp(void)
{
    u32 sp;
    __asm__ volatile("mov %0, sp" : "=r"(sp));
    return sp;
}

static void put_dec4(u8 *s, u32 v)
{
    static const u16 pow10[4] = {1000, 100, 10, 1};
    int capped = v > 9999;
    if (capped)
        v = 9999;
    for (int i = 0; i < 4; i++) {
        u8 d = 0;
        while (v >= pow10[i]) {
            v -= pow10[i];
            d++;
        }
        s[i] = disp_hex[d];
    }
    if (capped)
        s[3] |= SEG_DP;
}

int rpn_knob_click(void)
{
    if (FW_KBD_MODE != FW_MODE_CAL)
        return 0;
    if (!FW_KEY_DOWN)
        return 1; /* swallow the key-up */

    /* Leave 256 B below our own frame for the calls we are about to make. */
    u32 paint_hi = (get_sp() - 256u) & ~3u;

    /* High-water: lowest address whose painted byte was overwritten. */
    u32 a = STACK_LO;
    while (a < paint_hi && *(volatile u8 *)a == pattern(a))
        a++;
    u32 used = STACK_TOP - a;

    /* Gap: bytes identical to flash at the same offset (flash is mapped at 0). */
    u32 same = 0;
    for (u32 g = GAP_LO; g < GAP_HI; g++)
        if (*(volatile u8 *)g == *(const volatile u8 *)(g - 0x00840000u))
            same++;

    u8 s[10];
    s[0] = SEG_U_;
    put_dec4(s + 1, used);
    s[5] = SEG_C_;
    put_dec4(s + 6, same);
    disp_show(s, 0);

    for (u32 p = STACK_LO; p < paint_hi; p++)
        *(volatile u8 *)p = pattern(p);
    return 1;
}
