/*
 * Display overlay: digits + separators that survive firmware repaints.
 *
 * The firmware repaints whenever its dirty flag is set, including on its own
 * timers (battery charging animation 0x9494/0x94E4). build.py replaces
 * display_refresh's final `bl 0x90CC` (at 0x9754) with `bl rpn_disp_send`,
 * which lays the overlay over the freshly built wire buffer before sending.
 * Battery, mode and link icons keep updating.
 *
 * Kinds (rpnmem.h): OV_MENU drops when a calculator key arrives in stock
 * calculator mode; OV_RPN stays while RPN mode is on. Leaving CAL mode drops
 * either. In RPN mode a missing overlay is rebuilt from the RPN state.
 */
#ifndef OVERLAY_H
#define OVERLAY_H
#include "fw.h"

void ov_set(const u8 glyph[10], u8 sepmask, u8 kind); /* store; shows on next refresh */
void ov_send_now(void);                               /* paint the stored overlay now */
void ov_clear(void);                                  /* drop it; firmware repaints */
int ov_active(void);
void rpn_disp_send(int start, u8 *last, int n); /* hook target, signature of 0x90CC */

#endif
