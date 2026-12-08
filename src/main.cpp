/* Telink SWire probe + flash dumper -- Raspberry Pi Pico 2 W.
 *
 * Wiring: GP2 (pin 4) -> target SWS, GND (pin 3) -> target GND,
 *         GP3 (pin 5) -> 1k -> SWS.
 *
 * CONFIRMED ON HARDWARE (eVision VS11K34A = Telink TLSR8270, Redragon K733):
 *   addr_bytes = 3   (827x, as the rebrand table says -- NOT the 826x 2-byte form)
 *   stride     = 12  (NOT the reference implementation's 10: the target's
 *                     oscillator runs slower than ours, so its 9 free-running
 *                     cells need a wider master clock stride)
 *   ChipID     = 0x6355 as transmitted
 *   unit       = 222 ns, full speed, with the 1k pull-up fitted
 *
 * NOTE: arduino-pico builds printf WITHOUT float support -- %f prints nothing.
 * Everything here is integer-formatted deliberately.
 */
#include <Arduino.h>
#include "swire.h"

#define FLASH_LEN   (512u * 1024u)
#define CHUNK       128u

/* Known-good format, tried first so acquisition is immediate. */
#define GOOD_ADDR_BYTES  3
#define GOOD_STRIDE      12

static char bits[256];
static uint8_t chunk[CHUNK];

static void show_wire(const char *label)
{
    sw_debug_bits(bits, 120);
    Serial.printf("  %-8s %s\n", label, bits);
}

static void diagnostics()
{
    uint8_t echo[8], dummy[4];
    int p, unit;

    sw_set_format(GOOD_ADDR_BYTES, GOOD_STRIDE);   /* don't inherit the sweep's */

    Serial.println();
    Serial.println("=== Telink SWire probe (Pico 2 W) ===");
    p = sw_pin_probe();
    Serial.printf("NODE GP2: float=%d pulldown=%d pullup=%d sink12mA=%d src=%d\n",
                  (p>>4)&1, (p>>3)&1, (p>>2)&1, (p>>1)&1, p&1);
    if ((p>>1)&1)
        Serial.println("  !! cannot sink this node low -> wrong pad (rail?), not SWS");

    sw_set_unit_ns(222.0f);
    sw_square_test(32, 160);
    Serial.println("SQUARE: want 16 high, 32 low, then high:");
    show_wire("square:");

    sw_read(0x007E, 1, dummy, echo);
    Serial.printf("echo: %02X %02X %02X %02X %02X  (want 5A 00 00 7E 80)\n",
                  echo[0], echo[1], echo[2], echo[3], echo[4]);
    unit = sw_autotune();
    Serial.printf("SELFTEST: %s", unit < 0 ? "FAILED\n" : "");
    if (unit >= 0) Serial.printf("OK at unit = %d ns\n", unit);
    Serial.println("(send any character to re-run)\n");
}

/* Raw binary dump, framed by text markers. CDC is binary-safe; the host just
 * reads exactly FLASH_LEN bytes between the markers.
 *
 * WHY EVERY CHUNK IS CONFIRMED BEFORE IT IS ACCEPTED
 *
 * There is no checksum anywhere on the SWire wire, and sw_flash_read() reports
 * success whenever the frame decodes -- which it does even when the data is
 * wrong. Measured on this target, reads fail per CHUNK, not per byte: two
 * independent passes agreed on 69% of 128-byte chunks exactly, and in a chunk
 * that disagreed, a median of 81 of its 128 bytes were different. The erased
 * region above the firmware (which must be uniformly 0xFF) put the chunk error
 * rate at ~7% early in a session and ~35% later in the same session, so the
 * link also degrades as it runs.
 *
 * That shape is what makes confirmation possible. Because a corrupt read
 * differs wildly from another corrupt read, two byte-identical reads of the
 * same chunk cannot plausibly both be wrong -- agreement is strong evidence of
 * correctness, whereas a single successful-looking read is no evidence at all.
 * So each chunk is read repeatedly until two reads match byte for byte, and
 * only then written to the stream. Chunks that never confirm are filled with
 * 0xEE and counted, so a hole is always visible as a hole.
 */
static const uint8_t STRIDES[] = { 12, 15, 13, 14, 11, 16 };
#define NSTRIDE   (sizeof STRIDES / sizeof STRIDES[0])
#define MAX_TRIES 40
#define NPASS     5

/* On success `chunk` holds confirmed data. Returns reads used, or -1. */
static int confirm_chunk(uint32_t off, uint32_t n, uint8_t base)
{
    uint8_t cand[CHUNK];
    int have = 0, used = 0;

    for (int t = 0; t < MAX_TRIES; t++) {
        /* Stick with the stride that acquired; only start trying alternatives
         * once it has repeatedly failed outright. */
        uint8_t st = (t < 12) ? base : STRIDES[(t - 12) % NSTRIDE];
        sw_set_format(GOOD_ADDR_BYTES, st);
        if (sw_flash_read(off, n, chunk, n) != 0) continue;
        used++;
        if (have && memcmp(cand, chunk, n) == 0) return used;
        memcpy(cand, chunk, n);
        have = 1;
    }
    return -1;
}

static void dump_confirmed(uint8_t base)
{
    uint32_t off = 0, bad = 0, extra = 0;

    Serial.printf("DUMP BEGIN %lu\n", (unsigned long)FLASH_LEN);
    Serial.flush();

    while (off < FLASH_LEN) {
        uint32_t n = FLASH_LEN - off; if (n > CHUNK) n = CHUNK;
        int used = confirm_chunk(off, n, base);
        if (used < 0) {
            memset(chunk, 0xEE, n);      /* unconfirmable: mark, keep alignment */
            bad++;
        } else {
            extra += (uint32_t)(used - 2 > 0 ? used - 2 : 0);
        }
        Serial.write(chunk, n);
        off += n;
    }
    Serial.flush();
    Serial.printf("DUMP END unconfirmed=%lu extrareads=%lu\n",
                  (unsigned long)bad, (unsigned long)extra);
    Serial.flush();
}

void setup()
{
    Serial.begin(115200);
    for (int i = 0; i < 200 && !Serial; i++) delay(50);
    delay(400);
    sw_init(PICO_SWS_PIN, PICO_PULLUP_PIN, /*use_external_pullup=*/1);
    diagnostics();
    Serial.println(">>> REPLUG the numpad USB to open the activation window <<<");
}

void loop()
{
    static uint32_t pass = 0;
    uint8_t id[4], echo[8];

    if (Serial.available()) { while (Serial.available()) Serial.read(); diagnostics(); }

    pass++;
    /* Known-good format first for fast acquisition, then the rest as fallback. */
    for (int attempt = 0; attempt < 15; attempt++) {
        int ab, st;
        if (attempt == 0) { ab = GOOD_ADDR_BYTES; st = GOOD_STRIDE; }
        else { ab = 3 - ((attempt - 1) / 7); st = 10 + ((attempt - 1) % 7); }

        sw_set_format((uint8_t)ab, (uint8_t)st);
        int frames = sw_activate_read(64, id, echo);
        if (frames >= 0 && echo[0] == 0x5A) {
            Serial.printf("\n*** ANSWERED addr_bytes=%d stride=%d frame=%d ChipID=0x%02X%02X\n",
                          ab, st, frames, id[0], id[1]);
            for (int p = 0; p < NPASS; p++) {
                Serial.print("PASS "); Serial.print(p + 1);
                Serial.print("/"); Serial.println(NPASS);
                dump_confirmed((uint8_t)st);
            }
            while (true) { delay(5000); Serial.println("(dump complete - reset to re-run)"); }
        }
    }
    if ((pass % 10) == 0) Serial.printf("sweep %lu, no answer\n", (unsigned long)pass);
}
