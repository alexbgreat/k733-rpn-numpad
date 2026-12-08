# Telink SWire probe on a Pico 2 W

An SWire (SWM master) implementation for RP2040/RP2350, written to dump firmware
from the eVision **VS11K34A** in a Redragon K733 COVE numpad.

**The VS11K34A is a rebranded Telink TLSR8270** (TC32 core) — per the eVision
rebrand table in [scholzri/rainy75-zmk](https://github.com/scholzri/rainy75-zmk)
`docs/evision-platform.md`, sourced from the SonixQMK Mechanical Keyboard
Database. eVision (VID `0x320F`) is a Shenzhen turnkey design house that
rebrands silicon from several vendors: Sonix SN32F for its ARM parts, WCH CH555L
for 8051, Telink for wireless.

That makes it **827x, not 826x**, which sets `ADDR_BYTES = 3`. Only TLSR826x
uses the 2-byte SWire address — that is precisely what pvvx's `-u/--u2b` flag
selects. Do not infer the sub-family from memory size: TLSR8269F512 and
TLSR8270F512 are both 32 KB SRAM / 512 KB flash.

And it means the open-source tooling applies. The rainy75-zmk project is stuck
with a €22 Telink EVK because its board is the *unmarked* TLSR9511 (RISC-V B91),
for which, in its words, there are no open-source SWS tools — "pvvx/TLSRPGM,
telinkdebugger, TlsrComProg are all TLSR82xx". The 8270 is TLSR82xx, so all of
them are on the table here.

| File | What it is |
|---|---|
| `swire.pio` | PIO waveform generator + wire sampler (reference; `src/swire.c` carries it hand-assembled). Two instructions. |
| `src/swire.c` | Cell codec, frame layer, activation sequence, flash read via the target's MSPI controller. |
| `src/swire.h` | API and board pin numbers. |
| `src/main.cpp` | Probe firmware: activation, stride sweep, chunk-confirmed flash dump over USB serial. |
| `platformio.ini` | PlatformIO build for the Pico 2 W (arduino-pico core). |
| `test_codec.py` | Native round-trip test of the codec against a simulated slave. No hardware needed. |
| `tools/capture.py`, `tools/capture5.py` | Host side: capture a dump from the probe, and the multi-pass byte-for-byte check. |

```powershell
python -I test_codec.py
```

## Hardware: Raspberry Pi Pico 2 W

![K733 main board with the unpopulated 3-pin header boxed in red](board_pins.png)

*The K733 main board. The unpopulated 3-pin header in the bottom-right corner is boxed in red.*

> **Pinout not documented.** The exact assignment of these three pins wasn't recorded
> during the dump. **Ground** is easy to spot: its pad has a star-shaped (thermal relief)
> pattern where it joins the surrounding ground plane. **SWS** is believed to be the pin
> next to it, but that wasn't written down at the time. Check with a multimeter before
> you connect anything: ground has continuity to the USB shield or the GND of a test point.

```
GPIO2 ---------------- target SWS pad   <- the SWire pin (PICO_SWS_PIN)
GPIO3 --[1 kΩ]-------- target SWS pad   <- external pull-up, driven from a GPIO (PICO_PULLUP_PIN)
GND ------------------ target GND       <- keep this short and solid
```

Pin numbers are in `src/swire.h`. Drive the pull-up from a GPIO rather than tying
it to 3V3, so it can go high-impedance while the target is unpowered. Otherwise it
leaks current into the dead target through the SWS pad's ESD diode. The internal
RP2350 pull-up is far too weak for a 222 ns unit, so it has to be external. The
successful dump used a 1 kΩ resistor here.

A solid ground return and firm contact on the SWS connector mattered more than
anything else. Both faults showed up as bursty, chunk-sized corruption that got
worse as a session ran (see *Dump verification* below).

### Why 144 MHz

`platformio.ini` sets `board_build.f_cpu = 144000000L` so the PIO divider for a 222 ns
unit is exactly 16.0. At the stock 133 MHz it is 14.76, and the fractional
divider adds about 7.5 ns of jitter per unit (~3%). It works either way; the
integer divider just removes a variable while bringing the bus up.

## The protocol is not what the documentation says

Telink's own datasheet excerpt (preserved in `pvvx/TLSRPGM/TelinkSWire`) says
*"one unit low + four units high = 0, four low + one high = 1"* and *"nine bits
per byte"*. Real silicon disagrees. What follows is from a logic-analyser
capture of a working session, via `MostEmpire/telink-opensource-debugger`:

| | Actual behaviour |
|---|---|
| Cell | **7 units**; `'0'` = 2 units low then high, `'1'` = 5 units low then high |
| Unit | ~222 ns → cell 1.555 µs → ~643 kbit/s (Telink claim 2 Mbps is reachable) |
| Byte | **10 cells**, master *and* slave: cmd bit, 8 data bits MSB-first, end cell (encoded as a `'0'`) |
| cmd bit | 1 only for START (`0x5A`) and STOP (`0xFF`) |
| Frame | `START │ addr[N] big-endian │ RW │ data… │ STOP` |
| RW | `0x00` write, `0x80` read (bit 7 = read, bits 6..0 = slave ID) |
| Address width | **3 bytes on TLSR825x, 2 bytes on TLSR826x** |

Check the address width first. It is one `#define` (`ADDR_BYTES`), and getting it
wrong produces total silence rather than degraded reads. pvvx exposes the same
thing as `-u/--u2b`, and Telink's old TLSR8266 doc saying "16-bit address"
corroborates the 2-byte case.

## Why PIO instead of SPI

Both reference implementations fake SWire with SPI + DMA: MOSI generates the
waveform, MISO samples the line, and a 750 Ω series resistor lets the slave
back-drive a push-pull MOSI. That resistor exists only because SPI cannot
tri-state.

PIO can. One pin, true open-drain, two instructions:

```
.wrap_target
    out pindirs, 1      ; 1 -> drive low (output latch parked at 0), 0 -> release
    in  pins, 1         ; sample what the wire is REALLY doing
.wrap
```

Two cycles per unit, DMA in both directions, `shift_right` + threshold 32 on both
so unit *k* is bit *k* of word *k*/32 symmetrically. Sampling the real line rather
than our own intent means one capture holds both the echoed header and the
slave's reply — and self-test needs no loopback resistor, because we sample the
pin we drive.

## Four traps

1. **A read must be clocked by the master.** For each response byte, drive that
   byte's *first* cell as a `'0'` and release the wire for the remaining nine.
   Leave the window idle — the obvious reading of the spec — and the target
   never drives anything at all.
2. **The slave replies on its own oscillator.** A fixed threshold reads its
   `'1'` bits as `'0'`. Derive the threshold per byte from the slave's observed
   cell period (`period/2`), skipping cell 0 since the master drove that one.
3. **Reads are only trustworthy with the core stalled.** With it running, bytes
   come back bit-shifted — the chip ID itself does. Anything read before
   activation succeeds is noise, not evidence.
4. **The per-byte stride is a function of the slave's clock, not 10 cells.**
   The reference value of 10 is correct only while the slave's cell is ≈7 units.
   Swept in `test_codec.py`:

   | slave cell period (units) | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
   |---|---|---|---|---|---|---|---|
   | minimum master stride | 9 | 10 | 11 | 12 | 13 | 15 | 16 |

   Rule: `SLAVE_CELLS >= 1 + ceil(9 * slave_period / 7)`. The failure signature
   is distinctive — **first response byte correct, everything after it
   garbage**, or the decoder runs out of cells. Widen `SLAVE_CELLS` before
   suspecting the wiring.

## Bring-up order

1. **Self-test with no target.** Build a read frame, decode the echo, check
   `echo[0] == 0x5A`. Validates PIO clkdiv, encoder and decoder together.
2. **Power control.** The probe must own the target rail: the activation window
   is the moment after power-up, before firmware reconfigures the SWS pad as a
   GPIO. A GPIO cannot sink a keyboard, so use a P-MOSFET high-side switch —
   gate to 3V3 through 10 k, a GPIO pulls it low to conduct, so the FET stays
   off while the Pico is unprogrammed or mid-boot. On the way *down*, tri-state
   the SWire pin **before** cutting power, or you source current into the dead
   target through its SWS pad's ESD diode.
3. **Activation.** Power off → 80 ms for the rail to discharge → power on with no
   settle delay → immediately spam `write 0x05 → 0x0602` (stall the core), i.e.
   `5A │ 00 06 02 │ 00 │ 05 │ FF`. Interleave a 2-byte read of `0x007E` every 32
   frames and stop when `echo[0] == 0x5A`. Do it all on the Pico — the window may
   not still be open a USB round trip later. `0x5562` = TLSR8253.
4. **Flash, through the target's MSPI controller.** Per chunk:
   `CTRL(0x000D)=0x00` (CS low) → `0x00B3=0x80` (pin the FIFO to the data
   register) → write `{0x03, a>>16, a>>8, a}` to `DATA(0x000C)` → `CTRL=0x08`
   (RD) → read `want+1` bytes → `0x00B3=0x00` → `CTRL=0x01` (CS high).
   **Discard the first byte, it is stale.** And each chunk must be its own
   complete READ transaction at its own address — a second SWire frame inside
   one CS-low window is *not* a continuation; the MSPI advances a byte during
   the address phase and never returns it, so a byte goes missing at every
   boundary (measured: frame 0 yields offsets 0–119, frame 1 restarts at 121).

Expect ~10–20 s for 512 KB at 643 kbit/s. The RP2350's 520 KB of SRAM allows far
larger chunks than the STM32 ports manage, so this is wire-bound rather than
round-trip-bound.

## After the dump

TC32 is essentially a clone of the 16-bit ARM9 Thumb instruction set (ELF machine
type 58).

- `rgov/Ghidra_TELink_TC32` — disassembles, but implements **no p-code, so there
  is no decompiler**. Several years stale; see PR #1 for disassembly fixes.
- `goyamamoto/tc32-devtools` — builds and emulates TC32 with mainstream clang,
  and ships a TC32 ↔ Thumb opcode mapping table.
- Telink's B85m SDK register headers import into Ghidra's Data Type Manager.

Expect to read assembly, not C, for firmware juggling USB HID, BLE, a
proprietary 2.4 GHz stack, RGB, a rotary encoder and a 10-digit segment LCD. The
dump's realistic value is a restore image plus the key-matrix pin map.

## Licence

The protocol *facts* above are not copyrightable, but both reference projects
(`pvvx/TLSRPGM`, `MostEmpire/telink-opensource-debugger`) are **GPL-2.0-only** —
lift their decoder verbatim and you inherit that. The code here is an
independent implementation written from the documented behaviour.

## Sources

- <https://github.com/MostEmpire/telink-opensource-debugger> — the
  logic-analyser-verified spec and the MSPI flash sequence
- <https://github.com/pvvx/TLSRPGM> and
  <https://github.com/pvvx/TLSRPGM/tree/main/TelinkSWire> — SWM/SWS notes,
  Telink's original register table
- <https://github.com/pvvx/TlsrComProg825x> — UART-only variant (8251/8253/8258)
- <https://github.com/rgov/Ghidra_TELink_TC32>,
  <https://github.com/goyamamoto/tc32-devtools>

## Dump verification (2026-11-24)

The image in `k733_flash.bin` is byte-for-byte reproducible. Six independent
captures agree on all 524,288 bytes with zero disagreement: five consecutive
confirmed passes in one session, plus one from a separate session with its own
activation and power-up. `tools/capture5.py` performs that comparison.

Why this mattered: **landmark bytes are not evidence of a good dump.** `KNLT`,
the 7-segment font table and the USB VID were all intact in images that were
~30% corrupt, because a 2-10 byte marker easily survives a few-percent chunk
error rate. They prove the MSPI addressing is right, nothing more. The tests
that actually discriminate are:

- the erased region above the firmware, where every 128-byte chunk must be
  exactly 128 x 0xFF, giving a direct error-rate measurement -- but note it has
  a false-positive floor, because high flash legitimately holds non-volatile
  data (see the map below);
- the duplicated NV slots at 0x74000 and 0x7A000, which are byte-identical and
  cannot be produced by random corruption;
- the keymap at 0x46000, which decodes to the real numpad layout in physical
  order (22 valid HID usage codes in 128 bytes);
- whole-image agreement across repeated captures.

Two faults were electrical, not logical, and both presented as bursty
chunk-sized corruption that worsened as a session ran (~7% chunk error rate
rising to ~35%): a weak ground return, and insufficient tension on the SWS
connector. After both were fixed, retries *fell* over a session (243 -> 14
across five passes) and pass times held flat, which is the signature that
distinguishes a mechanical contact problem from protocol mistuning.

Incidental but useful: the two sessions acquired at different strides (12 and
14) and produced identical data, which confirms the stride rule is correct
rather than coincidentally tuned.

### Flash map

| Region | Contents |
|---|---|
| `0x00000`-`~0x20000` | code; entry at **0x0020** (0x0000 is a `tj` branch, not a vector) |
| `0x1C78C` | 7-segment font, digits 0-9 (`3F 06 5B 4F 66 6D 7D 07 7F 6F`) |
| `0x1D204`, `0x1DB30`, `0x1DB90` | USB HID report descriptors |
| `0x1E8C1` | USB VID 0x320F |
| `0x40000` | config record log (`AA 55` magic) |
| `0x41000` | lighting / mode state record log |
| `0x46000` | keymap table |
| `0x74000`, `0x76000`, `0x7A000` | MAC / pairing slots (0x74000 and 0x7A000 duplicate) |
| `0x79000` | wireless connection-state record log |

Memory map for a disassembler: FLASH `0x0`, registers `0x800000` (volatile),
SRAM `0x840000`. See `GHIDRA.md` (in this folder) for the TC32 decompiler route.
