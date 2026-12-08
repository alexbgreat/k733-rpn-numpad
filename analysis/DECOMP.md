# K733 COVE firmware analysis — calculator / display / keyscan

Target: `k733_flash.bin` (512 KiB, Redragon K733 COVE numpad, eVision VS11K34A =
Telink TLSR827x, TC32 core). File offset == address (FLASH @ 0x0, REG @ 0x800000,
SRAM @ 0x840000).

Everything below is derived by decoding bytes out of this image with the scripts in
this folder. Claims are tagged **[V]** = verified by reading the decoded instructions,
or **[I]** = inference (reasoning on top of verified decode). The dump itself was
never modified; it is only ever opened read-only.

## Files in this folder

| File | Purpose |
|---|---|
| `tc32dis.py` | permutation table + TC32→Thumb transcoder + plain disassembler |
| `tc32ann.py` | annotated disassembler (resolves PC-relative literals, tags REG/SRAM/FLASH) — **the tool to use** |
| `scan.py` | literal-word hunt, BL/`tjl` call-graph extraction, caller lookup, register census |
| `disasm_full.txt` | annotated disassembly of 0x00000–0x20000 |
| `bl_edges.txt` | all 2198 decoded `tjl` (BL) edges in the code region |
| `calc_d700.txt`, `keys_a900.txt`, `keyscan.txt` | working dumps of specific regions |

Capstone 5.0.7 was installed into a throwaway venv in the session scratchpad (the
system Python is not writable); run the scripts with that interpreter, e.g.

```
<scratchpad>\venv\Scripts\python.exe -I analysis\tc32ann.py k733_flash.bin 0xe234 0xf0
```

---

## 1. Disassembler — sanity check **PASSED** [V]

Method is exactly as briefed: inverse-permute the top 5 bits of each 16-bit halfword,
then disassemble as ARMv4T Thumb with Capstone. Table taken from
`common/tc32isa.py` of `goyamamoto/tc32-devtools` (Apache-2.0); it is a valid
permutation (all 32 values present exactly once — asserted at import time).

```
00000000  0e 80       b        #0x20          <- reset
00000010  de 80       b        #0x1d0         <- IRQ
000001d0  00 65       push     {lr}           <- IRQ prologue
000001d2  ff 64       push     {r0, r1, r2, r3, r4, r5, r6, r7}
000001d4  6bd8        .hword 0x6bd8  ; tc32-only (treti/tmcsr/tmrss class)
```

All three required checks pass. The IRQ handler at 0x1D0 is textbook
(`push {lr}` / `push {r0-r7}` / save CPSR via the TC32-only halfword at 0x1D4 /
save r8-r12 / `bl 0x1768` / restore / `treti`), which is strong independent
corroboration that the permutation is right.

**One correction I had to make, worth knowing about.** Capstone in Thumb mode will
happily fuse two unrelated halfwords into a 32-bit Thumb-2 instruction, which TC32
does not have. At 0x1940 that produced a bogus `cdp2 p0, #9, c15...` and hid a real
`bl 0x96d0`. `tc32ann.py` now rejects any 4-byte decode that is not a genuine
`tjl` halfword pair (hi 0xF000–0xF7FF + lo 0xF800–0xFFFF). Anything produced before
that fix was re-generated. **If you reuse `tc32dis.py` directly, it still has the
unfused-pair problem — prefer `tc32ann.py`.**

Known residual limitations, stated plainly:

- The ~5 TC32-only encodings print as `.hword` with a range tag, not a mnemonic
  (0x6BC0–0x6BDF, 0x6800–0x69FF, 0xCF00–0xCFFF per the tc32isa docstring). They are
  flagged, not silently mis-decoded.
- Literal pools and data decode as nonsense. In the listings below the garbage lines
  immediately after a `bx lr`/`pop {pc}` (typically `84 00  lsls r4, r0` repeated) are
  the *high halves of SRAM pointers* — 0x0084xxxx. That pattern is the reliable
  visual marker for "this is a literal pool, not code".
- No function-boundary recovery, so I located function starts by call-graph target
  addresses and by prologue/epilogue pattern, not by symbols.

---

## 2. The font table at 0x1C78C and its cross-references [V]

Scanning 0x0–0x20000 for any 32-bit LE word in 0x1C700–0x1C800 gives exactly four
hits, all 4-byte aligned (i.e. all real literal-pool entries):

| Literal at | Value | What it actually is |
|---|---|---|
| **0x000097B4** | **0x0001C78C** | **the real font reference** — the digit renderer |
| 0x0000AB84 | 0x0001C798 | switch jump table, 5 entries (lighting effects) |
| 0x0000B040 | 0x0001C7AC | switch jump table, 13 entries (lighting effects) |
| 0x0000B134 | 0x0001C7E0 | switch jump table, 13 entries (lighting effects) |

**Negative result worth recording:** three of the four "references near the font" are
*not* font references at all. The bytes at 0x1C798 onward are arrays of code
addresses — 0x1C798 → {0xAAFE, 0xAB4E, 0xAB58, 0xAB3A, 0xAB44}, 0x1C7AC → {0xB01E,
0xB024, 0xB024, 0xB016, ...}, 0x1C7E0 → {0xB0F4, 0xB0DA, ...} — consumed by
`mov pc, rN` dispatchers in the 0xA900–0xB300 region. That region is the **RGB
backlight lighting-effect engine**, not the calculator: its most-called leaf,
0x000099CC (23 callers), is a brightness scaler that multiplies bytes at 0x00847015
and 0x0084704D by an 8.8 fraction [V]. So the font table simply happens to sit
immediately before an unrelated block of jump tables. Pattern proximity proved
nothing here; only the 0x97B4 literal did.

### 2.1 Digit renderer — **0x0000979C** [V]

Nine instructions, no stack frame:

```
0000979c  lsls r0,r0,#24 ; lsrs r0,r0,#24     ; r0 = (uint8_t)pos
000097a0  lsls r1,r1,#24 ; lsrs r1,r1,#24     ; r1 = (uint8_t)value
000097a4  ldr  r3,[pc,#8]                     ; [097b0] = 0x00847034  SRAM
000097a6  subs r0,r3,r0                       ; r0 = 0x847034 - pos
000097a8  ldr  r3,[pc,#8]                     ; [097b4] = 0x0001c78c  FLASH (font)
000097aa  ldrb r3,[r3,r1]                     ; r3 = seg7_font[value]
000097ac  strb r3,[r0,#0xa]                   ; shadow[0xa - pos] = r3
000097ae  bx   lr
```

i.e. `void render_digit(uint8_t pos, uint8_t value)` writing
`*(uint8_t*)(0x0084703E - pos) = font_1C78C[value]`.

Only three callers, all verified via the BL scan: 0x0000926A, 0x00009366, 0x000093CA.

Corroboration that this really is the 7-segment path, rather than just "a table index":
the value written is consumed byte-for-byte by the TM1637-style serial driver in §3,
and the caller at 0x9266 does `render_digit(9, 0)` immediately after clearing the
buffer — "show a single 0 on reset", which is what the device does.

---

## 3. Display stack

### 3.1 Segment-driver primitives — GPIO port C output register 0x00800593 [V]

| Address | Function | Evidence |
|---|---|---|
| 0x00008FC8 | `disp_start()` | DIO(bit0)+CLK(bit1) high, 1 µs delay, DIO low → START |
| 0x00009000 | `disp_stop()` | DIO low, CLK high, DIO high → STOP |
| 0x0000903C | `disp_write_bits(val, nbits)` | LSB-first shift-out; bit0 = data, bit1 = clock, `bl 0x11EA4` (delay) between edges. **No ACK read** — nothing in the loop reads 0x800590 (port C input) |
| 0x000090CC | `disp_send(unused, buf, len)` | the framing routine |

`disp_send` (0x90CC) decodes to exactly:

```
START ; write(0x40, 8) ; STOP
START ; write(0xC0, 8) ; for (i=0;i<len;i++) { write(*buf, 8); buf--; } ; STOP
START ; write(0x8F, 8) ; STOP
```

0x40 / 0xC0 / 0x8F are the TM1637-family command set (data-write with auto address
increment / address-set to grid 0 / display-on at max brightness) — so the
unlabelled driver is **TM1637-compatible 2-wire, 13 grids**, on PC0 = DIO and
PC1 = CLK [I, from the command bytes and pin usage; the chip marking is unknown].
Note `buf--`: the buffer is walked **downward**, which is why the renderer indexes
`0xa - pos`.

### 3.2 Buffers in SRAM [V]

| Address | Size | Role |
|---|---|---|
| **0x00847034 – 0x0084703E** | 11 B | **digit shadow buffer**. `render_digit(pos,..)` writes `[0xa-pos]`. pos 9 = rightmost digit → 0x847035; pos 0 → 0x0084703E |
| 0x0084703E | — | leftmost grid; also carries annunciator bits OR'd in (bit1, bit2, bit3) |
| **0x00846CE4 – 0x00846CF0** | 13 B | **TM1637 wire buffer**, assembled per refresh |
| 0x00846D3C | 4 B | annunciator/indicator source bytes copied into wire[0], wire[1] and OR'd into wire[0xc] |

Segment bit assignments, read straight out of the formatter [V]: **bit 7 = decimal
point**, **bit 6 = minus sign**, **bit 3 of grid 10 = the "E" error annunciator**.

### 3.3 Display update routine — **0x000096D0** [V]

```
0x96D0  display_refresh():
          bl 0x9680                              ; pre-pass
          if (*(u8*)0x00846CAF == 0) return;     ; <-- dirty flag
          *(u8*)0x00846CAF = 0;
          memcpy(local[15], (void*)0x00846358, 15);   ; snapshot display string
          bl 0x928C(local)                       ; format string -> digit shadow
          flags = *(u8*)0x00846C56;
          if (flags & 0x40) shadow[0xa] |= 8;    ; error annunciator
          if (flags & 0x80) { shadow[0xa] |= 4; *(u8*)0x00846C56 = flags & 0x7f; }
          if (*(u8*)0x00846C54) shadow[0xa] |= 2;
          wire[0]   = *(u8*)0x00846D3C;
          wire[1]   = *(u8*)0x00846D3D;
          for (i=0;i<11;i++) wire[2+i] = shadow[i];
          wire[0xc]|= *(u8*)0x00846D3F;
          disp_send(0, 0x00846CF0, 13);
```

Callers of 0x96D0: **0x000018F4, 0x00001942** (both in the main loop) and
**0x0000D7EA**. `0x0000D7C8` is a small wrapper that force-sets the dirty flag and
calls it.

Display init / clear: **0x00009254** — zeroes 13 bytes at 0x00847034, calls
`render_digit(9, 0)`, runs GPIO setup (0x91BC), then pushes the wire buffer.

### 3.4 Display content holder — an ASCII string, and the formatter at 0x0000928C [V]

This is the single most important structural fact for the RPN question.

**The displayed value is stored as a NUL-terminated ASCII decimal string, not as
digits or BCD.** `display_refresh` snapshots 15 bytes from **0x00846358** and hands
them to the formatter at **0x0000928C**, which:

- zeroes the 15-byte shadow, then calls `0xE7A0(str)` (a strlen) → length
- if length > 10 and `str[0] == '-'`, shifts the string left one byte and sets the
  overflow flag `0x00846C56 |= 0x80`
- calls `0xE7B8(str)` → the count it iterates over
- walks the characters and, per character:
  - `'.'` (0x2E) → `shadow[pos+1] |= 0x80` (decimal point)
  - `'e'`/`'E'`  → `shadow[0xa] |= 8` (error annunciator)
  - `'-'` (0x2D) → `shadow[pos] |= 0x40` (minus)
  - `'0'`–`'9'`  → `render_digit(col, c - '0')`, `col` starting at `0xc - len`
    (right-alignment)

```
00009346  ldrb r1,[r7,r4]          ; c = str[i]
00009348  cmp  r1,#0x2e            ; '.'
...
00009356  cmp  r1,#0x2d            ; '-'
0000935a  subs r1,#0x30            ; c - '0'
00009360  cmp  r1,#9
00009362  bhi  #0x9334             ; not a digit -> skip
00009364  adds r0,r6,#0            ; column
00009366  bl   #0x979c             ; render_digit(col, digit)
```

There is no `sprintf` in the display path and no format string involved — the
formatter is a hand-written ASCII→segments pass.

---

## 4. Key path

### 4.1 Keymap at 0x46000 — and its default twin in code flash [V]

0x46000 holds **33 three-byte records = 99 bytes**, then 0xFF:

```
046000: a0 4c 00 a0 4b 00 a0 43 00 a0 49 00 20 00 54 20
046010: 00 55 20 00 2a 20 00 5f 20 00 60 20 00 61 20 00
046020: 56 a0 4a 00 20 00 5c 20 00 5d 20 00 5e 20 00 57
046030: 20 00 59 20 00 5a 20 00 5b 20 00 58 20 00 62 a0
046040: 47 00 20 00 63 20 00 00 ...
```

Two record shapes: `20 00 UU` (plain HID keyboard usage UU) and `a0 CC 00`
(a **special code** CC, dispatched by 0xFBB4, §7.1a — *not* a HID usage; the earlier
reading of 0x4C/0x4B/0x49/0x4A/0x47 as Delete/PgUp/Insert/Home/Scroll-Lock was wrong).

**Full decode, checked 2026-11-25** (PC mode; the RPN images leave all 99 bytes stock):

| # | Record | Sends | # | Record | Sends |
|---|---|---|---|---|---|
| 0 | a0 4C | AC: Esc (0x29) in PC mode, clear in CAL | 12–14 | 20 00 5C/5D/5E | KP 4 / 5 / 6 |
| 1 | a0 4B | SEND (handled in the key matrix, §7.5) | 15 | 20 00 57 | KP + |
| 2 | a0 43 | PC/CAL toggle | 16–18 | 20 00 59/5A/5B | KP 1 / 2 / 3 |
| 3 | a0 49 | Num Lock (0x53) | 19 | 20 00 58 | KP Enter |
| 4 | 20 00 54 | KP / | 20 | 20 00 62 | KP 0 |
| 5 | 20 00 55 | KP * | 21 | a0 47 | "00": KP 0 (0x62) twice |
| 6 | 20 00 2A | Backspace | 22 | 20 00 63 | KP . |
| 7–9 | 20 00 5F/60/61 | KP 7 / 8 / 9 | 23, 26–32 | 20 00 00 | none |
| 10 | 20 00 56 | KP − | 24, 25 | a0 30 / a0 31 | special 0x30/0x31 (compared directly in 0xFBB4) |
| 11 | a0 4A | knob click (Mute / RPN menu) | | | |

So every digit and operator key is a **keypad** usage (0x54–0x63), never a number-row one.

**No literal pool anywhere in 0x0–0x20000 contains the word 0x00046000**, and no
`movs #0x46` + shift pair builds it either — so I could not find the code that reads
the flash copy, and I am not going to claim I did. What I *did* establish by direct
byte comparison is that **the identical 99 bytes also exist in code flash at
0x0001DA64**, matching 0x46000 byte-for-byte for all 99 bytes (0x46063 is 0xFF /
erased):

```
keymap default @0x1DA64 matches 0x46000 for 99 (0x63) bytes; next: 00 vs ff
```

So 0x1DA64 is the compiled-in default keymap and 0x46000 is the writable copy the
remap tooling edits [I].

### 4.2 Keyboard → calculator bridge — **0x0000F658** [V]

```
0x0000F658  calc_on_key(uint8_t usage):
  if (*(u8*)0x00846CCC & 1) return;                 ; calculator disabled
  if (usage > 0x58) {
      if (usage == 0x62) calc_push(0);              ; KP 0
      else if (usage == 0x63) calc_push(0x63);      ; KP .
      else if (usage <= 0x61) {                     ; KP 1..9 = 0x59..0x61
          if (!(*(u8*)0x0084(6D0B) & 0x20)) *(double*)0x00846C30 = 0.0;
          calc_push(usage - 0x58);                  ; -> 1..9
      }
  } else {
      if (usage >= 0x54) calc_push(usage);          ; / * - + Enter, raw
      else if (usage == 0x01) calc_push(0xF2);
      else if (usage == 0x2A) calc_push(0x2A);      ; backspace
      else if ((uint8_t)(usage + 0x10) <= 8) calc_push(usage);  ; i.e. 0xF0..0xF8
  }
```

So the internal alphabet reaching the calculator is: **0x00–0x09** digits,
**0x63** decimal point, **0x54/0x55/0x56/0x57** = `/ * - +`, **0x58** = `=`/Enter,
**0x2A** = backspace, **0xF0–0xF8** = synthesised function keys.

Callers of 0xF658: 0x0000FC02, 0x0001019C, 0x000103F6, 0x00010404, 0x0001040A,
0x00010410 — all inside the HID keyboard event handler (0xF800–0x10500). Nice detail
at 0x000103FC: usage 0x47 (Scroll-Lock position) calls `calc_on_key(0x62)` **twice**,
i.e. that key is the calculator's "00" key [V].

### 4.3 Key FIFO [V]

| Address | Role |
|---|---|
| **0x0084637C** | 20-byte ring buffer of pending calculator keys |
| **0x00846368** | write index (wraps at 0x14) |
| **0x0084636A** | read index (wraps past 0x13) |
| 0x00846369 | a sticky "operator was just pressed" flag used by the operator handler |

- push: **0x0000E5C4** (`calc_push`), 4 call sites, all in 0xF658
- pop: **0x0000E5E8**, returns **0xFF when empty**

### 4.4 Keyscan proper — partial result, stated honestly

GPIO register census over 0x0–0x20000 (`scan.py regs`) gives the ports in use:

| Reg | Refs | Identified as |
|---|---|---|
| 0x00800593 | 12 | port C output — **display DIO/CLK** [V] |
| 0x00800598 | 8 | port D input |
| 0x00800588 | 8 | port B input |
| 0x00800580 | 6 | port A input |
| 0x800582/3, 0x80058A/B, 0x800592, 0x80059A/B | — | output-enable / output latches for A–D |

I identified **0x0000BCB0** as a 4-LED indicator driver (reads 0x800598 / 0x800588
to get current state, writes pins 0x320, 0x310, 0x304, 0x110 via the GPIO helper
0x00014720 — Telink `group<<8 | bitmask` encoding, so PD5, PD4, PD2, PB4) [V].

**I did not positively identify the key-matrix scan function, and I am not going to
guess at one.** There is no nested row-drive/column-read loop in any of the GPIO-using
functions I examined (0x8A58, 0xBB3C, 0xBEB4, 0xCDAC, 0xD440, 0xEE00, 0x11E44), and
`0x0000BF88` — which has the highest fan-in in that neighbourhood (11 callers) and
which I initially suspected — turns out to be an 18-byte-record ring-buffer push at
0x00846980 with head/tail at +0x120/+0x121, not a GPIO read [V]. The path from
0xF658 *upward* is solid; the path from silicon up to the HID handler at 0xF800–0x10500
is not mapped. This does not block RPN work (see §6), but it is a real gap.

---

## 5. Calculator state machine, and the arithmetic representation

### 5.1 Entry point and dispatch — **0x0000E11C** [V]

Called from the main loop at 0x0000196E, 0x0000197C and 0x00001982 (three
radio-mode branches, each gated on the mode byte at 0x008462C6).

```
0x0000E11C  calc_task():
  key = calc_pop();                  ; bl 0xE5E8
  *(u8*)0x00846C55 = key;
  if (key == 0xFF) return;           ; empty
  if (key == 0xF2) goto 0xE174;
  if (key == 0xF8) { 0xE01C(); return; }
  if ((*(u8*)0x00846C56 & 0x40) && key == 0x2A) goto 0xE15A;  ; clear-on-error
  state = *(u8*)0x00846C28;
  if (state > 5) return;
  pc = ((uint32_t*)0x0001DA3C)[state];       ; <-- computed jump
```

**Six-entry jump table at 0x0001DA3C** (verified against the bytes, each slot
landing on a `bl` thunk):

| State | Table slot | Thunk | Handler |
|---|---|---|---|
| 0 | 0x1DA3C → 0xE1E8 | `bl 0xD7FC` | **0x0000D7FC** — first-operand entry |
| 1 | 0x1DA40 → 0xE1E2 | `bl 0xD938` | 0x0000D938 |
| 2 | 0x1DA44 → 0xE1DC | `bl 0xDF24` | 0x0000DF24 |
| 3 | 0x1DA48 → 0xE1D6 | `bl 0xDA18` | 0x0000DA18 — the chained-evaluation state |
| 4 | 0x1DA4C → 0xE1D0 | `bl 0xDE74` | 0x0000DE74 |
| 5 | 0x1DA50 → 0xE1EE | `bl 0xDD00` | 0x0000DD00 |

Each handler is itself a flat `cmp`/`beq` ladder over the key alphabet from §4.2.

### 5.2 Calculator state in SRAM [V]

| Address | Size | Role |
|---|---|---|
| **0x00846348** | 16 B | **entry / work ASCII string** — the operand currently being typed |
| **0x00846358** | 15 B | **display ASCII string** — what `display_refresh` renders |
| 0x00846368 / 0x00846369 / 0x0084636A | 1 B each | key-FIFO write idx / operator flag / read idx |
| 0x0084637C | 20 B | key FIFO |
| **0x00846C20** | **8 B** | **accumulator (double)** |
| **0x00846C28** | 1 B | **state** (0–5, indexes the 0x1DA3C table) |
| 0x00846C29 | 1 B | decimal-point-entered / fraction-position flag |
| 0x00846C2A | 1 B | secondary state |
| 0x00846C2B | 1 B | **digit count** in the entry buffer (max 10) |
| **0x00846C2C** | 1 B | **pending operator**, stored as the raw HID usage (0x54–0x57) |
| 0x00846C30 | 8 B | second double (memory register / last operand) |
| **0x00846C38** | **8 B** | **result double** fed to the range check and the `%f` conversion |
| 0x00846C40 | 1 B | sub-mode |
| 0x00846C44 / 0x00846C4C | — | further doubles/scratch |
| **0x00846C54** | 1 B | annunciator source (→ `shadow[0xa] |= 2`) |
| **0x00846C55** | 1 B | key currently being processed |
| **0x00846C56** | 1 B | **status flags**: 0x08 overflow-E, 0x10 divide-by-zero, 0x20 negative-sqrt, 0x40 error/entry-full, 0x80 string-too-long |
| **0x00846CAF** | 1 B | **display dirty flag** |
| 0x00846CCC | 1 B | bit0 = calculator disabled |

Every state handler ends the same way: `memcpy(0x00846358, 0x00846348, 15)` then
`*(u8*)0x00846CAF = 1` — i.e. **publish the work string to the display string and
mark dirty** [V, at 0xD822–0xD832 and the equivalent tail in each handler].

### 5.3 Arithmetic representation — **IEEE-754 binary64 (double), soft-float** [V]

This is not an inference. The evaluator is:

**`0x0000E234  double calc_apply(double a /*r0,r1*/, double b /*r2,r3*/, uint8_t op /*[sp,#0x14]*/)`**

```
0000e244  cmp r3,#0x56   beq 0xe2ba   ->  bl 0x1beb0        ; '-'  __aeabi_dsub
0000e254  cmp r3,#0x57   beq 0xe294   ->  bl 0x1a950        ; '+'  __aeabi_dadd
0000e262  cmp r3,#0x55   -> 0xe266    ->  bl 0x1b9ac        ; '*'  __aeabi_dmul
0000e25e  cmp r3,#0x54   beq 0xe29c:                        ; '/'
            bl 0x1b5a8                                      ;   compare b, 0.0
            if (equal) { *(u8*)0x00846C56 |= 0x10; return 0.0; }   ; div-by-zero
            bl 0x1afb8                                      ;   __aeabi_ddiv
0000e250  cmp r3,#0xf1   -> ddiv by 0x4059000000000000       ; = 100.0  -> percent
0000e24c  cmp r3,#0xf0:                                      ; square root
            bl 0x1b79c  (compare a, 0.0)
            if (a < 0) { *(u8*)0x00846C56 |= 0x20; return 0.0; }
            bl 0x1067c                                       ;   sqrt
default: return 0.0
```

- soft-float library: `__aeabi_dadd` **0x0001A950**, `__aeabi_dsub` **0x0001BEB0**,
  `__aeabi_dmul` **0x0001B9AC**, `__aeabi_ddiv` **0x0001AFB8**, compares
  **0x0001B5A8 / 0x0001B79C / 0x0001B8AC**, int→double **0x0001B704**,
  `sqrt` **0x0001067C**.
- `0xF0` is therefore the √ key and `0xF1` the % key [V, from the 100.0 divisor and
  the negative-argument guard].

**String → double** at **0x0000E83C**: skips spaces, handles leading `'-'`, then the
textbook loop `acc = acc*10.0; acc = acc + (double)c; acc = acc - 48.0`, with the
constants visible in the pool as 0x4024000000000000 (10.0) and 0x4048000000000000
(48.0). Called with `r0 = 0x00846348`, result stored as 8 bytes to 0x00846C20 [V].

**Double → string** at 0x0000E370: `bl 0x0001455C` with `r0 = 0x00846348`,
`r1 = 0x0001DA5C`, `r2/r3 = the double`. The flash bytes at 0x0001DA5C are
`25 66 00` = **`"%f"`** — so the result really is rendered by a printf-family
formatter, confirming binary64 rather than fixed-point or BCD [V].

**Range / overflow check** at **0x0000E2F0**: loads the result from 0x00846C38 and
compares against ±0x4202A05F1FF80000 = **±9 999 999 999.0**; out of range sets
`0x00846C56 |= 8` (the "E" annunciator), zeroes the 20-byte key FIFO and both FIFO
indices, sets sub-mode 0x00846C40 = 4 and the dirty flag [V]. A tolerance constant
0x3E112E0BE826D695 (≈1e-9) is used nearby for result tidying.

**Digit entry** at **0x0000E434**: appends ASCII into 0x00846348, with 0x00846C2B as
the digit count capped at 10 (overflow → `0x00846C56 |= 0x40`, FIFO flushed),
0x00846C29 tracking the decimal point, and 0x63 recognised as `.`.
**Backspace** at **0x0000E56C**: decrements 0x00846C2B, NUL-terminates, and if the
removed character was `'.'` clears the point flag and `0x00846C56 &= ~2`.

**Operator press** (inside state 0, 0x0000D89E–0x0000D8D0): clears 0x00846369, stores
the raw usage into **0x00846C2C**, does `acc = strtod(0x00846348)` → 0x00846C20, and
sets state = 2. If an operator is already pending and the new key is `-`, it is
re-interpreted as unary minus: `if (str[0]=='0') str[0]='-'`, and — a nice confirmation
that we are reading real code — it emits a debug string, `bl 0x14540` with
`r0 = 0x0001DA54` = **`"SUB\n"`** [V].

Chained evaluation with its nine `calc_apply` call sites lives in state 3,
**0x0000DA18–0x0000DB90** (callers of 0xE234: 0xDA72, 0xDACA, 0xDAF0, 0xDB12, 0xDB2A,
0xDB3E, 0xDB5C, 0xDB74, 0xDD58; callers of the range check 0xE2F0: 0xDA7C, 0xDAAE,
0xDAD4, 0xDAFA).

### 5.4 One-line summary of the data flow [V]

```
matrix (not located) -> HID handler 0xF800..0x10500 -> calc_on_key 0xF658
  -> calc_push 0xE5C4 -> FIFO 0x84637C[20]
  -> calc_pop 0xE5E8 -> calc_task 0xE11C -> jump table 0x1DA3C -> state handler
       digits : 0xE434 append ASCII to 0x846348
       ops    : store usage in 0x846C2C, strtod 0xE83C -> acc 0x846C20
       '='    : calc_apply 0xE234 (__aeabi_d*) -> 0x846C38
                range check 0xE2F0 -> sprintf "%f" 0x1455C -> 0x846348
  -> memcpy 0x846358 <- 0x846348 ; dirty 0x846CAF = 1
  -> display_refresh 0x96D0 -> formatter 0x928C -> render_digit 0x979C
  -> shadow 0x847034 -> wire 0x846CE4 -> disp_send 0x90CC -> TM1637 on PC0/PC1
```

---

## 6. Adding an RPN input mode — concrete assessment

### 6.1 The good news

**The number representation is the easy case.** Operands are IEEE-754 doubles, the
operators are already isolated in a single pure function (`calc_apply` at 0x0000E234)
that takes `(double a, double b, uint8_t op)` and returns a double, and there is a
full soft-float library plus `strtod` (0xE83C) and `sprintf("%f")` (0x1455C) already
linked in. An RPN engine needs none of its own arithmetic — it only needs to choose
*which pair* of doubles to hand to 0xE234. If this had been BCD or fixed-point digit
arrays this would be a much bigger job; it is not.

**The display is decoupled by a string.** The display stage consumes ASCII at
0x00846358 and nothing else. An RPN mode can show X (and, if wanted, Y on a second
pass) purely by writing ASCII there and setting the dirty flag at 0x00846CAF — no
need to touch the formatter, the renderer, or the TM1637 driver at all.

**Input is genuinely table-driven at the top.** `calc_task` dispatches through a
6-entry jump table of 32-bit code pointers at **0x0001DA3C**. Adding a 7th state —
"RPN" — is a matter of extending that table and relaxing `cmp state,#5` at
0x0000E14E. The key alphabet reaching the state machine is already normalised
(digits 0–9, 0x63 point, 0x54–0x58 operators, 0x2A backspace, 0xF0–0xF8 functions),
so a new handler reads the same stream everything else reads.

### 6.2 The bad news

**Inside each state, the handling is a hardcoded `cmp`/`beq` ladder, not a table.**
0xD7FC, 0xD938, 0xDA18, 0xDD00, 0xDE74, 0xDF24 are flat comparison chains with
hand-written fallthrough. You would not be *editing* these; you would be writing a
new handler beside them. That is the right approach anyway, but it means "extend the
existing input table" only works at the state level, not at the key level.

**There is no spare key.** All 33 keymap records are populated. An RPN toggle has to
come from a chord or a long-press on an existing key, or from the 0xF0–0xF8
synthetic-function space, which has free codes (0xF3–0xF7 are referenced in the
state-0 ladder but 0xF4/0xF5/0xF6 appear unused) — that is the natural place to
inject an ENTER/ROLL/SWAP/DROP set [I].

**The keyscan is unmapped (§4.4).** If the RPN toggle needs a chord detected below
the HID layer, that work is still ahead. If it can be driven from a usage code
arriving at 0xF658, it is not needed.

### 6.3 Where a stack could live, and how much room there is

Startup code at 0x00000100–0x00000166 gives the memory map exactly [V]:

```
00000114  str r0,[r1]        ; fill 0x00845D00..0x00845D20 with 0xFFFFFFFF
0000011e  ldr r0,[pc,#0x54]  ; [00174] = 0x00846280   -> IRQ-mode SP
00000126  ldr r0,[pc,#0x50]  ; [00178] = 0x00848000   -> supervisor SP
0000012c  ldr r1 = 0x00846100 ; ldr r2 = 0x00847459   -> zero BSS
0000013a  ldr r1 = 0x00845400 ; ldr r2 = 0x00845500   -> zero second block
00000152  copy .data from flash 0x0001E710 -> 0x00845D00..0x008460F8 (0x3F8 bytes)
00000166  bl 0x178c          ; main()
```

So: **SRAM is 32 KiB, 0x00840000–0x00848000.** BSS ends at **0x00847459**; the
supervisor stack grows down from **0x00848000**; the IRQ stack tops at 0x00846280.

Free SRAM, honestly characterised:

- **0x00847459 → 0x00848000 = 2 983 bytes**, but this is exactly where the main stack
  lives. Usable only to the extent the stack never reaches down into it, and I did not
  measure the worst-case stack depth. **Do not treat this as 3 KB of free RAM.**
> **[HW] CORRECTION (2026-11-24):** the block below is **not free**. Startup writes 0x54/0x55 to
> registers 0x80060C/0x80060D, placing the **instruction-cache tag at 0x845400** (256 B, the "zeroed
> second block") and **cache data at 0x845500–0x845CFF** (2 KiB, ending where .data starts). Writing it
> crashed the device (`patches/ramtest.c`). See §7.4 for the measured SRAM map.

- ~~**0x00845500 → 0x00845C00 = 1 792 bytes**~~ is neither zeroed by startup nor
  initialised from flash, and has **zero literal-pool references** anywhere in
  0x0–0x20000 (per the per-KB SRAM reference histogram: the 0x845800 and 0x845C00-minus
  kilobytes show no references at all). This is the **best candidate for new state**
  [I — "no literal reference" does not strictly prove "unused", since a region can be
  reached by computed addressing; it should be confirmed by watching it at runtime
  before anything is put there].

An RPN stack is tiny next to either figure: four doubles (the classic X/Y/Z/T) is
**32 bytes**, plus a depth byte and a 16-byte ASCII scratch — call it 56 bytes. Even
an 8-deep stack is 64 bytes. Space is not the constraint.

Free flash: the firmware image ends at **0x0001EB13**; **0x0001EB14 → 0x00040000 is
erased 0xFF = 136 428 bytes (≈133 KiB)** contiguous [V]. The one caveat is that
0x00040000 carries the config/OTA header, so part of 0x20000–0x40000 may be reserved
as the OTA staging slot; even assuming the usable limit is 0x20000, there are
**~5.4 KiB** free immediately after the image, which is ample for a new state handler.
Flash is not the constraint either.

### 6.4 Shape of the change I would make

1. Add state 6. Extend the jump table at 0x0001DA3C by one 32-bit entry, change
   `cmp r3,#5` at 0x0000E14E to `#6`, and point the new slot at a thunk that calls a
   new handler placed after 0x0001EB14.
2. Put the stack in the unreferenced block at 0x00845500 (after confirming it really
   is unused): `double x,y,z,t` + depth byte + a 16-byte ASCII scratch.
3. Reuse, do not rewrite: `0xE434` to accumulate digits into 0x00846348,
   `0xE83C` to turn that into a double on ENTER, **`0xE234` unchanged** for all four
   operators plus √ and %, `0xE2F0` for the ±9 999 999 999 range check, and
   `0x1455C` with the existing `"%f"` at 0x0001DA5C to render X.
4. Publish as the existing code does: write ASCII to 0x00846358, set 0x00846CAF = 1,
   and let 0x000096D0 do the rest.
5. Bind ENTER to KP-Enter (0x58) in RPN state, and SWAP/ROLL/DROP to unused
   0xF4–0xF6 synthetic codes reachable through 0xF658.

**Overall: feasible, and easier than it might have been.** The two things that
usually sink this kind of project — a weird numeric format, and display code welded
to the input code — are both absent here. The real remaining unknowns are the
keyscan/HID layer above 0xF658 (unmapped) and how the RPN mode gets toggled on a
numpad with no spare keys.

---

## 7. Knob and indicator segments (added 2026-11-24, static analysis [A])

### 7.1 Rotary encoder decoder — 0x0000C390

Polled quadrature decoder. Reads port D input (0x800598): **bit 7 and bit 6 = PD7/PD6 = encoder A/B**,
packed into a 2-bit Gray state. Last state at **0x00846CF4**, previous-phase at **0x00846D16**,
direction accumulator at **0x00846FF0** (+1 / 0xFF).

On a completed detent:
- if `*(u8*)(0x00845DE8+0x1C) != 0` (normal case): writes consumer usage **0xE9 (Vol+)** or **0xEA (Vol-)**
  to 0x00846CAD, 0 to 0x00846CAE, sets `0x00846DD0 |= 8` and `0x00846CCC |= 0x10` (consumer report pending).
- else: knob steps `*(u8*)(0x00845DE8+2)` up/down, clamped to 0..4 (a 5-level setting, probably
  backlight/brightness), and sets 0x00846C80 = 5, 0x00846CA9 = 0.

Hook point for RPN: the branch at 0xC41C / 0xC464 that chooses between the two behaviours is where a
third "RPN: scroll stack" behaviour would go.

### 7.1a Special keys — handler 0x0000FBB4, jump table 0x0001DB04

Keymap records of shape `a0 CC 00` (§4.1) carry a *special code* CC, dispatched by `0xFBB4`
(callers 0x1022C, 0x103E0). Codes 0x01/0x1A/0x1C/0x30/0x31 are compared directly; 0x42–0x4C go
through an 11-entry table of code pointers at **0x1DB04** (entered by `mov pc, r3` with 0xFBB4's
`{r4-r7,lr}` frame pushed and r4 = 0x846DD0; every case exits via **0xFC32** `pop {r4-r7,pc}`).
`0x846D90` is nonzero on key-down, zero on key-up.

| Code | Table slot | Handler | Behaviour |
|---|---|---|---|
| 0x42 | 0x1DB04 | 0xFDC6 | (sets 0x84701E = 5) |
| **0x43** | 0x1DB08 | **0xFCFC** | **PC/CAL toggle** (row 1 col 3). Toggles **0x845DE8+0x1D**: 0x66 = CAL, else PC. Clears calculator state + display on entry. |
| 0x47 | 0x1DB18 | 0xFDB4 | sets 0x8467C8 = 4: the **"00" key** (PC mode: KP 0 twice) |
| 0x49 | 0x1DB20 | 0xFDAA | sends usage 0x53 (Num Lock). The RPN image hooks this slot (`stub_numlock`) so it does nothing in CAL mode. |
| **0x4A** | **0x1DB24** | **0xFD66** | **knob click.** Down: `0x846CCC |= 0x20` (starts a hold timer, run at 0x12090). Up after short press: Mute (0xE2) per connection mode (0x8462CA: 0 → 0xFFC0, 2 → 0xFFEC), or, in backlight-adjust mode (`0x845DE8+0x1C == 0`), cycles lighting effect `0x845DE8+1` in 1..14 via 0xB04C. Held ≥ 60 ticks: toggles backlight-adjust mode. |
| 0x4C | 0x1DB2C | 0xFBEC | CAL mode: `calc_on_key(0xF2)` (clear); PC mode: usage 0x29 (Esc) |
| 0x44–0x46, 0x48, 0x4B | — | 0xFC32 | no-op |

The mode icons follow the mode byte: 0x9548 sets `0x846D3C` bit 0x40 in CAL mode, bit 0x20 in PC mode.

**Patch hook:** replacing the 0x4A slot at 0x1DB24 gives a knob-click hook that runs only on a click,
never at boot — the lowest-risk place to inject code (used by `patches/`).

### 7.1b Watchdog and delay

`0x1FD0` = `delay_us(n)` (busy-waits n·16 ticks of the 16 MHz system timer at 0x800740; `0x11E9C` wraps it).
Main init clears bit 23 of 0x800620 (timer-ctrl watchdog enable) at 0x183C, so the **watchdog is off**
and long blocking sections are safe.

### 7.2 Non-digit display bytes

| Byte | Written by | Observed values / role |
|---|---|---|
| wire[0] = 0x00846D3C | 0x9440, 0x9494, 0x94E4, 0x9548 | bit7 set alongside battery update; bits 0x20/0x40 toggled on 0x845DE8[0x1D] == 0x66 |
| wire[1] = 0x00846D3D | 0x9440.. | **battery bars**: 0xF1/0xF3/0xF7/0xFF by level thresholds 39/59/79 % |
| 0x00846D3F (OR'd into wire[0xC]) | 0x9548.. | connection-mode icons: bits 0x01, 0x10, 0x20 by mode byte 0x008462CA |
| shadow[0xA] (leftmost grid) | 0x96D0 | 0x08 "E", 0x04 overflow, 0x02 from 0x846C54 |

Which physical marks each bit lights is now mapped on hardware: see §7.3.

### 7.3 Display segment map [HW] — from the census video

Every bit of the 13-byte wire buffer (`wire[0]` = 0x846CE4), mapped on hardware with the
`patches/census.c` calibration sequence (CRT over mod-3/5/7 frames). Data: `analysis/segment_map.json`;
annotated page: `docs/segment-map.html`.

| Byte | Source in stock fw | bit0 | bit1 | bit2 | bit3 | bit4 | bit5 | bit6 | bit7 |
|---|---|---|---|---|---|---|---|---|---|
| wire[0] | 0x846D3C | **sep 3** | **sep 4** | **sep 5** | **sep 6** | **sep 7** | PC | CAL | batt outline* |
| wire[1] | 0x846D3D | bar 1 | bar 2 | bar 3 | bar 4 | outline* | outline* | outline* | outline* |
| wire[2..11] | shadow 0x847034.. | a | b | c | d | e | f | g | dp |
| wire[12] | shadow[10] 0x84703E \| 0x846D3F | BT | G | − | E | USB | 2.4G | **sep 1** | **sep 2** |

- Digits: **wire[2] = rightmost (digit 10) … wire[11] = leftmost (digit 1)**; segments are standard a–g + dp (matches the font at 0x1C78C).
- **Separators** (apostrophes at the top, numbered left to right) sit between digits 1|2 … 7|8. None between 8|9|10. The stock firmware never sets them.
  Sep 1 = wire[12].6, sep 2 = wire[12].7, seps 3–7 = wire[0].0–4.
- Corroborations: PC/CAL bits match the 0x20/0x40 writes at 0x9548; E = `shadow[10] |= 8` in 0x96D0; mode icons match 0x846D3F; bars 1–4 match the 0xF1/F3/F7/FF level bytes.
- \*Battery outline = wire[0].7 + wire[1].4–7, several bits each lighting part of the frame (confirmed on hardware); exact split not resolved from the video.
- Note: DECOMP §3.2 says `render_digit` pos 9 = rightmost → 0x847035, but the map shows shadow[0] (0x847034, wire[2]) is the rightmost glass digit. Recheck the renderer's column convention before relying on it.

### 7.4 SRAM map [HW] — measured with `patches/ramtest.c` and `patches/stacktest.c`

| Range | Size | What | Evidence |
|---|---|---|---|
| 0x840000–0x844647 | 17 992 B | RAM code (executed from SRAM) | stacktest: all 8 312 bytes of 0x8425D0–0x844647 equal flash at the same offset ("c8312"), so the copy runs well past the header's 0x25D0 |
| 0x844648–0x8453FF | 3 512 B | retention / early variables | ~530 literal refs |
| 0x845400–0x8454FF | 256 B | **I-cache tag** (zeroed at boot) | reg 0x80060C = 0x54 |
| 0x845500–0x845CFF | 2 KiB | **I-cache data** | reg 0x80060D = 0x55; writing it crashed (ramtest) |
| 0x845D00–0x8460F7 | 1 016 B | .data (copied from flash 0x1E710) | startup |
| 0x846100–0x847458 | 4 953 B | .bss (zeroed); IRQ stack top 0x846280 | startup |
| 0x847459–0x847FFF | 2 983 B | **main stack**, grows down from 0x848000 | no refs above 0x847458 |

Main-stack high-water mark in normal use: **428 B** (stacktest "U0428"). The bottom of the stack area
is the only free SRAM: **RPN stack goes at 0x847460**, with a guard word above it (RPN.md).

### 7.5 SEND typer [A, behaviour HW] — 0x000104B0

SEND (key index 1, special code 0x4B) is handled in the key-matrix routine **0x10074**, not in 0xFBB4:
a press sets **0x846D08[1] bit 0x40** (typing in progress). The typer at **0x104B0** then types the
NUL-terminated ASCII string at **0x8467B8** (15 B) as keystrokes while **0x847017 == 1**. The stock
calculator fills that buffer with its result; RPN mode (`patches/rpn.c`) writes the on-screen value
there itself, and leaves it alone while bit 0x40 is set.

Key codes typed — these are **number-row**, unlike the keymap (§4.1):

| Char | Usage | Where |
|---|---|---|
| 0–9 | 0x27, 0x1E–0x26 | table at 0x1DAE0 (`27 1e 1f 20 21 22 23 24 25 26`) |
| `.` | 0x37 | `movs r1,#0x37` at 0x10590, 0x105A0 |
| `-` | 0x2D | `movs r1,#0x2d` at 0x10528, 0x10580 |

Kept as stock by choice: number-row codes type correctly regardless of the host's Num Lock state
(keypad codes would turn into arrows/Home/End with Num Lock off), at the cost of depending on the host
keyboard layout (e.g. AZERTY). Switching would be a 14-byte data patch: the table →
`62 59 5a 5b 5c 5d 5e 5f 60 61`, the 0x37 immediates → 0x63, the 0x2D immediates → 0x56.

## 8. Persistent settings in flash (added 2026-11-25, static analysis [A])

The chip has no EEPROM. Everything that survives a power cycle is in the internal
flash, written at runtime by the stock firmware through a small **record log**:
each sector holds fixed-size records back to back, the newest is the last one whose
first word is not `0xFFFFFFFF`, and a sector is erased only when it fills up.

### 8.1 Primitives

| Routine | Signature (AAPCS) | Behaviour |
|---|---|---|
| 0x12BA0 | `erase(addr)` | 4 KiB sector erase (SPI 0x20) |
| 0x12BBC | `read(addr, len, buf)` | SPI 0x03 |
| 0x12BE0 | `program(addr, len, buf)` | SPI 0x02, split at 256-byte pages |
| 0xEE34 | `nv_write(addr, len, buf)` | `program` in 256-byte chunks, `delay_us(10)` between |
| 0xEEC0 | `nv_read(addr, len, buf)` | `read` in 256-byte chunks |
| 0xEE88 | `int16 nv_append(int16 off, sector, len, buf)` | writes at `off+len`; if `off+2*len > 0xF00` erases the sector and writes at 0. Returns the new offset |
| 0xEF14 | `int16 nv_find_last(sector, buf, len)` | scans 4-byte probes at 0, len, 2·len… up to 0xFFF; copies the newest record to `buf` and returns its offset, or `-len` (buf untouched) if the sector is blank. If the newest record ends past 0xF00 it erases and rewrites it at 0 |
| 0xEF94 | erase-and-write wrapper | used by the settings code at 0xF09E–0xF61C |

All callers are main-loop code; nothing wraps them in an interrupt disable.

### 8.2 What is stored where

Boot restore at **0xF276–0xF2DC** (`nv_find_last` per sector; the returned offset is kept for the next append):

| Sector | Record | Restored into | Offset kept at | Contents |
|---|---|---|---|---|
| 0x40000 | 0x40 B | 0x845E9C | 0x846CB8 | config; first record starts `AA 55` and carries VID/PID |
| **0x41000** | 0x40 B | **0x845DE8** | 0x846DC4 | **lighting / mode state**: `+0x01` effect 1–14, `+0x1C` knob mode (0 = backlight adjust), `+0x1D` 0x66 = CAL mode |
| 0x46000 | 0x63 B | 0x845EDC | 0x846DB0 | keymap (§4.1) |
| 0x4B000 | 0x63 B | 0x845E28 | 0x846C7A | second 99-byte table (layer/keymap) [I] |
| 0x51000 | 0x10 B | 0x845E8C | 0x846C7E | [?] |
| 0x52000 | 0x10 B | 0x84639C | 0x846CFE | [?] |

Other sectors in use:

| Sector | Record | Loader / writer | Contents |
|---|---|---|---|
| 0x50000, 0x50400 | ? | settings code at 0xF126–0xF13C | 48 records used in the dump [?] |
| 0x53000 | ? | factory reset only seen | [?] |
| 0x74000, 0x75000, 0x7A000 | — | erased together at 0xC342 (pairing reset) | pairing; 0x7A100 + 0x40·slot written at 0xC906 |
| 0x76000 | 0x32 B | read at 0x105D0, first-boot ID written at 0x10662 | device ID / MAC |
| **0x79000** | 0x20 B | loaded at 0x1AD2 into 0x846960, appended at 0xBB64 | **wireless connection state** (magic `63 66 63 3C`, per-channel counters at +0x10..0x13, current channel +0x15). Previously mislabelled "RF calibration" |

Lighting save: **0x1245E** appends 0x845DE8 to 0x41000 (`nv_append`, len 0x40). 0x114F0 and 0x1151A
read/write the same sectors at an index (r8 ≤ 0x3F) — a vendor configuration command handler [I].

**Factory reset 0xF02E** (taken when the 0x40000 record's first byte is not 0xAA) erases 0x40000,
0x41000, 0x46000, 0x4B000, 0x50000, 0x52000, 0x53000 and then rewrites defaults via 0xEF94.

### 8.3 Free sectors

Every constant flash address the image builds (`movs #n; lsls #0xB`, `#0xC`, `#0x10`, and every literal
pool word) is in 0x40000–0x53FFF or 0x74000 and up; the variable-address erases resolve to the OTA slot
or the pairing sectors. **0x54000–0x73FFF is blank in the dump and unreferenced.** RPN mode keeps its
settings at **0x60000** (`patches/nv.c`). This is static analysis: a variable-address write I failed to
resolve could still land there, so confirm by dumping 0x60000 after use.
