/*
 * RPN-mode RAM, at the bottom of the main-stack area (DECOMP 7.4: the main
 * stack peaks at 428 B of 2983 B). Nothing initialises this memory at boot,
 * so state carries a magic word and is set up on first use.
 *
 *   0x847460  struct rpn_state  (64 B)
 *   0x8474A0  double stack[RPN_MAX]  (1600 B); stack[depth-1] is X (also while it is being typed)
 *   0x847AE0  guard word  -- the main stack must never reach here
 *   ...       main stack (1308 B left, 3x its measured peak; grows down from 0x848000)
 */
#ifndef RPNMEM_H
#define RPNMEM_H
#include "fw.h"

#define RPN_MAGIC 0x52504E35u /* "RPN5"; bump whenever struct rpn_state changes */
#define RPN_GUARD_VAL 0xA5C3E1F0u
#define RPN_MAX 200
#define RPN_ENTRY_MAX 14

/* overlay kinds */
#define OV_MENU 1 /* drops on a calculator key (stock calculator mode) */
#define OV_RPN 2  /* the RPN screen; stays while RPN mode is on */

struct rpn_state {
    u32 magic;                 /* 0  */
    u8 menu_open;              /* 4  */
    u8 menu_sel;               /* 5  */
    u8 rpn_on;                 /* 6  */
    u8 ov_kind;                /* 7  */
    u8 ov_active;              /* 8  */
    u8 ov_seps;                /* 9: bit i = separator i+1 */
    u8 ov_fifo_w;              /* 10: key-FIFO write index when a menu overlay went up */
    u8 blink_on;               /* 11 */
    u8 ov_glyph[10];           /* 12: index 0 = leftmost digit */
    u8 entering;               /* 22 */
    u8 err;                    /* 23: error code on screen, 0 = none */
    char entry[RPN_ENTRY_MAX]; /* 24: NUL-terminated: optional '-', digits, optional '.' */
    u16 depth;                 /* 38 */
    u16 scroll;                /* 40: 0 = X, 1 = Y, ... */
    u16 _pad;                  /* 42 */
    u32 blink_t;               /* 44 */
    short nv_off;              /* 48: offset of the newest settings record in flash (nv.c) */
    u8 no_lift;                /* 50: 1 after Enter: the next digit overwrites X instead of lifting */
    u8 entry_lifted;           /* 51: the entry being typed opened a new X (vs. overwrote X) */
    u8 _pad2[4];               /* 52..55 */
    u32 entry_saved[2];        /* 56: X before an overwriting entry, restored if it is cancelled */
};

#define RPN_ST ((volatile struct rpn_state *)0x00847460u)
#define RPN_STACK ((volatile double *)0x008474A0u)
#define RPN_GUARD (*(volatile u32 *)0x00847AE0u)

#endif
