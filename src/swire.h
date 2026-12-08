/* Telink SWire (SWM) master for RP2040 / RP2350.
 * Protocol notes are in swire.c -- it is NOT what Telink's datasheet says. */
#ifndef SWIRE_H
#define SWIRE_H
#include <stdint.h>
#include "pico/stdlib.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Raspberry Pi Pico 2 W. Adjacent on the header, so the leads stay short:
 *   GP2 = physical pin 4 -> target SWS
 *   GND = physical pin 3 -> target GND        (mandatory: shared reference)
 *   GP3 = physical pin 5 -> optional external pull-up, if one is fitted
 * The target is powered from its own USB, so there is no rail for us to
 * switch; power-cycle it by hand while sw_hunt() is running. */
#define PICO_SWS_PIN     2
#define PICO_PULLUP_PIN  3

void sw_init(uint sws_pin, uint pullup_pin, int use_external_pullup);

/* Re-clock the state machine. The SWire "unit" is the atomic time step; a cell
 * is 7 of them. 222 ns is what a working session measures with a proper 1k
 * pull-up. Running on the RP2040/RP2350 internal pull-up (~50-80k) the line
 * rises far more slowly, so the unit has to grow to match -- see sw_autotune. */
void sw_set_unit_ns(float unit_ns);

/* Fill buf with '0'/'1' for the first maxn sampled units of the LAST transfer.
 * The raw truth about what the wire did. Returns characters written. */
int  sw_debug_bits(char *buf, int maxn);

/* Crudest possible drive test: hold the line low for low_units, then release,
 * over a total_units capture. Bypasses the whole cell encoder, so it answers
 * one question only -- can the PIO hold this pin low for N consecutive units? */
void sw_square_test(uint32_t low_units, uint32_t total_units);

/* Characterise the node electrically using plain SIO, bypassing PIO entirely.
 * Returns 5 bits: [float, pulldown, pullup, driven-low readback, driven-high
 * readback]. A node that still reads 1 while we sink it at full drive is tied
 * to a rail -- i.e. you are on the wrong pad. */
int  sw_pin_probe(void);

/* Drive the line low, release it, and count units until it reads high again.
 * This measures the actual RC of pull-up x (pad + lead) capacitance, which is
 * the one number that decides whether an external resistor is needed.
 * Returns rise time in nanoseconds, or -1 if the line never came back high
 * (no pull-up at all, or the line is shorted low). */
int sw_measure_rise(void);

/* Pick the fastest unit time at which our own frame still decodes. Returns the
 * chosen unit in ns, or -1 if none worked. */
int sw_autotune(void);

/* The two parameters that cannot be known in advance for an undocumented part.
 *   addr_bytes: 3 on TLSR825x/827x (TLSR8270 is 827x), 2 on TLSR826x only.
 *   slave_cells: master clock stride, >= 1 + ceil(9*slave_period/7). */
void sw_set_format(uint8_t addr_bytes, uint8_t slave_cells);

int  sw_write(uint32_t addr, const uint8_t *d, uint32_t n);
int  sw_read (uint32_t addr, uint32_t n, uint8_t *out, uint8_t *echo);

/* Decode our own frame off the wire with no target attached. 0 = success. */
int  sw_selftest(uint8_t *echo);

/* One burst of activation frames, then a chip-id read. Does NOT power-cycle --
 * nothing here controls the target's rail. Returns the frame index at which it
 * answered, or -1. Call this in a loop and replug the target by hand. */
int  sw_activate_read(uint16_t frames, uint8_t *id, uint8_t *echo);

/* SPI-NOR flash via the target's MSPI controller. */
int  sw_flash_read(uint32_t addr, uint32_t len, uint8_t *out, uint32_t per);


/* ---- flash write path. ERASE IS DESTRUCTIVE; keep a verified golden image.
 * Writes at or above 0x40000 (config, MAC, RF calibration, pairing) are
 * refused with -2 unless sw_flash_allow_nv(1) is called, because nothing we
 * hold can regenerate the calibration or MAC. */
void sw_flash_allow_nv(int yes);
int  sw_flash_id(uint8_t *id3);               /* JEDEC RDID, 3 bytes */
int  sw_flash_status(uint8_t *sr);
int  sw_flash_erase_sector(uint32_t addr);    /* 4 KB, must be aligned */
int  sw_flash_write_page(uint32_t addr, const uint8_t *d, uint32_t n);
/* Writes then reads back and compares each page. 0 ok, -1 error, -2 guarded,
 * -3 verify mismatch. The range must already be erased. */
int  sw_flash_write_verify(uint32_t addr, const uint8_t *d, uint32_t n);

#ifdef __cplusplus
}
#endif
#endif /* SWIRE_H */
