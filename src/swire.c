/* Telink SWire master for RP2040 / RP2350 (Pico 2 W).
 *
 * PROTOCOL -- recovered from a logic-analyser capture of a working session,
 * NOT as documented. Telink's own TLSR8266 datasheet excerpt claims "1 unit low
 * + 4 high = 0, 4 low + 1 high = 1" and "9 bits per byte". Real silicon:
 *
 *   cell  = 7 units;  '0' = 2 units low then high;  '1' = 5 units low then high
 *   byte  = 10 cells: cmd bit, 8 data bits MSB-first, end cell (encoded '0')
 *   cmd   = 1 only for the START (0x5A) and STOP (0xFF) framing bytes
 *   frame = START | addr[N] big-endian | RW | data... | STOP
 *   RW    = 0x00 write, 0x80 read  (bit7 = read; bits6..0 = slave ID)
 *
 * Target here is an eVision VS11K34A = Telink TLSR8270, TC32 core, 827x family
 * -> 3-byte SWire address. Only TLSR826x uses 2 bytes (pvvx's -u/--u2b).
 *
 * The PIO program is hand-assembled below so this builds under PlatformIO with
 * no pioasm step. It is two instructions; see swire.pio for the source form.
 */
#include <stdint.h>
#include <string.h>
#include "pico/stdlib.h"
#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/pio.h"
#include "swire.h"

#define UNITS_PER_CELL  7
#define LOW0            2
#define LOW1            5
#define CELLS_PER_BYTE  10
#define LEAD_CELLS      2
#define SLACK_CELLS     4
#define MASTER_THR      4

#define DEF_ADDR_BYTES  3
/* Stride between the master's per-byte clock pulses in a read window. NOT the
 * same as CELLS_PER_BYTE: the slave re-anchors on each pulse then free-runs 9
 * cells on its OWN oscillator, so this must cover 9 cells at the SLAVE's rate.
 *   SLAVE_CELLS >= 1 + ceil(9 * slave_period_units / 7)
 * Simulated minimum stride vs slave cell period, in units:
 *   period  6  7  8  9 10 11 12
 *   stride  9 10 11 12 13 15 16
 * Symptom when too small: FIRST response byte correct, rest garbage. */
#define DEF_SLAVE_CELLS 10

#define MAX_UNITS   (32u * 1024u)
#define MAX_WORDS   (MAX_UNITS / 32u)

static uint32_t wave[MAX_WORDS];   /* TX: bit set = drive the wire low */
static uint32_t cap [MAX_WORDS];   /* RX: bit set = wire read high     */

static PIO   sw_pio;
static uint  sw_sm, sw_off, sw_dma_tx, sw_dma_rx, sw_pin;
static float sw_unit_ns = 222.0f;
static uint8_t sw_addr_bytes  = DEF_ADDR_BYTES;
static uint8_t sw_slave_cells = DEF_SLAVE_CELLS;

/* ---- hand-assembled PIO program -----------------------------------------
 *   .wrap_target
 *       out pindirs, 1     ; 1 = drive low (output latch parked at 0), 0 = release
 *       in  pins, 1        ; sample what the wire is REALLY doing
 *   .wrap
 * OUT = 011 | delay(5) | dest(3) | count(5); dest PINDIRS = 100, count 1
 *     = 011 00000 100 00001 = 0x6081
 * IN  = 010 | delay(5) | src(3)  | count(5); src PINS = 000, count 1
 *     = 010 00000 000 00001 = 0x4001
 * Two cycles per unit. Because we sample the pin we drive, one capture holds
 * both our echoed header and the slave's reply. */
static const uint16_t swire_instr[] = { 0x6081, 0x4001 };
static const struct pio_program swire_program = {
    .instructions = swire_instr, .length = 2, .origin = -1,
};

void sw_set_unit_ns(float unit_ns)
{
    float sm_hz = 2.0f / (unit_ns * 1e-9f);
    sw_unit_ns = unit_ns;
    pio_sm_set_enabled(sw_pio, sw_sm, false);
    pio_sm_set_clkdiv(sw_pio, sw_sm, (float)clock_get_hz(clk_sys) / sm_hz);
    pio_sm_clkdiv_restart(sw_pio, sw_sm);
    pio_sm_set_enabled(sw_pio, sw_sm, true);
}

/* ------------------------------------------------------------- encoder --- */
static inline void drive_low(uint32_t u) { wave[u >> 5] |= 1u << (u & 31); }
static inline int  smp(uint32_t u) { return (cap[u >> 5] >> (u & 31)) & 1; }

static uint32_t put_cell(uint32_t u, int one)
{
    uint32_t n = one ? LOW1 : LOW0;
    for (uint32_t i = 0; i < n; i++) drive_low(u + i);
    return u + UNITS_PER_CELL;
}

static uint32_t put_byte(uint32_t u, uint8_t v, int cmd)
{
    u = put_cell(u, cmd);
    for (int i = 7; i >= 0; i--) u = put_cell(u, (v >> i) & 1);
    return put_cell(u, 0);                 /* end cell, encoded as a '0' */
}

static uint32_t put_header(uint32_t u, uint32_t addr, uint8_t rw)
{
    u = put_byte(u, 0x5A, 1);
    for (int i = (int)sw_addr_bytes - 1; i >= 0; i--)
        u = put_byte(u, (uint8_t)(addr >> (8 * i)), 0);
    return put_byte(u, rw, 0);
}

/* ------------------------------------------------------ transfer engine --- */
static void sw_xfer(uint32_t units)
{
    uint32_t words = (units + 31u) / 32u;
    dma_channel_config rc, tc;

    if (words > MAX_WORDS) words = MAX_WORDS;
    memset(cap, 0, words * 4);

    rc = dma_channel_get_default_config(sw_dma_rx);
    channel_config_set_transfer_data_size(&rc, DMA_SIZE_32);
    channel_config_set_read_increment(&rc, false);
    channel_config_set_write_increment(&rc, true);
    channel_config_set_dreq(&rc, pio_get_dreq(sw_pio, sw_sm, false));
    dma_channel_configure(sw_dma_rx, &rc, cap, &sw_pio->rxf[sw_sm], words, true);

    tc = dma_channel_get_default_config(sw_dma_tx);
    channel_config_set_transfer_data_size(&tc, DMA_SIZE_32);
    channel_config_set_read_increment(&tc, true);
    channel_config_set_write_increment(&tc, false);
    channel_config_set_dreq(&tc, pio_get_dreq(sw_pio, sw_sm, true));
    dma_channel_configure(sw_dma_tx, &tc, &sw_pio->txf[sw_sm], wave, words, true);

    dma_channel_wait_for_finish_blocking(sw_dma_tx);
    dma_channel_wait_for_finish_blocking(sw_dma_rx);
}

/* ------------------------------------------------------------- decoder --- */
static int next_cell(uint32_t end, uint32_t *pos, uint32_t *low, uint32_t *start)
{
    uint32_t p = *pos, l = 0;

    while (p < end && smp(p)) p++;              /* seek the falling edge */
    if (p >= end) { *pos = end; return -1; }
    *start = p;
    while (p < end && !smp(p)) { l++; p++; }    /* measure the low run */
    *pos = p; *low = l;
    return 0;
}

static int sw_decode(uint32_t units, uint32_t hdr_n, uint8_t *hdr,
                     uint32_t n, uint8_t *out)
{
    uint32_t pos = 2, low, start;

    for (uint32_t i = 0; i < hdr_n; i++) {
        uint32_t v = 0;
        for (int b = 0; b < CELLS_PER_BYTE; b++) {
            if (next_cell(units, &pos, &low, &start) < 0) return -1;
            v = (v << 1) | (low >= MASTER_THR);
        }
        if (hdr) hdr[i] = (uint8_t)((v >> 1) & 0xFF);
    }

    /* The slave clocks its reply off its OWN oscillator, so a fixed threshold
     * misreads it. Derive the threshold from its observed cell period. */
    for (uint32_t i = 0; i < n; i++) {
        uint32_t lows[CELLS_PER_BYTE], starts[CELLS_PER_BYTE];
        uint32_t period = 0, thr, v = 0;

        for (int b = 0; b < CELLS_PER_BYTE; b++)
            if (next_cell(units, &pos, &lows[b], &starts[b]) < 0) return -1;
        for (int b = 2; b < CELLS_PER_BYTE; b++) {   /* skip cell 0: we drove it */
            uint32_t d = starts[b] - starts[b - 1];
            if (!period || d < period) period = d;
        }
        thr = period / 2u;
        if (!thr) thr = MASTER_THR;
        for (int b = 0; b < CELLS_PER_BYTE; b++)
            v = (v << 1) | (lows[b] >= thr);
        out[i] = (uint8_t)((v >> 1) & 0xFF);
    }
    return 0;
}

/* -------------------------------------------------------------- framing --- */
int sw_write(uint32_t addr, const uint8_t *d, uint32_t n)
{
    uint32_t u = LEAD_CELLS * UNITS_PER_CELL;

    memset(wave, 0, sizeof wave);
    u = put_header(u, addr, 0x00);
    for (uint32_t i = 0; i < n; i++) u = put_byte(u, d[i], 0);
    u = put_byte(u, 0xFF, 1);                   /* STOP */
    if (u + 64 > MAX_UNITS) return -1;
    sw_xfer(u + 2 * UNITS_PER_CELL);
    return 0;
}

/* A read must be clocked by the master: for each response byte we drive that
 * byte's FIRST cell as a '0' and release for the remaining nine. Leave the
 * window idle -- the obvious reading of the spec -- and the slave never
 * drives anything at all. */
int sw_read(uint32_t addr, uint32_t n, uint8_t *out, uint8_t *echo)
{
    uint32_t hdr_n = 1u + sw_addr_bytes + 1u;
    uint32_t u = LEAD_CELLS * UNITS_PER_CELL;

    memset(wave, 0, sizeof wave);
    u = put_header(u, addr, 0x80);
    for (uint32_t i = 0; i < n; i++) {
        put_cell(u, 0);
        u += sw_slave_cells * UNITS_PER_CELL;
    }
    u += SLACK_CELLS * UNITS_PER_CELL;
    u = put_byte(u, 0xFF, 1);
    if (u + 64 > MAX_UNITS) return -1;

    sw_xfer(u + 2 * UNITS_PER_CELL);
    return sw_decode(u, hdr_n, echo, n, out);
}

void sw_set_format(uint8_t addr_bytes, uint8_t slave_cells)
{
    sw_addr_bytes = addr_bytes;
    sw_slave_cells = slave_cells;
}

static void reg8(uint32_t addr, uint8_t v) { sw_write(addr, &v, 1); }

/* ---------------------------------------------------------- diagnostics --- */
/* Drive low for a while, release, and time the recovery. This is the number
 * that decides whether the internal pull-up is usable: it measures the real
 * RC of (pull-up) x (pad + lead + target capacitance) instead of guessing. */
int sw_measure_rise(void)
{
    const uint32_t lowb = 64, total = 4096;
    uint32_t i;

    memset(wave, 0, sizeof wave);
    for (i = 0; i < lowb; i++) drive_low(i);     /* hold low, then release */
    sw_xfer(total);

    for (i = lowb; i < total; i++)
        if (smp(i)) return (int)((float)(i - lowb) * sw_unit_ns);
    return -1;                                   /* never recovered */
}

int sw_selftest(uint8_t *echo)
{
    uint8_t dummy[4];
    /* 0x007E is the chip-id register; with no target this still exercises
     * encode -> PIO -> sample -> decode on our own echo. */
    sw_read(0x007E, 1, dummy, echo);
    return echo[0] == 0x5A ? 0 : -1;
}

int sw_autotune(void)
{
    static const float steps[] = { 222, 400, 700, 1200, 2000, 3500, 6000, 10000 };
    uint8_t echo[8];

    for (unsigned i = 0; i < sizeof steps / sizeof steps[0]; i++) {
        sw_set_unit_ns(steps[i]);
        if (sw_selftest(echo) == 0) return (int)steps[i];
    }
    return -1;
}

int sw_pin_probe(void)
{
    int r = 0;

    gpio_set_function(sw_pin, GPIO_FUNC_SIO);
    gpio_set_dir(sw_pin, GPIO_IN);

    gpio_disable_pulls(sw_pin);      sleep_ms(2); r |= gpio_get(sw_pin) << 4;
    gpio_pull_down(sw_pin);          sleep_ms(2); r |= gpio_get(sw_pin) << 3;
    gpio_disable_pulls(sw_pin);
    gpio_pull_up(sw_pin);            sleep_ms(2); r |= gpio_get(sw_pin) << 2;
    gpio_disable_pulls(sw_pin);

    gpio_set_drive_strength(sw_pin, GPIO_DRIVE_STRENGTH_12MA);
    gpio_put(sw_pin, 0); gpio_set_dir(sw_pin, GPIO_OUT); sleep_ms(2);
    r |= gpio_get(sw_pin) << 1;
    gpio_put(sw_pin, 1); sleep_ms(2);
    r |= gpio_get(sw_pin) << 0;

    gpio_set_dir(sw_pin, GPIO_IN);
    gpio_pull_up(sw_pin);
    pio_gpio_init(sw_pio, sw_pin);   /* hand the pin back to PIO */
    return r;
}

void sw_square_test(uint32_t low_units, uint32_t total_units)
{
    memset(wave, 0, sizeof wave);
    for (uint32_t i = 16; i < 16 + low_units; i++) drive_low(i);
    sw_xfer(total_units);
}

int sw_debug_bits(char *buf, int maxn)
{
    int i;
    for (i = 0; i < maxn && (uint32_t)i < MAX_UNITS; i++)
        buf[i] = smp((uint32_t)i) ? '1' : '0';
    buf[i] = 0;
    return i;
}

/* ----------------------------------------------------------- activation --- */
#define CPU_CTRL   0x0602u    /* write 0x05 -> stall the core */
#define CHIP_ID    0x007Eu    /* 2 bytes; e.g. 0x5562 = TLSR8253 */

int sw_activate_read(uint16_t frames, uint8_t *id, uint8_t *echo)
{
    for (uint16_t i = 0; i < frames; i++) {
        reg8(CPU_CTRL, 0x05);           /* 5A | 00 06 02 | 00 | 05 | FF */
        /* Interleave the probe read INTO the burst: the window that opens at
         * power-up may already be shut by the time a host round trip is done. */
        if ((i & 0x1F) == 0x1F)
            if (sw_read(CHIP_ID, 2, id, echo) == 0 && echo[0] == 0x5A)
                return i;
    }
    return -1;
}

/* ---------------------------------------------------------- flash (MSPI) --- */
#define MSPI_DATA  0x000Cu
#define MSPI_CTRL  0x000Du
#define MSPI_FIFO  0x00B3u

/* Each chunk must be its own complete READ transaction at its own address: a
 * second SWire frame inside one CS-low window is NOT a continuation, the MSPI
 * advances a byte during the address phase and never returns it. And the first
 * byte of every response is stale. */
int sw_flash_read(uint32_t addr, uint32_t len, uint8_t *out, uint32_t per)
{
    uint8_t buf[257], echo[8], cmd[4];

    if (per < 1 || per + 1 > sizeof buf) return -1;

    for (uint32_t done = 0; done < len; ) {
        uint32_t want = len - done, a = addr + done;
        int bad;

        if (want > per) want = per;
        reg8(MSPI_CTRL, 0x00);              /* CS low */
        reg8(MSPI_FIFO, 0x80);              /* keep FIFO on MSPI_DATA */
        cmd[0] = 0x03;                      /* SPI-NOR READ */
        cmd[1] = (uint8_t)(a >> 16);
        cmd[2] = (uint8_t)(a >> 8);
        cmd[3] = (uint8_t)a;
        sw_write(MSPI_DATA, cmd, 4);
        reg8(MSPI_CTRL, 0x08);              /* RD: shift data in */
        bad = sw_read(MSPI_DATA, want + 1, buf, echo);
        reg8(MSPI_FIFO, 0x00);
        reg8(MSPI_CTRL, 0x01);              /* CS high ends the transaction */

        if (bad < 0 || echo[0] != 0x5A) return -1;
        memcpy(out + done, buf + 1, want);  /* +1: drop the stale byte */
        done += want;
    }
    return 0;
}

/* ------------------------------------------------------- flash (write) --- */
/* SPI-NOR opcodes. Standard across the parts Telink pairs with these SoCs.  */
#define CMD_WREN   0x06u
#define CMD_WRDI   0x04u
#define CMD_RDSR   0x05u
#define CMD_RDID   0x9Fu
#define CMD_PP     0x02u      /* page program, 256 bytes max, no page cross */
#define CMD_SE     0x20u      /* sector erase, 4 KB                          */
#define SR_WIP     0x01u      /* status bit 0: write in progress             */
#define SR_WEL     0x02u      /* status bit 1: write enable latch            */

#define FLASH_PAGE   256u
#define FLASH_SECTOR 4096u

/* Everything at or above this holds data we cannot regenerate: the config /
 * OTA header (0x40000), the MAC (0x76000), the RF calibration (0x79000) and
 * the pairing slots (0x74000 / 0x7A000). Losing the calibration or MAC would
 * leave a radio that cannot be restored from anything we hold, so writes there
 * are refused unless the caller explicitly opts in. */
#define NV_GUARD   0x40000u
static int sw_allow_nv = 0;
void sw_flash_allow_nv(int yes) { sw_allow_nv = yes; }

/* Issue a command with no response. CS must frame the whole transaction. */
static void mspi_cmd(const uint8_t *c, uint32_t n)
{
    reg8(MSPI_CTRL, 0x00);              /* CS low  */
    reg8(MSPI_FIFO, 0x80);
    sw_write(MSPI_DATA, c, n);
    reg8(MSPI_FIFO, 0x00);
    reg8(MSPI_CTRL, 0x01);              /* CS high */
}

/* Issue a command and read n response bytes. Returns 0, or -1. */
static int mspi_cmd_in(const uint8_t *c, uint32_t cn, uint8_t *out, uint32_t n)
{
    uint8_t buf[16], echo[8];
    int bad;

    if (n + 1 > sizeof buf) return -1;
    reg8(MSPI_CTRL, 0x00);
    reg8(MSPI_FIFO, 0x80);
    sw_write(MSPI_DATA, c, cn);
    reg8(MSPI_CTRL, 0x08);              /* RD: shift data in */
    bad = sw_read(MSPI_DATA, n + 1, buf, echo);
    reg8(MSPI_FIFO, 0x00);
    reg8(MSPI_CTRL, 0x01);
    if (bad < 0 || echo[0] != 0x5A) return -1;
    memcpy(out, buf + 1, n);            /* +1: first byte is stale */
    return 0;
}

int sw_flash_id(uint8_t *id3)
{
    uint8_t c = CMD_RDID;
    return mspi_cmd_in(&c, 1, id3, 3);
}

int sw_flash_status(uint8_t *sr)
{
    uint8_t c = CMD_RDSR;
    return mspi_cmd_in(&c, 1, sr, 1);
}

/* Poll WIP until the part reports idle. Returns 0, or -1 on timeout. A sector
 * erase is the slowest operation here, typically tens of ms. */
static int flash_wait(uint32_t tries)
{
    uint8_t sr;
    for (uint32_t i = 0; i < tries; i++) {
        if (sw_flash_status(&sr) < 0) return -1;
        if (!(sr & SR_WIP)) return 0;
        sleep_ms(1);
    }
    return -1;
}

static int flash_wren(void)
{
    uint8_t c = CMD_WREN, sr;
    mspi_cmd(&c, 1);
    if (sw_flash_status(&sr) < 0) return -1;
    return (sr & SR_WEL) ? 0 : -1;      /* confirm the latch actually set */
}

int sw_flash_erase_sector(uint32_t addr)
{
    uint8_t c[4];

    if (addr % FLASH_SECTOR) return -1;             /* must be aligned */
    if (addr >= NV_GUARD && !sw_allow_nv) return -2;
    if (flash_wren() < 0) return -1;
    c[0] = CMD_SE;
    c[1] = (uint8_t)(addr >> 16);
    c[2] = (uint8_t)(addr >> 8);
    c[3] = (uint8_t)addr;
    mspi_cmd(c, 4);
    return flash_wait(2000);
}

/* One page program. Refuses to cross a page boundary, because the part would
 * silently wrap to the start of the page and corrupt data we did not name. */
int sw_flash_write_page(uint32_t addr, const uint8_t *d, uint32_t n)
{
    uint8_t c[4 + FLASH_PAGE];

    if (n == 0 || n > FLASH_PAGE) return -1;
    if ((addr % FLASH_PAGE) + n > FLASH_PAGE) return -1;
    if (addr + n > NV_GUARD && !sw_allow_nv) return -2;
    if (flash_wren() < 0) return -1;
    c[0] = CMD_PP;
    c[1] = (uint8_t)(addr >> 16);
    c[2] = (uint8_t)(addr >> 8);
    c[3] = (uint8_t)addr;
    memcpy(c + 4, d, n);
    mspi_cmd(c, 4 + n);
    return flash_wait(200);
}

/* Write and prove it: every page is read back and compared before moving on,
 * so a failure is reported at the page that failed rather than discovered
 * later in a whole-image diff. Caller must have erased the range first. */
int sw_flash_write_verify(uint32_t addr, const uint8_t *d, uint32_t n)
{
    uint8_t back[FLASH_PAGE];

    while (n) {
        uint32_t room = FLASH_PAGE - (addr % FLASH_PAGE);
        uint32_t k = n < room ? n : room;
        int r = sw_flash_write_page(addr, d, k);
        if (r < 0) return r;
        if (sw_flash_read(addr, k, back, k) < 0) return -1;
        if (memcmp(back, d, k) != 0) return -3;     /* wrote, but mismatched */
        addr += k; d += k; n -= k;
    }
    return 0;
}

/* --------------------------------------------------------------- init ----- */
void sw_init(uint sws_pin, uint pullup_pin, int use_external_pullup)
{
    pio_sm_config c;

    sw_pin = sws_pin;
    sw_pio = pio0;
    sw_sm  = pio_claim_unused_sm(sw_pio, true);
    sw_off = pio_add_program(sw_pio, &swire_program);
    sw_dma_tx = dma_claim_unused_channel(true);
    sw_dma_rx = dma_claim_unused_channel(true);

    /* Park the output latch LOW before the pin can ever be an output, so
     * "pindir = out" always means "drive low" and never "drive high into a
     * target that is pulling the line down". */
    pio_sm_set_pins_with_mask(sw_pio, sw_sm, 0, 1u << sws_pin);
    pio_sm_set_consecutive_pindirs(sw_pio, sw_sm, sws_pin, 1, false);
    pio_gpio_init(sw_pio, sws_pin);

    /* Running without an external resistor: the RP2350 internal pull-up is
     * ~50-80k, which into pad + lead capacitance gives a rise far slower than
     * a 222 ns unit. That is not fatal -- it just means the unit has to grow.
     * sw_measure_rise() reports the real figure and sw_autotune() picks a unit
     * that works. Fit a 1k and you get the full 643 kbit/s back. */
    gpio_pull_up(sws_pin);

    if (use_external_pullup) {
        gpio_init(pullup_pin);
        gpio_put(pullup_pin, 1);
        gpio_set_dir(pullup_pin, GPIO_OUT);
    }

    c = pio_get_default_sm_config();
    sm_config_set_wrap(&c, sw_off, sw_off + 1);
    sm_config_set_out_pins(&c, sws_pin, 1);
    sm_config_set_set_pins(&c, sws_pin, 1);
    sm_config_set_in_pins(&c, sws_pin);
    sm_config_set_out_shift(&c, true, true, 32);   /* shift_right, autopull 32 */
    sm_config_set_in_shift(&c,  true, true, 32);   /* shift_right, autopush 32 */
    pio_sm_init(sw_pio, sw_sm, sw_off, &c);
    pio_sm_set_enabled(sw_pio, sw_sm, true);

    sw_set_unit_ns(sw_unit_ns);
}
