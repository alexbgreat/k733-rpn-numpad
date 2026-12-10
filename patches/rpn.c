/*
 * RPN engine (steps 4-5). Dynamic stack of up to 200 doubles; arithmetic,
 * parsing and formatting are the stock routines (calc_apply 0xE234,
 * strtod 0xE83C, sprintf "%f" 0x1455C).
 *
 * X is the value being edited: there is no separate entry line. Typing writes
 * stack[depth-1] live (HP-style stack lift):
 *   after a result, the first digit lifts the stack (old X -> Y) and starts a new X;
 *   after Enter, the first digit overwrites X (Enter already copied it into Y).
 *
 * Keys arrive through the stock calculator key FIFO (alphabet: DECOMP 4.2):
 *   0-9, '.'(0x63)   edit X (lifting or overwriting as above)
 *   Enter (0x58)     copy X into Y (DUP) and disable lift; scrolled: PICK that level
 *   + - * /          pop Y, X, push Y op X
 *   Backspace (0x2A) delete a character (deleting the last one cancels the edit);
 *                    not typing: DROP
 *   AC (0xF2)        cancel the edit (X goes back to what it was); not typing: clear
 *   0xF0 / 0xF1      sqrt / percent of X, if a key ever sends them
 *   0xF5             swap X/Y (the "00" key in RPN mode, see rpn_key00)
 *
 * Display: X (as typed while editing), or the selected level ("N value" when
 * scrolled, N = 1 for Y, matching its separator), right-aligned in 10 digits,
 * up to 6 decimals (like stock), rounded to fit.
 * Separators: the values beneath X (Y and up), one each: 1..6 exact, all 7 = 7
 * or more. While scrolled to level N, separator N blinks (separator 7 for N >= 7).
 * SEND types what is on screen (X as typed, X, or the scrolled level).
 * Errors: Err 1 too few args, 2 divide by zero, 3 stack full, 4 memory guard,
 * 5 sqrt of negative. Shown until the next key.
 */
#include "rpn.h"
#include "overlay.h"
#include "rpnmem.h"
#include "nv.h"

#define K_DOT 0x63
#define K_DIV 0x54
#define K_MUL 0x55
#define K_SUB 0x56
#define K_ADD 0x57
#define K_ENTER 0x58
#define K_BKSP 0x2A
#define K_AC 0xF2
#define K_SQRT 0xF0
#define K_PCT 0xF1
#define K_SWAP 0xF5 /* synthetic: queued by the "00" key in RPN mode */

#define E_ARGS 1
#define E_DIV0 2
#define E_FULL 3
#define E_GUARD 4
#define E_SQRT 5

#define BLINK_TICKS (16u * 400000u) /* 0.4 s */

static const u8 DIG[10] = {0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F};
#define G_DP 0x80
#define G_MINUS 0x40
#define G_E 0x79
#define G_r 0x50
#define G_o 0x5C
#define G_F 0x71
#define G_LOW 0x08 /* '_' : empty stack */

union dbl {
    double d;
    u32 w[2]; /* little-endian: w[1] holds sign/exponent */
};

static double dget(int i)
{
    union dbl u;
    volatile u32 *p = (volatile u32 *)&RPN_STACK[i];
    u.w[0] = p[0];
    u.w[1] = p[1];
    return u.d;
}

static void dset(int i, double v)
{
    union dbl u;
    u.d = v;
    volatile u32 *p = (volatile u32 *)&RPN_STACK[i];
    p[0] = u.w[0];
    p[1] = u.w[1];
}

static int is_zero(double v)
{
    union dbl u;
    u.d = v;
    return u.w[0] == 0 && (u.w[1] & 0x7FFFFFFFu) == 0;
}

static int is_neg(double v)
{
    union dbl u;
    u.d = v;
    return (u.w[1] & 0x80000000u) && !is_zero(v);
}

/* ---------------------------------------------------------------- state */

void rpn_state_init(void)
{
    volatile struct rpn_state *st = RPN_ST;
    if (st->magic == RPN_MAGIC)
        return;
    st->menu_open = 0;
    st->menu_sel = 0;
    st->rpn_on = 0;
    st->ov_kind = 0;
    st->ov_active = 0;
    st->blink_on = 1;
    st->entering = 0;
    st->err = 0;
    st->entry[0] = 0;
    st->depth = 0;
    st->no_lift = 0;
    st->entry_lifted = 0;
    st->scroll = 0;
    nv_load(); /* saved settings (rpn_on) override the defaults above */
    RPN_GUARD = RPN_GUARD_VAL;
    st->magic = RPN_MAGIC;
}

int rpn_active(void)
{
    volatile struct rpn_state *st = RPN_ST;
    return st->magic == RPN_MAGIC && st->rpn_on && FW_KBD_MODE == FW_MODE_CAL;
}

/* ---------------------------------------------------------------- formatting */

int rpn_fmt(double v, u8 *cells, int width, char *ascii)
{
    if (ascii)
        ascii[0] = 0;
    union dbl u;
    u.d = v;
    for (int i = 0; i < width; i++)
        cells[i] = 0;
    int neg = (u.w[1] & 0x80000000u) != 0;
    u32 ex = (u.w[1] >> 20) & 0x7FF;
    if (ex >= 1023 + 34) /* |v| >= 2^34 (also inf/nan): would not fit, keep sprintf short */
        goto overflow;

    char buf[32];
    fw_sprintf(buf, "%f", v);
    const char *p = buf;
    if (*p == '-')
        p++;
    char dg[24];
    int ni = 0, nf = 0;
    while (*p >= '0' && *p <= '9' && ni < 12)
        dg[ni++] = *p++;
    if (*p == '.') {
        p++;
        while (*p >= '0' && *p <= '9' && nf < 6)
            dg[ni + nf++] = *p++;
    }
    while (nf > 0 && dg[ni + nf - 1] == '0')
        nf--;

    int avail = width - neg;
    if (ni > avail)
        goto overflow;
    int keep = avail - ni;
    if (keep < nf) {
        int up = dg[ni + keep] >= '5';
        nf = keep;
        if (up) {
            int i = ni + nf - 1;
            for (; i >= 0; i--) {
                if (dg[i] == '9') {
                    dg[i] = '0';
                } else {
                    dg[i]++;
                    break;
                }
            }
            if (i < 0) { /* carried out of the top digit: 99.9 -> 100.0 */
                for (int j = ni + nf; j > 0; j--)
                    dg[j] = dg[j - 1];
                dg[0] = '1';
                ni++;
                if (ni > avail)
                    goto overflow;
                if (ni + nf > avail)
                    nf--;
            }
        }
        while (nf > 0 && dg[ni + nf - 1] == '0')
            nf--;
    }

    int nonzero = 0;
    for (int i = 0; i < ni + nf; i++)
        if (dg[i] != '0')
            nonzero = 1;
    if (!nonzero)
        neg = 0; /* no "-0" */

    int n = ni + nf;
    int pos = width - n;
    for (int i = 0; i < n; i++)
        cells[pos + i] = DIG[dg[i] - '0'];
    if (nf > 0)
        cells[pos + ni - 1] |= G_DP;
    if (neg)
        cells[pos - 1] = G_MINUS;
    if (ascii) { /* same text as shown, for SEND: "-12.5" */
        char *a = ascii;
        if (neg)
            *a++ = '-';
        for (int i = 0; i < n; i++) {
            *a++ = dg[i];
            if (nf > 0 && i == ni - 1)
                *a++ = '.';
        }
        *a = 0;
    }
    return 0;

overflow:
    cells[width - 2] = G_o;
    cells[width - 1] = G_F;
    if (neg && width >= 3)
        cells[width - 3] = G_MINUS;
    return -1;
}

/* Cells an entry string occupies ('.' rides on the previous digit). */
static int entry_cells(const volatile char *e)
{
    int n = 0;
    for (; *e; e++)
        if (*e != '.')
            n++;
    return n;
}

static void fmt_entry(u8 *cells)
{
    volatile struct rpn_state *st = RPN_ST;
    for (int i = 0; i < 10; i++)
        cells[i] = 0;
    int pos = 10 - entry_cells(st->entry);
    for (const volatile char *e = st->entry; *e; e++) {
        if (*e == '.') {
            if (pos > 0)
                cells[pos - 1] |= G_DP;
        } else {
            cells[pos++] = (*e == '-') ? G_MINUS : DIG[*e - '0'];
        }
    }
}

/*
 * SEND (top-row middle key) is handled by the stock key-matrix code: press
 * sets FW_SEND_BUSY's bit and the typer (0x104B0) types the string at
 * FW_SEND_BUF as keystrokes while FW_SEND_READY is set. The stock calculator
 * fills them on '=' (0xDA48 / 0xDADE). In RPN mode we keep them holding
 * whatever is on screen, and never touch them while a SEND is typing.
 */
#define FW_SEND_BUF ((volatile char *)0x008467B8) /* 15 B, NUL-terminated */
#define FW_SEND_READY REG8(0x00847017)
#define FW_SEND_BUSY REG8(0x00846D08 + 1) /* bit 0x40 = typing */

static void send_text(const volatile char *t)
{
    if (FW_SEND_BUSY & 0x40)
        return;
    int i = 0;
    for (; i < 14 && t[i]; i++)
        FW_SEND_BUF[i] = t[i];
    int n = i;
    for (; i < 15; i++)
        FW_SEND_BUF[i] = 0;
    FW_SEND_READY = n ? 1 : 0;
}

void rpn_send_disarm(void)
{
    send_text("");
}

/* Separators for a count: N lit for 1..6, all 7 for 7 or more. */
static int gauge(int n)
{
    return n > 7 ? 7 : n;
}

void rpn_render(void)
{
    volatile struct rpn_state *st = RPN_ST;
    u8 c[10];
    for (int i = 0; i < 10; i++)
        c[i] = 0;
    int depth = st->depth;
    char txt[20];
    txt[0] = 0;

    if (st->err) {
        c[0] = G_E;
        c[1] = G_r;
        c[2] = G_r;
        c[4] = DIG[st->err]; /* codes 1..5 */
    } else if (st->entering) {
        fmt_entry(c);
        send_text(st->entry);
    } else if (depth == 0) {
        c[9] = G_LOW;
    } else if (st->scroll == 0) {
        rpn_fmt(dget(depth - 1), c, 10, txt);
    } else {
        int lvl = st->scroll; /* 1 = Y .. 199, same number as its separator */
        int nd = lvl >= 100 ? 3 : lvl >= 10 ? 2 : 1;
        int t = lvl;
        for (int i = nd - 1; i >= 0; i--) {
            int d = 0;
            while (t >= 10) { /* t % 10 without a divide */
                t -= 10;
                d++;
            }
            c[i] = DIG[t];
            t = d;
        }
        rpn_fmt(dget(depth - 1 - st->scroll), c + nd + 1, 10 - nd - 1, txt);
    }
    if (!st->entering)
        send_text(txt); /* "" (error, empty, oF) disarms SEND */

    /* The values beneath X (X itself is on the display, typed or not). */
    u8 seps = (u8)((1u << gauge(depth > 0 ? depth - 1 : 0)) - 1);
    if (st->scroll > 0 && !st->blink_on && !st->err) /* level N (Y = 1) -> separator N */
        seps &= (u8)~(1u << (gauge(st->scroll) - 1));
    ov_set(c, seps, OV_RPN);
}

void rpn_show_now(void)
{
    rpn_render();
    ov_send_now();
}

/* ---------------------------------------------------------------- stack ops */

static void fail(int code)
{
    RPN_ST->err = (u8)code;
}

static int push(double v)
{
    volatile struct rpn_state *st = RPN_ST;
    if (st->depth >= RPN_MAX) {
        fail(E_FULL);
        return 0;
    }
    dset(st->depth, v);
    st->depth++;
    return 1;
}

/* Parse the text being typed into X. */
static void entry_sync(void)
{
    volatile struct rpn_state *st = RPN_ST;
    char tmp[RPN_ENTRY_MAX];
    for (int i = 0; i < RPN_ENTRY_MAX; i++)
        tmp[i] = st->entry[i];
    dset(st->depth - 1, fw_strtod(tmp));
}

/* Start editing X: lift (new X) unless Enter just ran, then overwrite X. 0 if full. */
static int entry_begin(void)
{
    volatile struct rpn_state *st = RPN_ST;
    if (st->depth == 0 || !st->no_lift) {
        if (!push(0.0))
            return 0;
        st->entry_lifted = 1;
    } else {
        volatile u32 *x = (volatile u32 *)&RPN_STACK[st->depth - 1];
        st->entry_saved[0] = x[0];
        st->entry_saved[1] = x[1];
        st->entry_lifted = 0;
    }
    st->entering = 1;
    st->entry[0] = 0;
    st->no_lift = 0;
    return 1;
}

/* Abandon the edit: put the stack back as it was before the first digit. */
static void entry_cancel(void)
{
    volatile struct rpn_state *st = RPN_ST;
    if (st->entry_lifted) {
        st->depth--;
    } else {
        volatile u32 *x = (volatile u32 *)&RPN_STACK[st->depth - 1];
        x[0] = st->entry_saved[0];
        x[1] = st->entry_saved[1];
        st->no_lift = 1; /* as it was: right after Enter */
    }
    st->entering = 0;
    st->entry[0] = 0;
}

/* Finish editing X; its value is already on the stack. Always succeeds. */
static int commit(void)
{
    volatile struct rpn_state *st = RPN_ST;
    st->entering = 0;
    st->entry[0] = 0;
    return 1;
}

static void binary(u8 op)
{
    volatile struct rpn_state *st = RPN_ST;
    if (!commit())
        return;
    if (st->depth < 2) {
        fail(E_ARGS);
        return;
    }
    double x = dget(st->depth - 1), y = dget(st->depth - 2);
    if (op == K_DIV && is_zero(x)) {
        fail(E_DIV0);
        return;
    }
    st->depth--;
    dset(st->depth - 1, fw_calc_apply(y, x, op));
    st->no_lift = 0;
}

static void unary(u8 op)
{
    volatile struct rpn_state *st = RPN_ST;
    if (!commit())
        return;
    if (st->depth < 1) {
        fail(E_ARGS);
        return;
    }
    double x = dget(st->depth - 1);
    if (op == K_SQRT && is_neg(x)) {
        fail(E_SQRT);
        return;
    }
    dset(st->depth - 1, fw_calc_apply(x, 0.0, op));
    st->no_lift = 0;
}

static void entry_edit(char ch)
{
    volatile struct rpn_state *st = RPN_ST;
    volatile char *e = st->entry;
    int len = 0, dot = 0, digits = 0;
    for (; e[len]; len++) {
        if (e[len] == '.')
            dot = 1;
        else if (e[len] != '-')
            digits++;
    }
    if (ch == '.') {
        if (dot)
            return;
        if (!digits) { /* ".5" -> "0.5" */
            if (entry_cells(e) + 1 > 10 || len + 2 >= RPN_ENTRY_MAX)
                return;
            e[len++] = '0';
        }
    } else {
        if (entry_cells(e) + 1 > 10 || len + 1 >= RPN_ENTRY_MAX)
            return;
        /* replace a lone leading zero: "0" + "5" -> "5" */
        int lead = (e[0] == '-') ? 1 : 0;
        if (len == lead + 1 && e[lead] == '0') {
            e[lead] = ch;
            return;
        }
    }
    e[len] = ch;
    e[len + 1] = 0;
}

static void entry_add(char ch)
{
    if (!RPN_ST->entering && !entry_begin())
        return;
    entry_edit(ch);
    entry_sync();
}

void rpn_neg(void)
{
    volatile struct rpn_state *st = RPN_ST;
    st->err = 0;
    if (st->entering) {
        volatile char *e = st->entry;
        int len = 0;
        while (e[len])
            len++;
        if (e[0] == '-') {
            for (int i = 0; i < len; i++)
                e[i] = e[i + 1];
        } else if (entry_cells(e) + 1 <= 10 && len + 1 < RPN_ENTRY_MAX) {
            for (int i = len + 1; i > 0; i--)
                e[i] = e[i - 1];
            e[0] = '-';
        }
        entry_sync();
    } else if (st->depth > 0) {
        double x = dget(st->depth - 1);
        if (!is_zero(x)) {
            union dbl u;
            u.d = x;
            u.w[1] ^= 0x80000000u;
            dset(st->depth - 1, u.d);
        }
    } else {
        fail(E_ARGS);
    }
}

void rpn_swap(void)
{
    volatile struct rpn_state *st = RPN_ST;
    st->err = 0;
    if (!commit())
        return;
    if (st->depth < 2) {
        fail(E_ARGS);
        return;
    }
    double x = dget(st->depth - 1);
    dset(st->depth - 1, dget(st->depth - 2));
    dset(st->depth - 2, x);
    st->no_lift = 0;
}

void rpn_roll(void) /* roll down: X moves to the bottom, everything else up one */
{
    volatile struct rpn_state *st = RPN_ST;
    st->err = 0;
    if (!commit())
        return;
    if (st->depth < 2) {
        fail(E_ARGS);
        return;
    }
    double x = dget(st->depth - 1);
    for (int i = st->depth - 1; i > 0; i--)
        dset(i, dget(i - 1));
    dset(0, x);
    st->no_lift = 0;
}

void rpn_clear(void)
{
    volatile struct rpn_state *st = RPN_ST;
    st->depth = 0;
    st->entering = 0;
    st->entry[0] = 0;
    st->scroll = 0;
    st->err = 0;
    st->no_lift = 0;
    st->entry_lifted = 0;
}

static void key(u8 k)
{
    volatile struct rpn_state *st = RPN_ST;
    st->err = 0;
    st->menu_open = 0;

    if (RPN_GUARD != RPN_GUARD_VAL) { /* the main stack ran into our area */
        rpn_clear();
        RPN_GUARD = RPN_GUARD_VAL;
        fail(E_GUARD);
        return;
    }

    if (st->scroll > 0) {
        int lvl = st->scroll;
        st->scroll = 0;
        if (k == K_ENTER) { /* PICK */
            if (lvl < st->depth && push(dget(st->depth - 1 - lvl)))
                st->no_lift = 0;
            return;
        }
    }

    if (k <= 9) {
        entry_add((char)('0' + k));
    } else if (k == K_DOT) {
        entry_add('.');
    } else if (k == K_ENTER) { /* copy X into Y; the next digit overwrites X */
        commit();
        if (st->depth == 0)
            fail(E_ARGS);
        else if (push(dget(st->depth - 1)))
            st->no_lift = 1;
    } else if (k == K_ADD || k == K_SUB || k == K_MUL || k == K_DIV) {
        binary(k);
    } else if (k == K_SQRT || k == K_PCT) {
        unary(k);
    } else if (k == K_SWAP) {
        rpn_swap();
    } else if (k == K_BKSP) {
        if (st->entering) {
            volatile char *e = st->entry;
            int len = 0;
            while (e[len])
                len++;
            if (len > 0)
                e[--len] = 0;
            if (len == 0 || (len == 1 && e[0] == '-'))
                entry_cancel();
            else
                entry_sync();
        } else if (st->depth > 0) {
            st->depth--; /* DROP */
            st->no_lift = 0;
        }
    } else if (k == K_AC) {
        if (st->entering) {
            entry_cancel();
        } else {
            rpn_clear();
        }
    }
    /* anything else (0xF3, 0xF4, 0xF6..0xF8, ...) is ignored */
}

/* ---------------------------------------------------------------- hooks */

/*
 * The "00" key: stock calls calc_on_key(0x62) twice from the HID key handler
 * (0x10404, 0x1040A). In RPN mode the first call queues K_SWAP instead and the
 * second does nothing; otherwise both pass through, so stock "00" is unchanged.
 */
void rpn_key00_first(u8 usage)
{
    fw_calc_on_key(rpn_active() ? K_SWAP : usage);
}

void rpn_key00_second(u8 usage)
{
    if (!rpn_active())
        fw_calc_on_key(usage);
}

void rpn_calc_task(void)
{
    rpn_state_init(); /* first main-loop pass after power-up: restore saved settings */
    if (!rpn_active()) {
        fw_calc_task();
        return;
    }
    u8 k = fw_calc_pop();
    if (k == 0xFF)
        return;
    key(k);
    rpn_render();
    FW_DISP_DIRTY = 1;
}

int rpn_scroll(int dir)
{
    volatile struct rpn_state *st = RPN_ST;
    if (st->entering || st->err || st->depth < 2)
        return 1; /* nothing to browse; swallow the turn so volume doesn't jump */
    int s = (int)st->scroll + dir;
    if (s < 0)
        s = 0;
    if (s > st->depth - 1)
        s = st->depth - 1;
    st->scroll = (u16)s;
    st->blink_on = 1;
    st->blink_t = FW_TIMER;
    rpn_show_now();
    return 1;
}

void rpn_refresh_pre(void)
{
    fw_disp_prepass();
    volatile struct rpn_state *st = RPN_ST;
    if (!rpn_active() || st->scroll == 0 || st->menu_open)
        return;
    u32 now = FW_TIMER;
    if (now - st->blink_t >= BLINK_TICKS) {
        st->blink_t = now;
        st->blink_on ^= 1;
        rpn_render();
        FW_DISP_DIRTY = 1; /* display_refresh checks the flag right after this hook */
    }
}
