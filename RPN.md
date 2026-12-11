# RPN mode

Status: **done and working on hardware [HW]** (2026-11-25). The device runs `k733_rpn.bin`.
All five build steps are finished. SEND works in RPN mode, and the PC-mode keymap has been checked.
Saving RPN on/off to flash (added later on 2026-11-25) is **confirmed on hardware [HW]**: RPN mode comes back after unplugging.

## Behaviour (as built in `k733_rpn.bin`)

- **Entry:** RPN lives inside CAL mode. A short click on the knob opens the menu; `rPn on/oFF` there toggles RPN.
  A long press still toggles the stock backlight-adjust mode, and in that mode the knob works exactly as stock.
  In PC mode the knob is untouched.
- **Menu** (turn the knob to move, the lit separator shows the position, click to choose):
  `rPn on/oFF` · `nEG` (change the sign of the entry or of X) · `SUUAP` (swap X/Y) · `roLL` (roll down: X goes to the bottom) · `CLr` · `ESC`.
  `rPn on/oFF` keeps the menu open so you can see the change; every other item closes it.
- **Persistence:** the `rPn on/oFF` choice is saved to flash and survives unplugging. CAL/PC mode already persists in stock,
  so a pad left in RPN mode comes back in RPN mode. The stack itself is RAM only and starts empty after power-up.
  In stock calculator mode (RPN off), any calculator key also closes the menu.
- **X is the number being typed** (classic HP style, no separate entry line). Digits are written into X as you type,
  with HP stack lift: after a result, the first digit pushes the result up to Y and starts a new X; after Enter,
  the first digit replaces X (Enter already copied it into Y). So `5 Enter 3 +` = 8 with nothing left over.
- **Keys in RPN mode** (read from the stock calculator's key FIFO):
  | Key | While typing X | Not typing |
  |---|---|---|
  | digits, `.` | append (at most 10 digit cells) | start a new X (lift, or replace X right after Enter) |
  | Enter | copy X into Y; next digit replaces X | same (DUP); when scrolled: PICK that level to X |
  | `+ - * /` | Y op X | Y op X |
  | Backspace | delete a character; deleting the last one puts X back as it was | DROP |
  | AC | put X back as it was before typing | clear the stack |
  | `00` | finish X, then swap X/Y | swap X/Y |
  | 0xF0 / 0xF1 | √X / X% | √X / X% (no key on the pad sends these yet) |
- **Knob turn (menu closed):** scrolls the stack. The display shows `N value`, with the level number on the left and its value
  on the right, numbered from Y = 1 so it matches the separators. The separator for that level blinks every 0.4 s. Any key returns to X. With RPN off, the knob turn is volume, as stock.
- **SEND** (top-row middle key) types what is on screen: X (as typed, while typing) or the scrolled level, e.g. `-12.5`.
  Nothing is typed after an error, on an empty stack, or when the screen shows `oF`.
  Turning RPN off disarms SEND, so it won't type a leftover RPN value.
  SEND uses the stock typer, which sends **number-row** key codes (DECOMP §7.5). This is deliberate:
  it types correctly whatever the host's Num Lock state, but it depends on the host's keyboard layout.
- **Display:** up to 10 digits and up to 6 decimals (stock `%f`), rounded to fit. `oF` means the value is too big to show,
  and `_` means the stack is empty. Errors stay on screen until the next key: `Err 1` too few arguments, `2` divide by zero,
  `3` stack full, `4` memory guard tripped (stack cleared), `5` square root of a negative number.
- **Separators:** count the values beneath X, one each: separator 1 = Y, 2 = Z, and so on; 1–6 lit are exact, all 7 lit means 7 or more.
  X itself is always the number on the display, so the count only changes when the stack does (Enter lights the next one;
  typing after a result lights it as the result moves to Y). While scrolling to level N, separator N blinks (separator 7 for N ≥ 7).
  (History: log depth gauge → linear count including X, which made separator 1 redundant → count beneath the display with a
  separate entry line, which made the count jump when typing started and scrolling off by one → this.)
- **Num Lock key:** does nothing in CAL mode, so the host's Num Lock state is left alone. In PC mode it sends Num Lock (0x53) as stock.
- **PC mode** sends keypad usages for every digit and operator: KP 0–9, KP `.`, and KP `/ * - +` and Enter.
  The exceptions are Backspace (0x2A), AC (sends Esc) and the Num Lock key (0x53). The keymap is unchanged from stock (DECOMP §4.1).
  The `00` key sends a single comma (usage 0x36, the main-keyboard `,`, so its character depends on the host layout); stock sent KP 0 twice.

## Stack and RAM

- The 64 B state block is at `0x847460` (magic `RPN5`; `no_lift`, `entry_lifted` and `entry_saved` hold the HP stack-lift state); `nv_off` at +48 holds the flash offset of the newest settings record.
- The state block is followed by up to **200 doubles** at `0x8474A0` and a guard word at `0x847AE0`.
  The main stack is above that: 1 308 B, three times its measured peak of 428 B (DECOMP §7.4). The guard word is checked on every key.
- RAM state is set up on the first main-loop pass when the magic word is missing (e.g. after power-up): empty stack, and
  RPN on/off read back from flash.

## Settings in flash

- Sector **0x60000** (blank and unreferenced by stock, outside the factory-reset range; DECOMP §8.3), written with the stock
  record-log helpers `nv_find_last` 0xEF14 and `nv_append` 0xEE88: the same mechanism that saves the stock lighting setting.
- Record (16 B): magic `RPS1`, `rpn_on`, 10 reserved bytes (0), checksum. A torn or invalid newest record is ignored
  (RPN starts off) and the sector is erased on the next save.
- Written only when `rPn on/oFF` is chosen. 240 records per erase, so flash wear is not a concern.
- A factory reset or a reflash to stock does not clear it. Stock never reads 0x60000, so a leftover record does no harm.
- Stock code does the maths: `calc_apply` 0xE234, `strtod` 0xE83C, `sprintf("%f")` 0x1455C.
- The display is an overlay that is laid over the wire buffer on every firmware refresh, so the charging animation can't wipe it.

## Hooks

| What | Where | How |
|---|---|---|
| Knob click | special-key table slot 0x1DB24 (code 0x4A) | pointer → `stub_knob_click` |
| Num Lock key | special-key table slot 0x1DB20 (code 0x49) | pointer → `stub_numlock` (`keys.S`): exit via 0xFC32 in CAL mode, else stock 0xFDAA |
| Knob turn | 0xC41C / 0xC464 in the encoder decoder | `bl stub_turn_cw/ccw` (replaces an ldr+ldrb pair) |
| Display send | 0x9754 in display_refresh | `bl rpn_disp_send` (lays the overlay over the wire buffer) |
| Calculator task | 0x196E, 0x197C, 0x1982 in the main loop | `bl rpn_calc_task` (runs the stock calculator when RPN is off) |
| Refresh pre-pass | 0x96E6 in display_refresh | `bl rpn_refresh_pre` (blink tick) |
| `00` key | 0x10404, 0x1040A in the HID key handler (its two `bl calc_on_key(0x62)`) | `bl rpn_key00_first/second`: in RPN mode the first queues synthetic code 0xF5 (swap) and the second does nothing; otherwise both call stock 0xF658 |
| PC-mode `00` | 0xFDBE, 0x12092 | byte patches: the press/release counter starts at 2 instead of 4, and the usage sent is 0x36 (`,`) instead of 0x62 (KP 0) |
| SEND | none | `rpn.c` writes the stock SEND buffer 0x8467B8 and sets the ready flag 0x847017 (skipped while a SEND is typing) |

The added code sits at 0x1EB20 and grows `firmware_size` from 0x1EB14 to 0x1F9B4 (3 744 B added).

## Source files (`patches/`)

| File | Role |
|---|---|
| `build.py` | Compile, convert Thumb → TC32, install the hooks, fix the size and CRC, and check that only the intended bytes changed. `python patches/build.py rpn` → `k733_rpn.bin` |
| `fw.h`, `calc.S`, `stub.S`, `turn.S`, `keys.S` | Stock addresses; bindings to stock routines; knob-click, knob-turn and Num Lock stubs |
| `rpnmem.h` | RAM layout (state struct, stack, guard word) |
| `overlay.c/.h` | Display overlay (menu and RPN kinds) and the `rpn_disp_send` hook |
| `rpn.c/.h` | The RPN engine: keys, stack, formatter, error codes, gauge, blink, SEND |
| `menu.c` | Knob menu and knob routing |
| `nv.c/.h` | Settings record in flash sector 0x60000 (load at init, save on change) |
| `census.c`, `ramtest.c`, `stacktest.c` | Steps 1–2 test patches (kept to reproduce the measurements) |

Flash with `python tools/ota_reflash.py k733_rpn.bin`. To restore stock, run `python tools/ota_reflash.py k733_flash.bin` (HANDOFF §2.4).

## Build order (history)

1. **Segment census** (`k733_census.bin`): done. The injected code ran on hardware and mapped every display bit (DECOMP §7.3).
2. **SRAM survey** (`k733_ramtest.bin`, `k733_stacktest.bin`): done. It found the I-cache at 0x845400 and a stack peak of 428 B, so the RPN stack was placed at 0x847460.
3. **Knob-click menu** (`k733_menu.bin`): done. The first version closed within a second because the charging animation repainted the display.
   The overlay hook at 0x9754 fixed it.
4. **RPN engine**, plus 5. **knob scrolling and the separator gauge**: built together as `k733_rpn.bin`. SEND support was added after the first hardware test.

## Census sequence (step 1)

Bit index `i = byte*8 + bit` over the 13-byte wire buffer (`wire[0]` = 0x846CE4, sourced from 0x846D3C;
`wire[2..12]` = digit shadow 0x847034..). 104 bits.

1. SYNC: all on 0.8 s · off 0.4 s · all on 0.8 s · off 0.8 s
2. mod-3 group: 3 frames, frame r lights the bits with `i % 3 == r`
3. mod-5 group: 5 frames · mod-7 group: 7 frames
4. SYNC again

Each frame is lit for 0.5 s and dark for 0.15 s, with 0.6 s of darkness between groups. Every segment lights exactly once per group,
so `(i%3, i%5, i%7)` identifies `i` uniquely (CRT, 105 ≥ 104). Total ≈ 17 s.
The video was decoded by aligning frames on the key edges at the bottom of the frame (brute-force NCC), refining the display region by ±8 px,
then thresholding adaptively per blob (`patches/census_decode.py`).
