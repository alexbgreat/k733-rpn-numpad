#ifndef RPN_H
#define RPN_H
#include "fw.h"

void rpn_state_init(void); /* set up RAM state on first use (magic word) */
int rpn_active(void);      /* RPN mode on and pad in CAL mode */

void rpn_render(void);   /* build the RPN screen into the overlay */
void rpn_show_now(void); /* render and paint immediately */

/* Menu actions; each re-renders. */
void rpn_neg(void);
void rpn_swap(void);
void rpn_roll(void);
void rpn_clear(void);

int rpn_scroll(int dir); /* knob turn in RPN mode; nonzero = handled */
void rpn_send_disarm(void); /* SEND types nothing until the next result */

/* Hook targets */
void rpn_calc_task(void);   /* replaces the main loop's bl calc_task (0xE11C) */
void rpn_refresh_pre(void); /* replaces display_refresh's bl 0x9680 */
void rpn_key00_first(u8 usage);  /* replace the "00" key's two bl calc_on_key */
void rpn_key00_second(u8 usage); /* (0x10404, 0x1040A): swap X/Y in RPN mode */

/* Formatter: right-align v into cells[0..width-1]; if ascii is non-NULL it gets the
 * same text ("-12.5", >= 13 B). Returns 0, or -1 if it does not fit (cells hold "oF",
 * ascii is ""). */
int rpn_fmt(double v, u8 *cells, int width, char *ascii);

#endif
