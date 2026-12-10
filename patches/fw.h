/* Stock-firmware addresses used by patches. See analysis/DECOMP.md. */
#ifndef FW_H
#define FW_H

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define REG8(a) (*(volatile u8 *)(a))

/* Functions in the stock image (bound in stub.S). */
void fw_disp_send(int start, u8 *last, int n); /* 0x90CC: TM1637-style send, walks buf DOWN from last */
void fw_delay_us(u32 us);                      /* 0x1FD0: busy-wait on 16 MHz system timer          */

/* State bytes. */
#define FW_KBD_MODE   REG8(0x00845DE8 + 0x1D) /* 0x66 = CAL mode, else PC mode (toggled by key 0x43) */
#define FW_KEY_DOWN   REG8(0x00846D90)        /* nonzero while the special key being handled is down */
#define FW_DISP_DIRTY REG8(0x00846CAF)        /* set to 1 -> display_refresh repaints from 0x846358 */

#define FW_MODE_CAL 0x66
#define FW_KNOB_NORMAL REG8(0x00845DE8 + 0x1C) /* 0 = backlight-adjust mode (long-press toggles) */
#define FW_KNOB_FLAGS  REG8(0x00846CCC)        /* bit5: knob button held, hold timer running */
#define FW_KNOB_HELD   0x20

/* More stock routines (bound in calc.S). All standard AAPCS, checked against their stock callers. */
double fw_strtod(const char *s);                 /* 0xE83C: '-', digits, '.', e/E exponent  */
int fw_sprintf(char *buf, const char *fmt, ...); /* 0x1455C: used by stock as ("%f", double) */
double fw_calc_apply(double a, double b, u32 op); /* 0xE234: '+'0x57 '-'0x56 '*'0x55 '/'0x54, 0xF0 sqrt(a), 0xF1 a/100 */
void fw_calc_on_key(u8 usage);                   /* 0xF658: keyboard usage -> calculator FIFO (DECOMP 4.2) */
u8 fw_calc_pop(void);                            /* 0xE5E8: next calculator key, 0xFF if none   */
void fw_calc_task(void);                         /* 0xE11C: stock calculator, one key per call  */
void fw_disp_prepass(void);                      /* 0x9680: battery / mode icon updates          */

/* Stock flash record-log helpers (bound in calc.S; DECOMP section 8). Main-loop context only.
 * find_last: newest record of `len` bytes in `sector` -> buf; returns its offset, or -len if none.
 * append: write buf after offset `off` (erasing the sector first past 0xF00); returns the new offset. */
int fw_nv_find_last(u32 sector, void *buf, u32 len);         /* 0xEF14 */
int fw_nv_append(int off, u32 sector, u32 len, const void *buf); /* 0xEE88 */

#define FW_TIMER (*(volatile u32 *)0x00800740) /* system timer, 16 ticks per us */

/* Calculator key FIFO write index (DECOMP 4.3); changes on every calculator key. */
#define FW_CALC_FIFO_W REG8(0x00846368)

/* 13-byte display wire buffer, rebuilt by display_refresh 0x96D0 (see DECOMP 7.3). */
#define FW_WIRE ((volatile u8 *)0x00846CE4)

#endif
