/*
 * Knob menu and knob routing (RPN steps 3-5).
 *
 * CAL mode, short click: open the menu. Turn: move between items (the lit
 * separator shows the position). Click: choose.
 *   rPn on / rPn oFF   toggle RPN mode (stays open so you see the change)
 *   nEG                change sign of the entry, or of X
 *   SUUAP  roLL  CLr   swap X/Y, roll down, clear the stack
 *   ESC                close
 * Closing returns to the RPN screen (RPN on) or the stock calculator.
 *
 * Knob turn with the menu closed: RPN on -> scroll the stack (rpn.c);
 * RPN off -> volume as stock.
 *
 * Long press still toggles the stock backlight-adjust mode, and in that mode
 * the knob behaves exactly as stock. PC mode is untouched.
 */
#include "fw.h"
#include "overlay.h"
#include "rpn.h"
#include "rpnmem.h"
#include "nv.h"

enum { M_MODE, M_NEG, M_SWAP, M_ROLL, M_CLR, M_ESC, M_N };

static u8 glyph(char c)
{
    switch (c) {
    case 'A': return 0x77;
    case 'C': return 0x39;
    case 'E': return 0x79;
    case 'F': return 0x71;
    case 'G': return 0x3D;
    case 'L': return 0x38;
    case 'P': return 0x73;
    case 'S': return 0x6D;
    case 'U': return 0x3E;
    case 'n': return 0x54;
    case 'o': return 0x5C;
    case 'r': return 0x50;
    default: return 0x00;
    }
}

static int ours(void)
{
    return FW_KBD_MODE == FW_MODE_CAL && FW_KNOB_NORMAL != 0;
}

static int menu_showing(void)
{
    volatile struct rpn_state *st = RPN_ST;
    return st->menu_open && ov_active() && st->ov_kind == OV_MENU;
}

static void draw_menu(void)
{
    volatile struct rpn_state *st = RPN_ST;
    const char *t;
    switch (st->menu_sel) {
    case M_MODE: t = st->rpn_on ? "rPn  on" : "rPn  oFF"; break;
    case M_NEG:  t = "nEG"; break;
    case M_SWAP: t = "SUUAP"; break;
    case M_ROLL: t = "roLL"; break;
    case M_CLR:  t = "CLr"; break;
    default:     t = "ESC"; break;
    }
    u8 s[10];
    int i = 0;
    for (; i < 10 && t[i]; i++)
        s[i] = glyph(t[i]);
    for (; i < 10; i++)
        s[i] = 0;
    ov_set(s, (u8)(1u << st->menu_sel), OV_MENU); /* separator N+1 marks item N */
    ov_send_now();
}

static void close_menu(void)
{
    volatile struct rpn_state *st = RPN_ST;
    st->menu_open = 0;
    if (st->rpn_on)
        rpn_show_now();
    else
        ov_clear();
}

/* Knob click; returns nonzero if handled (stock handler skipped). */
int rpn_knob_click(void)
{
    if (!ours())
        return 0;
    if (FW_KEY_DOWN)
        return 0; /* stock starts the hold timer (sets FW_KNOB_HELD) */
    if (!(FW_KNOB_FLAGS & FW_KNOB_HELD))
        return 0; /* long press: stock already toggled backlight-adjust */
    FW_KNOB_FLAGS &= (u8)~FW_KNOB_HELD; /* consume the short click, as stock does at 0xFDA0 */

    rpn_state_init();
    volatile struct rpn_state *st = RPN_ST;
    if (!menu_showing()) {
        st->menu_open = 1;
        st->menu_sel = M_MODE;
        draw_menu();
        return 1;
    }
    switch (st->menu_sel) {
    case M_MODE:
        st->rpn_on ^= 1;
        nv_save(); /* persist across power cycles */
        st->scroll = 0;
        if (!st->rpn_on)
            rpn_send_disarm(); /* don't let stock SEND type a leftover RPN value */
        draw_menu();
        return 1;
    case M_NEG:  rpn_neg();   break;
    case M_SWAP: rpn_swap();  break;
    case M_ROLL: rpn_roll();  break;
    case M_CLR:  rpn_clear(); break;
    default: break; /* ESC */
    }
    close_menu();
    return 1;
}

/* Knob detent, dir = +1 (the stock Vol+ direction) or -1; nonzero = handled. */
int rpn_knob_turn(int dir)
{
    if (!ours())
        return 0;
    rpn_state_init();
    volatile struct rpn_state *st = RPN_ST;
    if (menu_showing()) {
        int sel = st->menu_sel + dir;
        if (sel < 0)
            sel = M_N - 1;
        if (sel >= M_N)
            sel = 0;
        st->menu_sel = (u8)sel;
        draw_menu();
        return 1;
    }
    if (rpn_active())
        return rpn_scroll(dir);
    return 0; /* volume as stock */
}
