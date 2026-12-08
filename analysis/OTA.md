# OTA / report-ID-5 handler: what the firmware does with output reports

> **PRE-HARDWARE DISASSEMBLY — read `../HANDOFF.md` section 2 first.** This file
> was written from the static listing before the OTA path was exercised on the
> device. Hardware since confirmed several things this file marks "unconfirmed"
> or "unknown": the `04 52 28 00` magic gate IS real, the reply format IS known
> (next-index LE16 at reply bytes 9–10), the image CRC is JAMCRC, and `B`
> behaves as the 0x20000 spare slot. Where this file disagrees with HANDOFF.md,
> HANDOFF.md wins. The command-table and FF02-commit analysis below remain a
> good static reference.
>
> **Section 8 (second pass, 2026-11-25)** resolves most of section 6: the
> on-device verification chain (per-chunk read-back + whole-image CRC32 gating
> commit), the writer of B, the callbacks, the session timeout, and whether any
> command can load code into RAM (it can't). Read it before sections 2–7.

Image: `k733_flash.bin` (512 KiB, read-only, sha-prefix ec49686b, identical to `k733_flash_confirmed_20261124.bin`).
Listing used: `analysis/disasm_full.txt` (tc32ann output generated earlier). The `capstone` module is not installed in the
Python on this machine, so tc32ann.py was not re-run; every decode below is a lookup in that listing. Addresses are file
offsets (= flash addresses). `[V]` = confirmed by reading the decoded instructions or bytes; `[I]` = inference.

## Bottom line

- The report-ID-5 gate is confirmed at **0x112A0** (`cmp r3,#5`). The 33-byte report is copied to SRAM 0x8470E0 and handed
  to the parser at **0x10F70**.
- The premise "bytes 5-8 must be 04 52 28 00 or the report is ignored" is **not confirmed**. No compare of bytes 5-8 against
  0x04/0x52/0x28/0x00 exists in the decoded path. The bytes 0x52 and 0x28 appear only as *stores* into a stack struct at
  0x10FAE-0x10FB8 (see section 1). Please treat the 04 52 28 00 claim as unverified until you see it on the wire.
- The command is the little-endian u16 at report bytes 9-10, dispatched in **0x18D08**. Only FF00, FF01, FF02 have explicit
  handlers. Everything else goes through a sequence-number state machine that **writes flash, erases flash, or resets** the
  chip.
- **Do not send FF02 (or any out-of-sequence command) to the device as a test.** See section 2.

## 1. Entry points and framing

| Address | What it does | Tag |
|---|---|---|
| 0x112A0-0x112A2 | `ldrb r3,[r1]` / `cmp r3,#5` / `bne 0x11238`: report ID must be 5. `r1` was loaded as SRAM 0x847058 at 0x11286 (RX buffer). | [V] |
| 0x112DC-0x112E0 | `r0=0x8470E0; r2=0x21; bl 0x13828`: copy 33 bytes (report length) from RX buffer to 0x8470E0. | [V] |
| 0x112E6 | `bl 0x10F70` with `r0=0x8470E0`: parser. | [V] |
| 0x112EC | `bl 0x1BE8` after the parser. Role not established (see section 3). | [I] |
| 0x10F74-0x10F7E | `ldrb r5,[r0,#0xa]<<8 | ldrb r3,[r0,#9]` gives the command u16 at report bytes 9-10; `ldrb r3,[r0,#2]` is report byte 2. | [V] |
| 0x10F80-0x10F82 | `cmp r3,#1` / `beq 0x10FA0`: report byte 2 == 1 selects the dispatcher. | [V] |
| 0x10FA0-0x10FC8 | Builds a stack struct at sp: `[sp+0]` = byte1, `[sp+4]` = 1, `[sp+5]` = byte3, `[sp+6]` = byte4, `[sp+8]` = byte5, `[sp+0xA]=0x52`, `[sp+0xB]=0x28`, `[sp+0xC]=0x00`, then memcpy 0x14 bytes from report byte 9 to `[sp+0xD]`. | [V] (stores), [I] (meaning) |
| 0x10FD0 | `bl 0x18D08`: command dispatcher, given the struct. | [V] |
| 0x10F84-0x10FD6 | Path for report byte 2 != 1: compares the command with 0xFF01 (0x10F86) and with an SRAM counter at 0x845214 (0x10F8E). Not a flash path. | [V] |

Struct layout inside the dispatcher (per the stores above and the reads in 0x18D08 onward): the command is at struct offset
0x0D-0x0E; the 16-byte payload is at report bytes 11-26; the CRC16 is at report bytes 27-28 (low byte 27, high byte 28,
read at 0x18E46-0x18E52 from struct offsets 0x1F and 0x20); CRC is computed over report bytes 9-26 (18 bytes) by 0x18C50 at
0x18E40-0x18E42. The size header for command 1 is a little-endian u32 at report bytes 19-22 (0x18F54-0x18F68). [I] for the
exact field names, [V] for the offsets.

## 2. Command dispatch (0x18D08)

Command = u16 LE at report bytes 9-10. Dispatch compares at 0x18D1A-0x18D2E:

```
00018d14  05 ec       adds     r5, r0, #0
00018d16  86 4b       ldrb     r6, [r0, #0xe]
00018d18  36 f2       lsls     r6, r6, #8
00018d1a  43 4b       ldrb     r3, [r0, #0xd]
00018d1c  1e 03       orrs     r6, r3
00018d1e  ff a3       movs     r3, #0xff
00018d20  1b f2       lsls     r3, r3, #8        ; r3 = 0xFF00
00018d22  9e 02       cmp      r6, r3
00018d24  2d c0       beq      #0x18d82          ; FF00
00018d26  9a 0b       ldr      r3, [pc, #0x268]  ; [18f90] = 0x0000ff01 FLASH
00018d28  9e 02       cmp      r6, r3
00018d2a  31 c0       beq      #0x18d90          ; FF01
00018d2c  99 0b       ldr      r3, [pc, #0x264]  ; [18f94] = 0x0000ff02 FLASH
00018d2e  9e 02       cmp      r6, r3
00018d30  60 c0       beq      #0x18df4          ; FF02
```

Default (no explicit match), 0x18D32-0x18D42:
```
00018d32  99 0c       ldr      r4, [pc, #0x264]  ; [18f98] = 0x008451e4 SRAM   (state struct)
00018d34  23 5b       ldr      r3, [r4, #0x30]   ; r3 = last accepted sequence
00018d36  5a ec       adds     r2, r3, #1
00018d38  b2 02       cmp      r2, r6
00018d3a  00 c1       bne      #0x18d3e
00018d3c  7f 80       b        #0x18e3e          ; cmd == last+1  -> data block path
00018d3e  01 a0       movs     r0, #1
00018d40  b3 02       cmp      r3, r6
00018d42  17 ca       bge      #0x18d74          ; cmd <= last -> return 0 (ignored)
```
Fall-through (cmd > last+1): 0x18D44 onward (error path, below).

### Command table

Marking: **READ-ONLY** = no flash write or erase reachable from that handler's own code; **DESTRUCTIVE** = writes or erases flash, or resets.

| Command (LE u16, report bytes 9-10) | Handler | Flash effect | Mark |
|---|---|---|---|
| 0xFF00 | 0x18D82: if `[state+0x10]` != 0 calls hook via `bx r3` (0x18FBC); returns 0 | none in this code; the hook is a runtime pointer, value not established | **READ-ONLY** (conditional on hook) [V]/[I] |
| 0xFF01 | 0x18D90: sets `[state+0x20]=1`, snapshots timer REG 0x800740 into `[state+0x2C]`, sets `[state+0x30]=-1` (sequence reset), `[state+0x21]=1`, `[state+0x28]=0x8000`; optional hook at `[state+0x0C]` (0x18DA4-0x18DAA) | none | **READ-ONLY** for flash; it arms the session and resets the sequence counter [V] |
| 0xFF02 | 0x18DF4 (see below) | commit path 0x18CB0 writes flash, then reset via 0x229C | **DESTRUCTIVE** [V] for the write, [I] for which inputs reach it |
| last+1 (data block) | 0x18E3E: CRC check, then 0x18E66 writes 16 bytes at `B + cmd*16` (B = `[state+0x1C]`), reads back and memcmp (0x18E74-0x18E8C) | 16-byte page program at `B + cmd*16` [V]; on mismatch -> error path | **DESTRUCTIVE** [V] |
| 0 (data path with cmd == 0, reached when last == -1 after FF01) | 0x18EB6: sets `[state+0x21]=1`, `[state+0x24]=-1`, then a 16-entry nibble loop against a FLASH table at 0x1E590 (0x18EEA) | not fully traced; no erase/write call seen in the part decoded | **UNKNOWN** (treat as destructive until traced) |
| <= last | 0x18D40-0x18D42: returns 0 | none | **READ-ONLY** (ignored) [V] |
| > last+1 (anything else) | 0x18D44 error path, below | erase + reset (if last >= 0) or reset only | **DESTRUCTIVE** [V] |

Error path 0x18D44-0x18D70 [V]:
```
00018d44  (ldr r3,[r4,#0x14]; cmp r3,#0; beq 0x18d4e; bl 0x18fbc)   ; optional hook at [state+0x14]
00018d4e  23 5b       ldr      r3, [r4, #0x30]
00018d50  00 ab       cmp      r3, #0
00018d52  0d cb       blt      #0x18d70                    ; last < 0 -> reset only
...       (erase loop: r5 = last & 0x3FF00; r0 = (r5<<4) + B; bl 0x12BA0; r5 -= 0x100 while >= 0)
00018d70  e9 97 94 9a bl #0x229c                             ; reset
```
So an out-of-sequence command with last >= 0 erases 4 KB sectors `B + k*0x1000` for k = 0 .. `(last>>8)&0x3FF`, then resets.
With `last = 0` (zero-initialised state at boot [I]), that is one sector at B. With `last = -1` only a reset happens.
This matches the observation that "some other values cause a reboot" [V for the reset, I for the exact trigger set].

### FF02 path (0x18DF4) in more detail [V unless marked]

- Gate `r0` (0x18E00-0x18E16): `r0 = 0` if `[state+0x21] == 0`; otherwise `r0 = 6` if `[state+0x22] == 0`, else `0`.
  So with the zero-initialised state (no FF01), FF02 reaches the commit with `r0 == 0`.
- 0x18E18-0x18E22: if report byte 4 == 9, branch to 0x18E9A (xor-check path); otherwise continue at 0x18E24.
- 0x18E24: `r0 != 0` -> error path (erase + reset). `r0 == 0` -> 0x18E2A: optional hook `[state+0x14]`, then
  `bl 0x18CB0` (commit), then `bl 0x229C` (reset).
- 0x18CB0-0x18CE2 (commit) [V]:
  ```
  00018cb4  movs r3,#0x4b ; str r3,[sp]
  00018cbc  ldr r0,[r4,#0x1c]; adds r0,#8        ; r0 = B+8
  00018cc0  movs r1,#1 ; mov r2,sp ; bl 0x12be0  ; program 1 byte 0x4B at B+8
  00018cc8  movs r3,#0 ; str r3,[sp]
  00018ccc  ldr r3,[r4,#0x1c]; movs r0,#8
  00018cd0  cmp r3,#0 ; bne 0x18cd8              ; if B != 0: r0 = 8 (ABSOLUTE address 0x8)
  00018cd4  ldr r0,[r4,#8]; adds r0,#8           ; else r0 = [state+8]+8
  00018cd8  movs r1,#4 ; mov r2,sp ; bl 0x12be0  ; program 4 zero bytes
  ```
  Read literally, when B != 0 this writes four 0x00 bytes at flash address 0x8. Flash 0x8-0xB currently holds
  `4B 4E 4C 54` = ASCII "KNLT" [V, from the file bytes]. Program can only clear bits, so this also clears the tag.
  This is the most important single finding. It is the only place decoded that touches 0x8, and it is reached from FF02.
  [I] that 0x8 is a boot/image-valid tag. Verify before relying on it.

### Command 1 (header) and size limit [V]

- Reached via the data path when `cmd == 1` and `[state+0x21] != 0` (0x18E5E-0x18E64 -> 0x18F46).
- 0x18F54-0x18F68 builds a u32 LE from report bytes 19-22. 0x18F68-0x18F70: `(size-1) > 0x3FFFE` is rejected
  (0x18F6A-0x18F6E), and `(size & 0xF) == 4` is required (0x18F70-0x18F76). So the staged image is limited to **0x40000
  bytes (256 KiB)**, and the size must have low nibble 4.
- On accept the block count is stored as a halfword at `[state+0x28]` (0x18F8C) and the flag `[state+0x22]=1` (0x18F3E).

## 3. How replies are returned

Not established. What is known: after the parser returns, 0x112EC calls 0x1BE8 with `r0=0x8470E0`, and 0x11058 is called
later. 0x1BE8 touches SRAM 0x8467D1 and 0x846088 and REG 0x800643, but I did not decode it fully. I did not find an explicit
IN-report buffer write with report ID 5 or any reply length in the paths above. The dispatcher builds the 0x52/0x28 constants
in its struct, which may be an echo header, but I have no evidence of that. **Unknown; do not assume a reply format.**

## 4. Flash geometry used by the update path

Let B = `[state+0x1C]`, state = SRAM 0x8451E4 (`ldr` literal at 0x18C8C/0x18CF4/0x18D32 etc.).

- **B is set at runtime. I did not locate its writer.** No literal 0x00020000 is loaded by code (only data-pool words at
  0x51EC, 0x1E5D0, 0x1E5EC, 0x51084, 0x51094 that no code references). B is therefore probably 0x20000, the erased region
  (0x20000 reads `FF FF FF FF` in the file), but that is [I] only.
- Block writes: 16 bytes at `B + cmd*16` (0x18E66-0x18E70, via 0x18CE8 -> 0x12BE0). `cmd` is u16, so the offset can reach
  about 1 MB; the 256 KiB size check on command 1 is the only bound I found [V].
- Header/commit: 1 byte `0x4B` at `B+8` and 4 zero bytes at `0x8` (when B != 0) or `[state+8]+8` (when B == 0) (0x18CB0).
- Erase: 4 KiB sectors (opcode below). Error path erases `B + k*0x1000` for k = 0 .. `(last>>8)&0x3FF` [V].
- Chunking: one 16-byte payload per command; per-chunk CRC16 over the command and payload (report bytes 9-26) at report
  bytes 27-28 (0x18C50 table-driven, reflected, init 0xFFFF per 0x18C5C-0x18C60 and the `ldrh [r6,r0]` table lookup) [V
  structure, I for the polynomial].
- Read-back verify after every block write: 16 bytes read at the same address and `memcmp`'d (0x18E74-0x18E8C) [V].

### Flash primitives (identified by opcode immediate) [V]

| Routine | Opcode (`movs r0,#n` before `bl 0x1E8C`) | Meaning | Address of opcode load |
|---|---|---|---|
| 0x12BA0 | 0x20 | 4 KiB sector erase | 0x12BAE |
| 0x12BBC | 0x03 | read | 0x12BCE |
| 0x12BE0 | 0x02 | page program, split at 256-byte page boundaries (0x12BF0-0x12C02) | 0x12C06 |

Callers of 0x12BA0 that matter: 0x18D66 (error-path erase), 0x1900E (0x18FC4 blank-check-then-erase loop over 4 KiB
sectors, which erases only if the two 4-byte probes at `r5` and `r5+0x800` are not both 0xFFFFFFFF), and 0x19060
(0x19028 erase-to-last loop).

## 5. Boot-selection flag

- Candidate: the word at flash **0x00000008**, bytes `4B 4E 4C 54` ("KNLT"), as established above. It is the only tag the
  decoded update code writes to a fixed address. The commit routine (0x18CB0) writes 0x4B to B+8 and zeros to 0x8.
- I did not find the boot ROM or bootloader code that reads it. The reset vector at 0x0 is `b #0x20` [V].
- Status: **inference**. I have not confirmed what the bootloader does with 0x8 or with B.

## 6. Unresolved and not checked

1. Writer of `[state+0x1C]` (B). Not found.
2. Full behaviour of command 0 (0x18EB6) and the nibble loop against 0x1E590.
3. Reply path (IN report). Not established.
4. Whether the hooks at `[state+0x0C]`, `[state+0x10]`, `[state+0x14]` are ever set (they are zero in BSS if nothing stores them).
5. The 04 52 28 00 gate: not found in the decoded code.
6. `capstone` is not installed for this Python, so tc32ann was not re-run. Decode checked against the earlier listing only.

## 7. Safety summary for the update feature

- **Read-only (no flash write in the handler):** 0xFF00 and 0xFF01. 0xFF01 resets the sequence counter, so a later data
  packet is then checked against it.
- **Destructive:** any data block that passes the CRC and sequence check (writes 16 bytes at B + cmd*16); any command
  that is more than last+1 (erases 4 KiB sectors from B, then resets); any CRC or read-back failure (erase, then reset);
  **0xFF02 with byte 4 != 9 and the `r0 == 0` gate, which commits (writes 0x4B to B+8 and zeros to 0x8 when B != 0, then
  resets).**
- The zero-initialised state at boot appears to make FF02 reach the commit with no FF01 first. That is the one command
  I would not send to the device until the B value and the 0x8 tag are verified.
- Recommended before any live test: confirm B (for example by reading the device's RAM through your SWD/probe tooling if
  available), confirm that 0x8 is the boot tag, and capture a non-destructive exchange with 0xFF00 only.

## 8. Second pass (2026-11-25): verification, callbacks, and RAM loading

Static again. `[V]` = read from the listing; `[C]` = computed against the image
files; `[I]` = inference. This is the stock **Telink SDK OTA server** (FF00
version / FF01 start / FF02 end, `crc32_half` nibble table), which explains most
of the shape below.

### 8.1 State struct at 0x8451E4

| Offset | Address | Meaning | Evidence |
|---|---|---|---|
| +0x04 | 0x8451E8 | slot size used by the pre-erase loop (`[+4]>>2` sectors) | 0x18FD4, 0x146C4 [V] |
| +0x08 | 0x8451EC | the *other* slot's base (0x20000 when running from 0) | 0x14680 [V] |
| +0x0C | 0x8451F0 | start callback, called on FF01 → **0xC624** | set at 0x11B02 [V] |
| +0x10 | 0x8451F4 | FF00 "version" callback. **Never set anywhere** → FF00 is a no-op | no setter in the listing [V] |
| +0x14 | 0x8451F8 | result callback `(err)` → **0xC5E0** | set at 0x11B08 [V] |
| +0x18 | 0x8451FC | session timeout, µs (compared `<<4` against the 16 MHz tick) | set at 0xC642 [V] |
| +0x1C | 0x845200 | **B**, the staging base | written at 0x14686 [V] |
| +0x20/+0x21/+0x22 | | armed / CRC-tracking on / **whole-image CRC passed** | 0x18D96, 0x18DB2, 0x18F42 [V] |
| +0x24 | 0x845208 | running image CRC32 | 0x18EC0, 0x18F0A [V] |
| +0x28 | 0x84520C | (u16) last image block index = `size/16 - 1`; 0x8000 until chunk 1 arrives | 0x18DB8, 0x18F8C [V] |
| +0x2C | 0x845210 | tick at FF01 (timeout base) | 0x18D9C [V] |
| +0x30 | 0x845214 | last accepted chunk index (-1 after FF01) | 0x18DA2, 0x18E96 [V] |

**Writer of B (open item 1):** at boot, 0x14678–0x14686 tests the boot-address
register **REG 0x80063E**. When it is 0 (running from slot 0), `B = [0x8451EC]`,
i.e. the spare slot 0x20000. This is the standard Telink multi-address boot.

### 8.2 Verification the device already does

1. **Per-chunk CRC16** over report bytes 9–26 (0x18E3E). Error **2**.
2. **Per-chunk read-back.** Programs 16 bytes at `B + idx*16`, reads them back
   with 0x12BBC, and compares them with 0x137B0 (0x18E66–0x18E94). Error **3**.
3. **Whole-image CRC32**, chunk by chunk (open item 2 resolved):
   - Chunk 0 (0x18EB6) sets CRC-tracking on and `crc = 0xFFFFFFFF`. It also
     writes image byte 8 (the `K` of `KNLT`) as **0xFF** (0x18CE8), so the
     staged slot isn't bootable until commit writes 0x4B there.
   - For each chunk `idx <= [+0x28]`, the 16 data bytes go through Telink
     `crc32_half` (nibble table at **0x1E590**, `table[1] = 0x1DB71064`) at
     0x18EC2–0x18F0A. That is JAMCRC (CRC-32, no final xor).
   - **Chunk 1** also parses the image size from its data bytes 8–11 = **image
     offset 0x18** (0x18F54). It checks `size-1 <= 0x3FFFE` and
     `(size & 0xF) == 4`, then sets `[+0x28] = size/16 - 1`. **The size is not
     read from the FF01 frame.**
   - **Chunk `[+0x28]+1`** (the one holding the trailer) compares its data bytes
     0–3 with the running CRC (0x18F20–0x18F3A). On a match it sets
     `[+0x22] = 1`; on a mismatch, error **6**.
   - [C] Recomputed with this exact algorithm: `k733_flash.bin` gives 0x8BFAD43F
     and `k733_rpn.bin` gives 0x930A9D43. Both equal their trailers.
4. **Commit gate (FF02, 0x18DF4).** With payload `[last][~last]` (report byte 4
   == 9) it needs `last ^ ~last == 0xFFFF` and `last == [+0x30]` (else error
   **4**). If armed, it also needs `[+0x22] == 1` (else error **6**).

Every error goes to the result callback `[+0x14]` and then to the erase+reboot
path (0x18D44). Errors therefore show up only as the device dropping off USB.

**Consequence for the host:** if the final (trailer) chunk is acked with
next-index `size/16 + 1`, the device has already checked the whole image's
CRC32. A mismatch erases and reboots instead of acking. Together with the
per-chunk read-back, an upload that is fully acked is verified before commit.
The CRC32 covers the bytes as received, not as re-read from flash; the
read-back covers the flash side.

### 8.3 Callbacks

- **0xC624 (start).** Sets flag 0x8462E5 and pauses the rest of the firmware
  (calls 0x11E4 and a delay). Then it sets the timeout to **0x0ABA9500 µs =
  180 s**. This is why FF01 halts the calculator.
- **0xC5E0 (result).** Clears an enable bit. On `err == 0` it also sets
  0x8462BC and analog reg 0x3B bit 3. On failure it shows nothing.

### 8.4 Reply and timeout

- **The reply is built in the parser** at 0x10F84, after dispatch returns. If the
  incoming index equals `[+0x30]` (just accepted), it writes `index+1` into
  report bytes 9–10. On FF01 it writes 0, records the tick, clears six HID key
  report buffers, and sets bit 2 of 0x846D09 (update-mode flag). Re-sending the
  last accepted index is therefore a **safe status ping**: the dispatcher
  ignores it (`idx <= last`) and the parser acks `last+1` again.
- **Timeout.** 0x19028 (from 0x16236) and 0x11058 (from the USB task, gated on
  that flag bit) both erase B and reboot once `tick - [+0x2C] > [+0x18]*16`,
  i.e. after 180 s.

### 8.5 Can any command load and run a dumper in RAM? **No.** [V]

- **No RAM write primitive.** The only writes a host controls are data chunks,
  and they go to flash at `B + idx*16` through the SPI program routine 0x12BE0.
- **No call or jump primitive.** The three callbacks are pointers in SRAM that
  only firmware code sets (0x11AFC–0x11B08, 0xC642). Nothing in the report path
  writes them.
- **No overflow.** The parser copies a fixed 33 bytes into 0x8470E0 (0x112DC),
  then 0x14 bytes from report byte 9 into the dispatcher frame at `sp+0xD` in a
  0x24-byte frame (0x10FC8). That is in bounds, and every field is used
  fixed-width.
- **Staging into slot B doesn't execute anything.** Code there only runs after
  FF02 commits it and the device reboots into it. At that point it *is* the
  firmware.

The practical routes to a dumper are therefore:
1. **A patched firmware with a read command.** The FF00 slot is the natural
   hook: the dispatcher already calls `[0x8451F4]` on FF00 when it is non-zero,
   with `r0` = the request struct. A patch could install a handler that copies
   16 bytes from a requested address into the report buffer at 0x8470E0, which
   the parser then sends back as the reply. Unverified: whether a reply goes out
   when the device is not armed (0x1BE8 is still undecoded).
2. **SWire**, which already reads flash directly (and, on Telink, can write SRAM).

### 8.6 Hazard found: chunks past the image are written unchecked, to 24-bit addresses

- With `idx > [+0x28]+1`, 0x18F0E falls through to the write with no CRC
  tracking (only the per-chunk CRC16 and read-back still apply). The index is a
  u16, so writes can reach `B + 0xFFFF0` = 0x11FFF0.
- The SPI primitives (0x1E8C erase/program, 0x1DDC read) send the address raw,
  with no masking [V].
- On a 512 KiB part, the address bits from A19 up are very likely ignored
  [I, part not identified]. Then `B + 0x60000` **wraps to 0x0, the live
  slot A**.
- The error path makes this worse. It erases `(last & 0x3FF00) >> 8` + 1 sectors
  from B, so a failure with `last >= 0x6000` would erase through 0x80000 and wrap
  into slot A.
- Today's scripts never go past the trailer chunk, so this isn't reachable in
  normal use. **Never send a chunk index above `size/16`.**

### 8.7 Section 6 status

1. B writer: **resolved** (8.1).
2. Command 0 / nibble loop: **resolved**. It is the CRC32 init and accumulate
   step (8.2).
3. Reply path: **largely resolved** (8.4). The IN-report send (0x1BE8) is still
   undecoded.
4. Hooks: start and result are set; the FF00 hook never is (8.1).
5. Magic gate: proven on hardware (HANDOFF). Still not located in the listing.
