/* Direct display output using the hardware segment map (DECOMP 7.3). */
#ifndef DISP_H
#define DISP_H
#include "fw.h"

/* Segment bits: a=0x01 b=0x02 c=0x04 d=0x08 e=0x10 f=0x20 g=0x40 dp=0x80 */
#define SEG_DP 0x80
#define SEG_BLANK 0x00
#define SEG_A_ 0x77 /* A */
#define SEG_B_ 0x7C /* b */
#define SEG_D_ 0x5E /* d */
#define SEG_G_ 0x3D /* G */
#define SEG_O_ 0x5C /* o */

extern const u8 disp_hex[16]; /* 0-9, A b C d E F */

/* Show 10 digit glyphs (index 0 = leftmost) and the 7 separators
 * (sepmask bit i = separator i+1, left to right). Keeps the battery,
 * mode and link icons as they are. Stays up until the firmware next repaints. */
void disp_show(const u8 seg[10], u8 sepmask);

#endif
