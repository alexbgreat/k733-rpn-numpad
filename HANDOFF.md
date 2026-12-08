# K733 firmware — handoff

Redragon **K733 COVE** tri-mode wireless mechanical numpad with a 7-segment LED
calculator. MCU: eVision **VS11K34A = Telink TLSR8270** (TLSR827x / B87 family),
**TC32** core (ARM Thumb-1 with the top 5 bits of each 16-bit halfword permuted).
USB **VID 0x320F PID 0x509D**.

Goal: add an **RPN calculator mode**, and ideally VIA-style key remapping, by
**patching the stock firmware** (not replacing it with ZMK — see `docs/ZMK.md` for
why that path loses the display and calculator and isn't ready for this chip).

This file is the operational entry point. It covers, in order:
1. what the firmware analysis established, and where the detail lives;
2. the OTA flashing procedure, as proven on hardware.

Everything below marked **[HW]** was demonstrated on the real device; **[A]** is
from static analysis only. When a static-analysis doc disagrees with a **[HW]**
fact here, the **[HW]** fact wins (the disassembly was done before the hardware
runs and some of its guesses were wrong — see "Corrections" at the end).

---

## 0. Current status

| Capability | State |
|---|---|
| Read flash (SWire, Pico 2 W probe) | **Proven.** `k733_flash.bin`, verified byte-for-byte across 6 captures. |
| Decompile TC32 | **Proven.** Tooling in `analysis/`; map in `analysis/DECOMP.md`. |
| Build a valid modified image | **Proven.** CRC algorithm known (section 2.2). |
| Flash over USB OTA | **Proven.** Full golden reflash + a modified-image reflash both booted. |
| Modified firmware runs | **Proven [HW].** Product string changed to `RPN Numpad` and the device booted with it. |
| SWire *write* (flash-back recovery) | Coded (`sw_flash_*` in `src/swire.c`), **not executed**. Deliberately left untested until/unless a USB brick forces it. |
| Injected code runs | **Proven [HW].** Code appended at 0x1EB20 (size field grown), hooked by pointer swaps and `bl` rewrites (`patches/build.py`). |
| RPN mode | **Done [HW].** `k733_rpn.bin`: knob menu, 200-level double stack, knob scrolling, separator depth gauge, SEND. See `RPN.md`. |

The device currently runs **`k733_rpn.bin`**: the `RPN Numpad` product string plus
the RPN mode (`RPN.md`). Reflash `k733_flash.bin` to restore the exact stock image
at any time (section 2.4).

---

## 1. Firmware analysis

### 1.1 Where the detail lives

| Doc | Contents |
|---|---|
| `analysis/DECOMP.md` | Calculator / display / keyscan map. The main analysis. §7 has the hardware-measured segment map, SRAM map, knob, special keys and SEND typer. |
| `RPN.md` | The RPN mode as built: behaviour, RAM layout, hooks, source files. |
| `docs/segment-map.html` | Annotated display segment map (from the census video). |
| `analysis/OTA.md` | Static disassembly of the OTA/report-5 handler. **Pre-hardware; read section 2 here and the "Corrections" note first.** |
| `docs/GHIDRA.md` | How to get a real TC32 decompiler (aleph-void/Ghidra-Rare prebuilt extension) + load settings. |
| `docs/ZMK.md` | Whether to use ZMK instead. Verdict: no, for this goal. |
| `analysis/tc32ann.py` | TC32 disassembler (inverse-permute halfword → Capstone Thumb). Use this, **not** `tc32dis.py` (fuses halfword pairs). |
| `analysis/disasm_full.txt` | Full listing, pre-generated. |

### 1.2 Memory map

- FLASH memory-mapped at **0x00000000**, so file offset == address in `k733_flash.bin`.
- Peripheral REGISTERS at **0x800000** (treat as volatile).
- SRAM at **0x840000**, 32 KiB (ends 0x848000).
- Code occupies **0x0–~0x1EB14**; `0x1EB14–0x1FFFF` is free (erased 0xFF) inside slot A.
- Entry point **0x0020** (0x0000 and 0x0010 are `tj` branches, *not* a vector table). IRQ handler at **0x01D0**.

### 1.3 Flash regions (from the dump)

| Region | Contents |
|---|---|
| `0x00000–0x1EB13` | Slot A firmware image. `KNLT` marker at 0x8. `firmware_size` (LE32) at **0x18** = 0x1EB14. Image CRC (JAMCRC) in the last 4 bytes at 0x1EB10. |
| `0x1EB14–0x1FFFF` | Free space inside slot A (~5.4 KiB), erased. |
| `0x20000–0x3FFFF` | **Slot B** — OTA staging slot, erased. The OTA base `B` resolves here [A, consistent with HW]. |
| `0x40000` | Config record log, first record `AA 55` + VID/PID. Not `0xAA` at boot → factory reset. |
| `0x41000` | **Lighting / mode state** log (64 B records of 0x845DE8: effect, knob mode, CAL/PC). Saved on change, restored at boot. |
| `0x46000`, `0x4B000` | Keymap record logs (but see 1.6). |
| `0x50000`–`0x53000` | More settings logs (contents not identified). |
| `0x54000–0x73FFF` | **Free**: blank, no code references. RPN settings live at `0x60000`. |
| `0x74000`, `0x7A000` | MAC / pairing slots (byte-identical duplicates). |
| `0x76000` | MAC. |
| `0x79000` | Wireless connection-state log (32 B records of 0x846960). *Not* RF calibration, as earlier notes said. |

### 1.4 Calculator / display — the RPN-relevant map (all [A], from DECOMP.md)

| Thing | Address |
|---|---|
| 7-segment font, digits 0–9 (`3F 06 5B 4F 66 6D 7D 07 7F 6F`) | 0x1C78C |
| Digit renderer `*(0x84703E - pos) = font[val]` | 0x979C |
| Display update (dirty-gated) | 0x96D0 |
| ASCII→segments formatter | 0x928C |
| Segment driver (TM1637-compatible; PC0=DIO, PC1=CLK, port-C out reg 0x800593) | 0x90CC |
| Display string (write text here) | 0x846358 |
| Display dirty flag (set to repaint) | 0x846CAF |
| Calculator task | 0xE11C |
| Dispatch jump table (6 entries) | 0x1DA3C |
| Arithmetic core `calc_apply(double,double,op)` → `__aeabi_dadd/dsub/dmul/ddiv` | 0xE234 |
| Accumulator (8B) / state / pending op / result (8B) | 0x846C20 / 0x846C28 / 0x846C2C / 0x846C38 |
| Key→calc bridge / key FIFO | 0xF658 / 0x84637C |

Key facts for RPN: **arithmetic is IEEE-754 `double`** (not BCD), and the
**display is decoupled by an ASCII string** — write text to 0x846358, set the
dirty flag at 0x846CAF, and the existing renderer paints it. A new mode needs no
display-driver code. Free SRAM candidate for a stack: **0x845500–0x845C00**
(~1792 B, uninitialised, no literal refs — confirm at runtime).

### 1.5 Persistent settings (DECOMP §8)

No EEPROM: settings persist in flash as **record logs** — records appended into a 4 KiB sector, the
newest restored at boot, the sector erased only when full. The stock helpers are reusable from patch
code (main-loop context): `nv_find_last` **0xEF14**, `nv_append` **0xEE88** (plus `nv_write` 0xEE34,
`nv_read` 0xEEC0, raw erase/read/program 0x12BA0/0x12BBC/0x12BE0). The stock lighting setting already
persists this way (sector 0x41000, saved at 0x1245E, restored at 0xF288), and so does CAL/PC mode
(same record). RPN mode uses the same helpers on its own sector 0x60000 (`patches/nv.c`).

### 1.6 Open analysis questions

- **Keyscan matrix loop not located** (DECOMP 4.4). Not a blocker if an RPN toggle arrives as a key usage code.
- **Nothing found reads the keymap at 0x46000.** The identical 99 bytes are compiled into code flash at **0x1DA64**; 0x46000 may be a copy no code consults. **This threatens the VIA-remap idea** — verify before building on it.

---

## 2. OTA flashing procedure [HW]

The stock firmware is itself a Telink HID OTA receiver. No SWire needed to flash:
it runs over USB while the device is plugged in and running.

### 2.1 Transport and framing

- USB **HID report ID 5**, on **interface 1** (endpoints IN 0x82 / OUT 0x05), 33-byte output reports: 1 report-ID byte + 32 payload.
- Windows owns interface 0 (keyboard); open the report-5 collection — enumerated as usage_page 0x0001 usage 0x00 on interface 1 (the `Col05` path on this machine).
- Report layout (what `frame()` in the scripts builds), payload length `n`:
  ```
  byte 0      : 0x05            report ID
  byte 1      : n+9             length-ish fields the firmware expects
  byte 2      : 0x01
  byte 3      : n+7
  byte 4      : n+3
  bytes 5–8   : 04 52 28 00     MAGIC — firmware ignores the report if these are wrong [HW]
  bytes 9–10  : command (LE16)  OR, for a data chunk, the chunk index (LE16)
  bytes 11…   : payload
  pad to 33 with 0x00
  ```
- **Replies** [HW]: the device replies *only while in update mode* (after arm). The reply reuses the request frame with the **next expected chunk index as a LE16 at reply bytes 9–10**. After arm it is 0; after accepting chunk *i* it is *i+1*. (A reply that is byte-identical to what you sent is the **Windows echo** of the OUTPUT report, not a device reply — ignore it.)

### 2.2 Commands [HW]

| Command (LE16 at bytes 9–10) | Effect |
|---|---|
| **0xFF00** | Recognised, no flash effect, no readable reply in stock fw. Safe. |
| **0xFF01** (arm / start) | Enters update mode (**this halts the calculator** [HW]), resets the chunk counter, starts a **180 s** session timeout (erase + reboot on expiry) [A]. Replies next-index 0. The scripts also put the size at report bytes 19–22, but **the firmware ignores that** [A]: it reads the size from **chunk 1** (image offset 0x18). The size must satisfy `(size & 0xF) == 4` and `≤ 0x40000`. |
| **data chunk** | Payload = `[LE16 index][16 data bytes][LE16 CRC16-MODBUS over the 18 bytes]`. CRC lands at report bytes 27–28. Programs 16 bytes at `B + index*16`, read-back verifies, replies next-index. Send indices strictly in order from 0, and **never above `size/16`** (see 2.5). |
| **0xFF02** (commit) | Payload = `[LE16 last][LE16 (last XOR 0xFFFF)]`. **Point of no return** — writes the new slot's marker, invalidates the old, resets. Device drops off USB and reboots. |
| out-of-range / unknown command | Reboots; an out-of-range index reaches an **erase** path. Do not send blind. |

CRC16 for chunks is **MODBUS** (poly 0xA001 reflected, init 0xFFFF, no final xor) — see `crc16_modbus()` in the scripts.

### 2.2a What the device verifies during an upload [A, CRC recomputed against the images]

There is **no read or verify command**. FF00 is a no-op (its callback is never
installed), and nothing returns flash contents. The receiver does verify uploads
itself, though (`analysis/OTA.md` §8.2):

1. A CRC16 check on each chunk.
2. A **read-back compare of each chunk** after it is programmed.
3. A **whole-image CRC32** (JAMCRC, Telink `crc32_half`, table at 0x1E590) over
   chunks `0 .. size/16-1`, checked against the trailer in chunk `size/16`.
4. **Commit (FF02) is refused unless that CRC32 passed.**

Any failure makes the device erase slot B and reboot, without a reply. So
**the ack for the final chunk (next-index `size/16 + 1`) means the device has
verified the whole image.** The CRC32 covers the bytes as received; the
per-chunk read-back covers the flash side. Re-sending the last accepted index is
a safe status ping: the device ignores it and acks `last+1` again.

### 2.3 Building a modified image

1. Start from `k733_flash.bin`. Edit bytes **below `firmware_size` (0x1EB14)**, or append code past it and grow the size field (offset 0x18) — `patches/build.py` does this, placing code at 0x1EB20 and keeping `(size & 0xF) == 4` [HW].
2. **Recompute the image trailer CRC.** It is **JAMCRC** = CRC32 (poly 0x04C11DB7, reflected in/out) with **no final XOR**, i.e.:
   ```python
   import zlib, struct
   size = struct.unpack_from("<I", img, 0x18)[0]        # 0x1EB14
   crc  = (~zlib.crc32(img[:size-4])) & 0xFFFFFFFF       # == JAMCRC
   struct.pack_into("<I", img, size-4, crc)             # store LE at size-4
   ```
   The bootloader accepting our recomputed value confirms this is the algorithm [HW].
3. Before flashing, diff against golden and assert **only the bytes you intended** changed (plus the 4 CRC bytes). See the build-and-verify block that produced `k733_rpnname.bin`.

### 2.4 Flashing

```powershell
python tools/ota_reflash.py <image.bin>
```
- Default image (no arg) is `k733_flash.bin`.
- `ota_reflash.py` arms with the image's own size field, streams every 16-byte chunk, **follows the device's next-index ack, and aborts before commit if any chunk fails** — so a corrupt upload is never committed. Only after all chunks ack does it send commit.
- Takes ~16 s to stream (7858 chunks for a full image). On commit the device drops off USB; it re-enumerates within ~1 s.
- **To restore stock:** `python tools/ota_reflash.py k733_flash.bin`.
- Verify afterward by re-enumerating and checking `product_string` (and, for behavioural changes, the physical display).

### 2.5 Safety properties relied on [HW]

- **Reflashing the identical golden image is a physical no-op** wherever it lands: flash program only clears bits, and writing a byte equal to the one already there clears nothing. This makes a golden round-trip safe even if `B` were the live slot.
- A **modified** image does not get that net — changed bytes genuinely clear bits, and the commit will install whatever uploaded. A modified image that is logically broken can still brick on boot.
- **No stock command can load or run code from RAM** [A]. Data chunks only
  program flash at `B + idx*16`. The callback pointers are set only by firmware,
  and the report copies are fixed-size and in bounds. To get a USB dumper, flash
  a patched image that installs an FF00 callback at `0x8451F4` (`OTA.md` §8.5),
  or use SWire.
- **Hazard: chunk indices above `size/16` are written with no image-CRC
  tracking**, up to `B + 0xFFFF0`, and the SPI routines don't mask the address
  [A]. On a 512 KiB flash, `B + 0x60000` likely wraps to **0x0 (the live
  slot)**. A failure with `last >= 0x6000` would also make the error path erase
  through the wrap. The current scripts stop at `size/16`; keep it that way.
- The data-only product-string change was chosen as the first modified flash precisely because it cannot crash boot or disturb the OTA path. Apply the same reasoning to the next change: prefer edits that cannot take out the OTA receiver, and for injected code, hook it **late** (after USB/OTA init) and make it **return** into normal flow.

### 2.6 Gotchas [HW]

- The device must be **plugged in and running** (not SWire-stalled) to flash. A power cycle clears any half-open update session.
- `0xFF01` (and thus any flash) **halts the calculator** until reboot. Replug to restore if you abort.
- Install `hidapi`: `python -m pip install hidapi`. Do **not** run these scripts with `python -I` — it hides the user-site `hid` module.
- Windows caches some descriptors; `hid.enumerate()` did pick up the changed product string immediately, but a stale name elsewhere isn't a flash failure.

---

## 3. Scripts

Usage, expected output and troubleshooting for every tool: [tools/README.md](tools/README.md).

| Script | Purpose |
|---|---|
| `tools/ota_reflash.py <img>` | **The flasher.** Arm, ack-driven stream, abort-before-commit, commit. |
| `flasher/k733-flasher.html` | Same protocol in a single self-contained WebHID page (Chrome/Edge, open from disk). Embeds `k733_rpn.bin` + stock, so it is git-ignored. Regenerate with `python flasher/make_flasher.py` after rebuilding an image. |
| `docs/flasher/` | Public build of the same page (`python flasher/make_flasher.py --public docs/flasher`): no images bundled, the user picks a file. Served by GitHub Pages. |
| `tools/ota_probe.py` | Enumerate the 7 collections, send 0xFF00, sweep for a reply. |
| `tools/ota_control.py`, `tools/ota_control2.py` | The reboot-oracle experiments that proved the magic gate and command dispatch. |
| `tools/ota_arm.py` | Arm and read the status reply (found the reply channel). |
| `tools/ota_noop_write.py` | All-0xFF no-op chunk (can't clear a bit) — pipeline probe. |
| `tools/capture.py`, `tools/capture5.py` | SWire dump + multi-pass byte-for-byte verification. |
| `analysis/tc32ann.py` | TC32 disassembler. |
| `patches/build.py [census\|ramtest\|stacktest\|rpn] [base] [out]` | Build a code patch on top of `k733_rpnname.bin`, or a raw stock dump (renamed first; checked against stock CRC 0x8BFAD43F) → `k733_<patch>.bin` (compile, Thumb→TC32, hooks, size + CRC, changed-bytes check). |
| `patches/census_decode.py` | Decode the census video into the segment map. |
| `docs/make_segment_map.py` | Regenerate `docs/segment-map.html` from `analysis/segment_map.json`. |

Images (git-ignored, never committed; they live only in the working copy): `k733_flash.bin` (golden, stock), `k733_flash_confirmed_20261124.bin`
(dated copy), `k733_rpnname.bin` (the `RPN Numpad` modified image, base for all
patches), `k733_census.bin` / `k733_ramtest.bin` / `k733_stacktest.bin` (test
patches), `k733_menu.bin` (step 3), **`k733_rpn.bin` (current, RPN mode)**.

---

## 4. RPN mode — done

Built and proven on hardware; the full description is `RPN.md`. In short:
code is appended at 0x1EB20, the knob click is hooked via special-key table slot
0x1DB24, the knob turn at 0xC41C/0xC464, the calculator task at 0x196E/0x197C/0x1982,
and the display at 0x9754 (an overlay laid over every refresh). The RPN stack is
200 doubles at 0x8474A0, the only free SRAM (bottom of the main stack, DECOMP §7.4).

Possible follow-ups: put √/% (codes 0xF0/0xF1, already handled by the engine) on a
key; VIA-style remapping via the keymap copy at 0x46000.

---

## Corrections to `analysis/OTA.md` (pre-hardware → hardware-proven)

- `OTA.md` says the `04 52 28 00` magic gate is **"not confirmed"**. It **is** confirmed [HW]: a report with corrupted magic is ignored; with correct magic it is acted on. The compare is done against instruction immediates, which is why the literal bytes aren't in the image.
- `OTA.md` says replies are **"not established … do not assume a reply format"**. The reply format **is** established [HW]: next-expected chunk index as LE16 at reply bytes 9–10, in update mode (section 2.1).
- `OTA.md` could not pin the image CRC. It is **JAMCRC** (section 2.2) [HW].
- `OTA.md` could not locate `B`'s writer and inferred `B = 0x20000`. A full reflash + commit survived, which is consistent with `B` = spare slot 0x20000 and commit performing a proper slot swap [HW].
- `OTA.md` §8 (second static pass) found the writer of `B`: 0x14680 copies
  0x8451EC into 0x845200 when the boot-address reg 0x80063E is 0. It also
  resolved command 0's "nibble loop" as the image CRC32, and found that the size
  comes from chunk 1, not from FF01.
- `OTA.md`'s command table is otherwise a good static reference; its destructive/read-only markings for 0xFF01/0xFF02 match the hardware behaviour.
