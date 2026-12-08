# Decompiling Telink TC32 firmware with Ghidra on Windows

Research notes for the Redragon K733 numpad (eVision VS11K34A = rebranded Telink TLSR8270,
TC32 core). Target: readable decompiled C for the calculator / keyscan / 7-segment display
logic, in service of adding an RPN mode.

**Date of research:** 2026-11-24. Every repository below was checked to exist via the GitHub
API at that date; where I say "verified" I read the actual file contents, not a blog summary.

**Bottom line up front:** the situation is much better than the premise of the question
assumes. There is a well-tested, MIT-licensed, prebuilt Ghidra 12.x TC32 extension with full
p-code semantics — so Ghidra's decompiler works on TC32 out of the box once installed. Skip to
[the recommendation](#ranked-recommendation).

---

## 1. Ghidra TC32 processor / SLEIGH modules

A SLEIGH module that implements p-code semantics *does* give you Ghidra's real decompiler
(the C view), not merely disassembly. That distinction is the crux here: the oldest and
most-linked TC32 module has no p-code, which is why the folklore "Ghidra can't decompile TC32"
persists. Newer modules do have it.

### 1a. aleph-void/Ghidra-Rare — TC32 module *(recommended)*

- **URL:** https://github.com/aleph-void/Ghidra-Rare
- **Module README:** https://github.com/aleph-void/Ghidra-Rare/blob/main/TC32/README.md
- **Releases (prebuilt):** https://github.com/aleph-void/Ghidra-Rare/releases
- **Verified:** yes — I read `TC32/README.md`, `TC32/data/languages/tc32.pspec`,
  `TC32/extension.properties`, and the v1.1.0 release asset list.

**Decompiler:** yes. `extension.properties` reads literally
`description=TC32 processor module: SLEIGH disassembly and p-code semantics.` The README's
results table states: *"Full p-code: ALU with ARMv4T N/Z/C/V rules ... all load/store forms,
push/pop/ldm/stm lists, branches, `tjl` calls, `tjex`/`tmov pc`/`tpop {pc}` returns, CPSR/SPSR
moves and `treti`."*

**Ghidra versions:** developed on Ghidra 12.1.4; release builds are published for the three
newest Ghidra releases — currently **12.1.3, 12.1.4 and 12.2**. v1.1.0 (2026-11-05) ships
`ghidra_12.1.3_PUBLIC_20261105_TC32.zip`, `ghidra_12.1.4_PUBLIC_20261105_TC32.zip` and
`ghidra_12.2_PUBLIC_20261105_TC32.zip`, plus a `SHA256SUMS` file. **This is the only TC32
option with a prebuilt, version-matched extension zip** — which on Windows means no Gradle, no
`sleigh.bat`, no JDK/build toolchain.

**Maintenance:** active. Repo last pushed 2026-11-16; TC32 module created 2026-11-01;
two releases in three weeks.

**Language ID:** `TC32:LE:32:default`. Includes an ELF extension (`TC32_ElfExtension`) with a
relocation handler and an opinion file that auto-detects `tc32-elf` ELFs.

**Verification evidence** (unusually strong for a hobby processor module, and the reason I rank
it first):

| Area | Result as stated in the README |
|---|---|
| Decode | Differential against Telink's own `tc32-elf-objdump`, **0 unexplained**: all 65,536 halfwords (56,752 exact, 8,784 both invalid); 151,552 `tjl` pair slots; 50,000 random words. 2,177/2,177 constructors reached |
| Assembler round-trip | 55,965 of 56,752 valid halfwords round-trip identically through `tc32-elf-as`; the remaining 768 + 19 are individually explained |
| Semantics | Emulator, 56/56 hand-computed cases |
| Real code | 20 Telink `tc_platform_sdk` B85 driver demos built with `tc32-elf-gcc`: 92,476 instructions all identical to objdump at the same addresses, **2,754 functions decompiled with 0 failures, 0 timeouts, 0 bad-instruction data** |

**Licensing / provenance:** MIT, and explicitly clean-room: *"No earlier TC32 Ghidra, IDA,
Binary Ninja or radare2 module and no Telink GCC/binutils source was read."* Its primary
sources are (a) Telink's `tc32-elf` toolchain run **as a black box** (objdump/as/gcc, with the
`tc32-elf-objdump` SHA-256 recorded), (b) `telink-semi/tc_platform_sdk` (Apache-2.0, pinned
commit) for the startup files, image header and memory map, and (c) ARM's public ARMv4T Thumb
documentation.

> **Note on a conflict in the search results.** Web search surfaced a claim (from
> `coleleavitt/unlace` PR #390, an unrelated third-party repo) that the TC32 module "vendors
> the upstream code unchanged", contradicting the clean-room claim. I did not verify that PR,
> and it is not evidence about Ghidra-Rare itself. Ghidra-Rare's own README distinguishes
> carefully between modules it wrote and "community modules" it forks with credit under the
> original licence, and TC32 is listed in the former group. Separately, the licensing concern
> that motivated the clean-room rewrite has since evaporated: rgov added an MIT licence to the
> original module on 2026-11-01 (issues #5/#6). So both families are now usable licence-wise.

**Known gaps** (stated honestly by the author, and none of them block this project):

- `tserv` (software interrupt) is a `pcodeop` — no vector is documented. The compiler never
  emits it.
- Mode-banked `sp`/`lr` (IRQ vs SVC) are modelled as one register set.
- `tjl` to a `tjex rN` call-via stub shows as an unrecovered jump table in the decompiler
  (GCC's `_call_via_rN`) — *a limitation shared with Ghidra's own ARM Thumb module*.
- Unverified: hardware behaviour of encodings the compiler never emits (`tjex` with bit 7 set,
  empty register lists, `treti` without `pc`, whether `tjl` sets `lr` bit 0).

### 1b. ranma/Ghidra_TELink_TC32 — the live community fork

- **URL:** https://github.com/ranma/Ghidra_TELink_TC32
- **Verified:** yes — read `README.md`, `Telink_TC32.ldefs`, `Telink_TC32.pspec`, commit log.

**Decompiler:** yes. This is the fork lineage that added p-code. Chain:
`rgov` → `trust1995` (added p-code, Aug 2019) → `ranma` (fix-ups, 2026). The README states
*"decompilation is working well with several tested TC32 ELFs."*

**Maintenance:** moderately active — last pushed 2026-09-27, with ~12 commits in Sept 2026
(call fixups for indirect calls via `r3`, `__divsi3`/`__udivsi3`/`__modsi3`/`__umodsi3`
fixups, DWARF register mappings, default memory blocks and symbols, `tneg`→negate fix,
`tjex`→jump fix, switch tables via `mov pc,X`).

**Language ID:** `Telink_TC32:LE:16:default` (note: size 16, vs Ghidra-Rare's 32).

**Ghidra versions:** **unstated, and this is the main risk.** There is an open, unanswered
issue on the parent repo — https://github.com/rgov/Ghidra_TELink_TC32/issues/2, *"On Ghidra
11.0 doest work"* — with no diagnostic detail; rgov asked for more information and got none.
The module ships only `.slaspec` source and no `.sla`, no `build.gradle` and no
`extension.properties`, so it installs the old way (drop the folder into
`Ghidra/Processors`), and on a modern Ghidra you may have to compile the SLEIGH yourself.
I could not confirm it builds on Ghidra 12.x.

**Big advantage over Ghidra-Rare:** its `pspec` ships ~300 named Telink peripheral register
symbols (`reg_gpio_pa_out`, `reg_usb_ep1_dat`, `reg_tmr0_tick`, `reg_irq_mask`, …) at their
`0x800000`-space addresses. That is genuinely valuable for keyscan/display work, and it is
mineable independently of which module you choose (see step 6 of the recommendation).

**Bug to be aware of if you use it:** two symbols in `Telink_TC32.pspec` have malformed
addresses that look like a bad search-and-replace and may make Ghidra reject the pspec:

```xml
<symbol name="reg_usb_mic_dat0" address="RAM:0x80RAM:0x801800"/>
<symbol name="reg_usb_mic_dat1" address="RAM:0x80RAM:0x801802"/>
```

These should read `RAM:0x801800` and `RAM:0x801802`. Delete or fix both lines.

Its `pspec` memory map (useful, and it agrees with Ghidra-Rare's):

```xml
<memory_block name="FLASH" start_address="RAM:0x000000" length="0x800000" initialized="true"/>
<memory_block name="REGS"  start_address="RAM:0x800000" length="0x040000" mode="rwv" initialized="false"/>
<memory_block name="SRAM"  start_address="RAM:0x840000" length="0x010000" mode="rw"  initialized="false"/>
<symbol name="Reset" address="RAM:0x000000" entry="true"/>
<symbol name="IRQ"   address="RAM:0x000010" entry="true"/>
```

### 1c. trust1995/Ghidra_TELink_TC32 — historical

- **URL:** https://github.com/trust1995/Ghidra_TELink_TC32
- Fork of rgov. Last pushed **2019-08-25**; the `.slaspec` grew from 9,474 to 25,752 bytes,
  which is the p-code implementation. Superseded by `ranma`, which is this plus 2026 fixes.
  The author has publicly said (rgov issue #3) he has moved on and will not return to it.
  **Use `ranma` instead.** No licence file of its own (inherits rgov's now-MIT upstream).

### 1d. rgov/Ghidra_TELink_TC32 — the original, disassembly only

- **URL:** https://github.com/rgov/Ghidra_TELink_TC32
- **Decompiler: NO.** This is the one that produces no usable C. Code is unchanged since
  **2019-04-20**; the only 2026 commit is "Add MIT license" (2026-11-01). 40 stars, so it is
  the one every blog post links to — hence the misconception.
- Historically valuable for *how* it was made: rgov reverse-engineered Telink's compiled
  `objdump`, found it reuses binutils' Thumb disassembler from `arm-dis.c`, extracted the
  opcode mask/value/format tables, and generated SLEIGH from them with `generate_sleigh.py`.
  It also redistributes the `tc32-elf-*` toolchain binaries, including **`toolchain/win32/bin/`**
  — handy on Windows for a second-opinion `tc32-elf-objdump`.
- Open issue #4 questions the 32-bit `tjl` decoding; the reporter then confirmed Ghidra and
  Telink's own `objdump` agree, so it is not a module bug (see §5 — it was a load-address
  mistake).
- Other forks (`nstarke`, `scriptkitz`, `jn7163`, `fstark-world`, `hongfadg2018`, `mfkiwl`)
  are stale mirrors; `nstarke`'s recent `pushed_at` is a fork sync, its commit log ends in
  2019. Nothing to gain there.

### 1e. Not a module, but relevant

- **jgus-org/8bitdo-2c-re-flake** — https://github.com/jgus-org/8bitdo-2c-re-flake — MIT, very
  actively pushed (2026-11-24). A Nix workbench for 8BitDo Ultimate 2C TC32 firmware that
  wires Ghidra + the Telink TC32 module together. Verified to exist; it is a Nix flake, so of
  limited direct use on Windows, but it is proof of a working end-to-end TC32 Ghidra setup and
  worth reading for workflow ideas.
- **retsimx/tlsr8266_mesh** — https://github.com/retsimx/tlsr8266_mesh — MIT, pushed
  2026-11-25. Replaces TLSR8266 BLE mesh firmware with Rust. Its README credits trust1995's
  TC32 spec for the reverse engineering. Good evidence the SLEIGH route carries a real project
  all the way to shipping replacement firmware.

---

## 2. The IDA alternative (brief)

I found **no TC32 processor module for IDA Pro** — not official, not community. Searches for
IDA/TC32/Telink modules returned only Ghidra projects. Notably, Ghidra-Rare exists specifically
to port a large catalogue of IDA processor modules
(`Mr-wolf-is-me/IDA-Processor-Modules`) to Ghidra, and its TC32 entry is marked
*"Clean-room; the community module (rgov/Ghidra_TELink_TC32) had no license"* — i.e. there was
no IDA module to port from. TC32 is also absent from IDA's built-in processor list as far as I
can tell.

So IDA is not a route: you would have to write the processor module yourself, and in IDA a
processor module gives you **disassembly only** — the Hex-Rays decompiler supports a fixed set
of architectures (x86/x64, ARM, PPC, MIPS, RISC-V…) and cannot be extended to a new ISA by a
third party. Ghidra is strictly better here, because SLEIGH p-code feeds the generic decompiler
for *any* language you define. **Ghidra is the right tool; don't spend time on IDA.**

---

## 3. The "transcode to Thumb" route

**Verdict: technically very sound, remarkably cheap to implement, well-documented by primary
sources — but unnecessary for decompilation now that 1a exists. Its real value is as the
*patching and compiling* path, which is where this project ends up anyway.**

### How different is TC32 from ARM Thumb, exactly?

Almost not at all. The answer is a 32-entry lookup table.

From **goyamamoto/llvm-tc32** (https://github.com/goyamamoto/llvm-tc32), README, verbatim:

> TC32 executes ARMv4T Thumb-1 without ARM state. Each 16-bit TC32 instruction is the Thumb
> halfword with the same meaning, its top five bits assigned differently; the other eleven
> bits, and so every register, immediate and branch field, are Thumb's.

That is the whole difference: **a bijective permutation of the top 5 bits of each halfword.**
Register fields, immediates, branch offsets, and the `tjl`/BL pair structure are all
bit-identical to Thumb.

### The authoritative encoding table

**goyamamoto/tc32-devtools**, file `common/tc32isa.py` — 38 lines, Apache-2.0:
https://github.com/goyamamoto/tc32-devtools/blob/main/common/tc32isa.py

```python
# TC32 top five bits -> Thumb top five bits.
TOP = [0x08, 0x09, 0x0a, 0x0b, 0x10, 0x11, 0x12, 0x13, 0x0e, 0x0f, 0x0c, 0x0d, 0x16, 0x17, 0x14, 0x15,
       0x1c, 0x1d, 0x1e, 0x1f, 0x04, 0x05, 0x06, 0x07, 0x1a, 0x1b, 0x18, 0x19, 0x02, 0x03, 0x00, 0x01]

def to_thumb(hw):
    return (TOP[hw >> 11] << 11) | (hw & 0x7FF)
```

Its docstring states the table *"is checked against Telink's own tc32-elf-objdump on all
65,536 values and 65,536 BL pairs."* **I verified this table independently** by deriving the
mapping by hand from the 60-row TC32↔Thumb opcode table in ranma's README (see below) — all 32
entries agree, and the result is a clean bijection.

The same file documents the handful of **genuinely TC32-only instructions**, which live in
Thumb's undefined space and therefore have no Thumb equivalent:

```
0x6bc0-0x6bdf  tmcsr / tmrcs / tmssr / tmrss   (CPSR/SPSR <-> register)
0x6800-0x69ff  treti {list}                    (pop, then CPSR = SPSR)
0xcf00-0xcfff  tserv                           (software interrupt)
```

These appear essentially only in the startup code and the IRQ entry/exit, so they are not a
practical obstacle for calculator logic.

### Documentation of the encoding differences

Three independent primary sources, all of which I read:

1. **ranma's README** — https://github.com/ranma/Ghidra_TELink_TC32 — a full ~60-row table of
   `TC32 encoding / TC32 mnemonic / ARM Thumb-I analogue / ARM Thumb encoding`, down to the bit
   pattern. The single best human-readable reference. Also documents the five TC32-specific
   instructions and notes that `tnop` is `0x06c0` where Thumb's `NOP` is `0x46c0` (both
   `mov r8, r8`), and that ARMv4T patents expired around 2015.
2. **tc32-devtools `common/tc32isa.py`** — the machine-readable table, objdump-verified.
3. **Ghidra-Rare's `TC32/README.md`** — an "Encoding map" table by major-opcode range.

### Is Telink's binutils/GCC source published?

**No — and that is a straight GPL compliance failure on Telink's part.** I listed all 40+
repos in the `telink-semi` GitHub org (https://github.com/telink-semi): there are many SDKs
(`tc_platform_sdk`, `tl_ble_sdk`, `tl_zephyr`, `hal_telink`, …) but **no binutils, GCC or
toolchain-source repository**. rgov's README made the same observation in 2019. Telink ships
`tc32-elf-gcc` as GCC 4.5.1 / binutils 2.20 **binaries only**, via the IDE, the VS Code
extension (`tc32_130_Linux.tar.xz`) and community mirrors such as
https://github.com/flyskywhy/tc32 (binaries for Windows/Linux/macOS; verified to exist, no
licence file, no source).

So the "authoritative binutils `opcodes/` source" you hoped for **does not exist publicly.**
Everything above is reverse-engineered from the shipped binaries — but it is reverse-engineered
*exhaustively and verified against them*, which for our purposes is just as good, arguably
better.

### What a transcode route would actually cost

~15 lines of Python: read the dump, apply `to_thumb()` to every halfword in the code region,
write it out, then load the result in Ghidra as `ARM:LE:32:v4t` / Thumb with the mature ARM
decompiler. I **tested exactly this** on `k733_flash.bin` (transcoding `0x0`–`0x20000`) and
disassembled the result with Capstone in Thumb mode:

```
=== 0x0000
  0000: 0ee0       b #0x20              <- reset vector
=== 0x0020
  0020: 0022       movs r2, #0          <- real startup code
  0022: 6e23       movs r3, #0x6e
  0024: 0132       adds r2, #1
  0026: 9a42       cmp  r2, r3
  0028: fcdd       ble  #0x24           <- a tidy calibration/delay loop
  002a: 1848       ldr  r0, [pc, #0x60]
  002e: 0160       str  r1, [r0]
=== 0x01d0
  01d0: 00b5       push {lr}            <- IRQ handler prologue
  01d2: ffb4       push {r0, r1, r2, r3, r4, r5, r6, r7}
  01d4: d8bb       cbnz r0, #0x24e      <- MISDECODE: really TC32 `tmrss r0`
  01d6: 4146       mov  r1, r8
  01d8: 4a46       mov  r2, sb
  01e0: 3fb4       push {r0, r1, r2, r3, r4, r5}
  01e2: 01f0c1fa   bl   #0x1768
  01e6: 3fbc       pop  {r0, r1, r2, r3, r4, r5}
```

That is clean, obviously-correct ARM Thumb — strong empirical confirmation that both the table
and the load address are right. The one bad line is exactly the predicted failure mode: the
original halfword at `0x1d4` is `0x6bd8`, inside the documented `0x6bc0-0x6bdf`
`tmcsr/tmrcs/tmssr/tmrss` range (`tmrss r0`); it transcodes to `0xbbd8`, which a Thumb decoder
reads as the Thumb-2 `CBNZ`.

**Why I still rank it below 1a:**

- **It corrupts data.** The permutation is only meaningful on code. Applied blindly it mangles
  literal pools, the 7-segment font table at `0x1C78C`, the HID report descriptors at
  `0x1D204`/`0x1DB30`/`0x1DB90`, and the VID at `0x1E8C1`. You would need code/data ranges up
  front — which is what you were using Ghidra to discover.
- The ~5 TC32-only instructions misdecode (as shown), silently and plausibly.
- You end up reasoning about a derived artefact, so every patch needs re-encoding back through
  `to_tc32()` before it touches the chip.
- Ghidra-Rare already gives you a *correct* decompiler with no transformation, and its
  real-code test shows 2,754/2,754 functions decompiling cleanly.

**Where it genuinely wins:** it unlocks a **modern compiler** for TC32, which you will need to
write RPN logic rather than hand-assemble it. Telink's own toolchain is GCC 4.5.1 (2010-era);
both of these let you use current clang:

- **goyamamoto/tc32-devtools** — https://github.com/goyamamoto/tc32-devtools — Apache-2.0,
  pushed 2026-10-09. Build with mainstream `clang`/`ld.lld` for `thumbv4t-none-eabi`, then
  `compiler/thumb2tc32.py` re-encodes the linked image to TC32, with byte-for-byte
  `image_check.py` and instruction-form `forms_check.py` validation against Telink's own usage.
  Also ships **`tc32emu`, a TLSR8278 emulator** (timers, interrupt controller, flash, GPIO, USB
  device controller, suspend, BLE/2.4GHz radio) — meaning **you can test an RPN build before
  flashing it**. And `compiler/tc32_flow.py` *"follows the control flow of a raw image without
  symbols, such as a vendor image"* — written for precisely our situation. Single-command
  `tc32-cc` Go binary available. The README notes ZMK ports for three TLSR8278 keyboards are
  built with this path and in daily use.
- **goyamamoto/llvm-tc32** — https://github.com/goyamamoto/llvm-tc32 — Apache-2.0 WITH
  LLVM-exception, branch `tc32/23.1.2`, pushed 2026-10-06. LLVM 23.1.2 that emits TC32
  encodings *directly*: `clang --target=thumbv4t-none-eabi -mcpu=tc32 -mthumb`, with TC32
  support in the assembler, **disassembler** and `ld.lld`. So `llvm-objdump -d` disassembles
  TC32 natively. Requires building LLVM yourself (CMake + Ninja), which on Windows is the main
  cost. Caveat: 0 stars, single author — young, though the verification discipline is high.

Both are new (Oct 2026) and low-visibility; treat them as promising rather than battle-hardened,
but note that both document their verification in unusual detail.

---

## 4. Prior published Telink reverse-engineering work

Short version: **the well-known Telink RE projects solved *dumping*, not *decompiling*.** They
are why you can read the flash at all — and you have already done that part.

- **rbaron/m6-reveng** — https://github.com/rbaron/m6-reveng — MIT, 68 stars, last pushed
  2021-06-29. Verified: read the README. Target is a $7 M6 fitness band (Telink TLSR8232).
  Its contribution is the **SWire/SWS** path: an STM32 Blue Pill as a SWire bridge (flashing
  pvvx's precompiled `TlsrTools` STM32 binary) plus rbaron's own Python client
  (`tlsr82-debugger-client.py`) for `get_soc_id`, `dump_ram`, `dump_flash`. It documents the
  chip-ID register at `0x007e`. **It contains no disassembler, no Ghidra project, and no
  processor module** — I grepped the README for ghidra/ida/disas/decompil/tc32/objdump/sleigh
  and got zero hits. The repo is dumps (`dumped/flash.bin`, `dumped/ram.bin`) plus
  **example programs built against the Telink SDK** (`ble-adv`, `ble-scanner`,
  `ble-b-parasite-tracker`) — i.e. it pivoted to writing *new* firmware rather than decompiling
  the stock image. Those examples are still a useful reference for TLSR SDK idioms.
- **pvvx/TLSRPGM** — https://github.com/pvvx/TLSRPGM — 93 stars, last pushed 2026-11-21, very
  much alive. Verified: read the README. A SWire programmer: `TlsrPgm.py` plus firmware for a
  TLSR8253 (TB-03F/TB-04-KIT) or TLSR8269 bridge, with commands `rf` (read flash to file), `we`,
  `wf`, `es`, `rs`/`ws` (registers), `bkp`, `stp`, etc. Tested on TLSR8208/8250/8251/8253/8258/
  8266/8269. Predecessor: `pvvx/TlsrTools`. **Purely a programmer/dumper — no disassembly or
  decompilation.** pvvx is the person who reverse-engineered the SWire protocol in the first
  place; essentially all TLSR dumping work descends from this.
- Nobody in this lineage published decompiled TC32 C. The decompilation thread is a separate
  one, and it runs rgov (2019) → trust1995 (2019) → ranma (2026) → Ghidra-Rare (2026), plus
  goyamamoto's compiler/emulator work (2026).

---

## 5. Binary loading settings for `k733_flash.bin`

These I verified directly against your dump rather than taking on trust.

### Flash is memory-mapped at `0x00000000` — load the raw image at base 0

Agreed by three independent sources: Ghidra-Rare's `tc32.pspec` comment (*"flash image executed
from 0x0 ... peripheral registers at 0x800000, SRAM from 0x840000"*, derived from the SDK's
`boot.link`), ranma's `pspec` `FLASH` block at `RAM:0x000000`, and the SDK itself
(`project/tlsr_tc32/B85/boot.link`, `chip/B85/boot/cstartup_flash.S` in
https://github.com/telink-semi/tc_platform_sdk).

Memory map to use:

| Block | Start | Length | Notes |
|---|---|---|---|
| FLASH | `0x00000000` | `0x80000` (your 512 KB; spec allows up to `0x800000`) | initialized, from the dump |
| REGS | `0x00800000` | `0x10000`–`0x40000` | peripherals, uninitialized, **mark volatile** |
| SRAM | `0x00840000` | `0x10000` | uninitialized, rw(x) |

> **This is the mistake behind rgov issue #4.** The reporter loaded a raw flash dump at base
> `0x840000` (the SRAM address) and then found `tjl` targets landing in `0x850000`/`0x860000`,
> far beyond the chip's 64 KB of SRAM, and suspected a decoder bug. Telink's own `objdump` on
> the same bytes produced the identical (correct) offsets. The module was fine; the load address
> was wrong. **Load flash at 0, not at `0x840000`.**

### Vector table and entry point

There is no ARM-style table of *pointers*. Offsets `0x0` and `0x10` hold **`tj` (branch)
instructions**, so you must disassemble them, not dereference them. Both Ghidra-Rare's and
ranma's pspec mark them as entry points automatically (`__reset` / `__irq_entry`).

Your first 8 bytes, `0e 80 00 00 00 00 5d 02`, decode exactly as expected:

| Offset | Halfword | Decode | Resolves to |
|---|---|---|---|
| `0x0000` | `0x800e` | `tj` with 11-bit offset `0x00e` → `0 + 4 + (14 × 2)` | **`0x0020` = reset entry point** |
| `0x0010` | `0x80de` | `tj` with offset `0x0de` → `0x10 + 4 + (222 × 2)` | **`0x01D0` = IRQ handler** |

I confirmed both targets contain sensible code (reset → `tmovs r2,#0`; IRQ → `tpush {lr}`,
`tpush {r0-r7}`, high-register saves, `tjl`). The bytes at `0x02`–`0x07`
(`00 00 00 00 5d 02`) are header fields, not instructions, and `KNLT` at `0x08` is the Telink
image magic — all three of these (vector at 0, `KNLT` at 8, IRQ at `0x10`) are documented in
the SDK's `cstartup_flash.S` and cited in Ghidra-Rare's pspec comment. **So: set the entry
point at `0x0020`, not `0x0000`.**

### Analysis settings

- **Enable "Aggressive Instruction Finder"** in Auto Analyze. Ghidra-Rare quantifies why: on
  the SDK's `BQB_EMI_Demo.bin`, default analysis found 3,881 of 7,430 instructions and 69
  functions; with Aggressive Instruction Finder, 6,519 instructions and 119 functions — *"all
  identical to objdump and no false code."* Telink firmware dispatches heavily through
  function-pointer tables, which default analysis cannot reach. Your keyscan and calculator
  code is very likely behind such a table.
- Mark the `REGS` block **volatile**, or the decompiler will fold repeated peripheral reads
  (fatal for understanding keyscan polling and display refresh).
- Your `0xEE`-filled 128-byte gaps (~21 of them) will produce garbage functions and broken
  control flow. **Wait for the clean dump before investing in annotation**, or you will spend
  effort on artefacts. If you want to start now, define the known gap ranges as
  non-code/undefined bytes so the analyser does not chase them.

### Known landmarks as starting points

Work backwards from data to code via cross-references — the fastest route to the calculator:

| Offset | What | How to use it |
|---|---|---|
| `0x1C78C` | 7-segment font table `3F 06 5B 4F 66 6D 7D 07 7F 6F` | Define as `byte[10]`, then **follow xrefs** — the referencing function is your digit-to-segment renderer, and its callers are the display layer. **Start here.** |
| `0x1D204`, `0x1DB30`, `0x1DB90` | USB HID report descriptors | Define as data; xrefs lead to the USB descriptor tables and HID plumbing |
| `0x1E8C1` | USB VID `0x320F` | Confirms the device descriptor region |
| `0x00800580`+ | GPIO registers (`reg_gpio_pa_in/out/oen`…) | The keyscan matrix and segment drive will hammer these — label them (see step 6 below) |

---

## Ranked recommendation

### 1. Install the Ghidra-Rare TC32 extension. Do this first. *(high confidence)*

It is the only TC32 option that is simultaneously MIT-licensed, p-code complete, verified
against Telink's own toolchain across all 65,536 encodings *and* 20 real firmware images, and
**shipped as a prebuilt zip matching current Ghidra on Windows**. There is no build step. If it
works — and the evidence that it will is strong — you are done researching and can start
reverse-engineering the calculator today.

Concrete steps:

1. Install **Ghidra 12.1.4** (or 12.1.3 / 12.2) for Windows from
   https://github.com/NationalSecurityAgency/ghidra/releases — the version **must** match the
   extension zip you download.
2. From https://github.com/aleph-void/Ghidra-Rare/releases (v1.1.0), download
   `ghidra_12.1.4_PUBLIC_20261105_TC32.zip` (or the 12.1.3 / 12.2 variant). Grab `SHA256SUMS`
   and check it.
3. In Ghidra: **File → Install Extensions → `+`**, select the zip, OK, then **restart Ghidra**.
   (Equivalently, unzip into `%USERPROFILE%\.ghidra\.ghidra_12.1.4_PUBLIC\Extensions\`.)
4. **File → Import File** → `k733_flash.bin`. Set **Language** to `TC32:LE:32:default`
   (the magnifier → filter on "TC32"). Under **Options…**, set **Base Address `0x00000000`**.
   Do *not* let it default elsewhere.
5. Say **No** to auto-analysis at first. Open **Window → Memory Map** and:
   - confirm the flash block is at `0x0` with length `0x80000`;
   - add `REGS` at `0x00800000`, length `0x10000`, **rw + volatile**, uninitialized;
   - add `SRAM` at `0x00840000`, length `0x10000`, rw, uninitialized.
6. Disassemble `0x0000` (you should see `tj 0x0020`), then make `0x0020` a function —
   that's reset. Same for `0x0010` → `0x01D0` (IRQ).
7. Now **Analysis → Auto Analyze**, with **Aggressive Instruction Finder enabled**.
8. Open the Decompile window on a function and confirm you get C. **This is the go/no-go
   check.** If you see real C, proceed; if you see only disassembly, something is misinstalled.
9. Go to `0x1C78C`, define the 10 bytes as `byte[10]`, name it `seg7_font`, and press
   **Ctrl-Shift-F** for references. Follow them up the call graph — that is your display code,
   and the calculator logic sits one or two frames above it.

### 2. Label the peripheral registers. *(cheap, large readability win)*

Ghidra-Rare's pspec deliberately defines only the memory blocks, not register names. Pull the
~300 names from **ranma's `Telink_TC32.pspec`**
(https://github.com/ranma/Ghidra_TELink_TC32/blob/master/Telink_TC32/data/languages/Telink_TC32.pspec)
— they are plain `<symbol name=... address="RAM:0x8005xx"/>` lines — and apply them as labels
with a short Ghidra Python script, **or** take them from the authoritative source,
`chip/B85/drivers/register.h` in https://github.com/telink-semi/tc_platform_sdk, via Ghidra's
**Parse C Source** (redefine the `REG_ADDR*` macros as integers first, as ranma's README
describes). Watch for the two malformed `reg_usb_mic_dat*` lines noted in §1b. Without this,
keyscan and display code reads as `*(uint8_t*)0x800583 = x`; with it, `reg_gpio_pa_out = x`.

### 3. If and only if step 1 fails: ranma/Ghidra_TELink_TC32. *(fallback)*

`git clone https://github.com/ranma/Ghidra_TELink_TC32`, fix the two malformed pspec symbols,
copy the `Telink_TC32` folder into `<ghidra>\Ghidra\Processors\`, restart, and pick
`Telink_TC32:LE:16:default`. If Ghidra will not load the language you will need to compile the
SLEIGH — `<ghidra>\support\sleigh.bat` against `Telink_TC32.slaspec` — and be ready to fix
`.slaspec` syntax that modern SLEIGH rejects (cf. the unresolved "Ghidra 11.0 doesn't work"
issue). Budget real time for this; it is why it ranks third despite being a good module.

### 4. In parallel, for building the RPN patch: tc32-devtools. *(not a decompilation route)*

Decompiling tells you what the firmware does; you still have to *write and flash* new code, and
Telink's GCC 4.5.1 is a poor place to do that. `git clone
https://github.com/goyamamoto/tc32-devtools`, install a current LLVM (clang + ld.lld) for
Windows, build `go/cmd/tc32-cc`, and run `sh checks/run_checks.sh` to confirm the setup. Two
things here are disproportionately valuable for this project:

- **`tc32emu`** — boot and test an RPN build, including USB HID, *before* flashing hardware.
- **`compiler/tc32_flow.py`** — control-flow recovery over a raw vendor image with no symbols,
  which is a useful cross-check on Ghidra's function discovery (and on your `0xEE` gaps).

### 5. Transcode-to-Thumb: keep in your pocket, don't lead with it. *(~15 lines if needed)*

Use the `TOP` table from `tc32-devtools/common/tc32isa.py` (reproduced in §3; I verified it
against the firmware). Worth doing in two situations: (a) you hit a function Ghidra-Rare's
p-code models badly and want Ghidra's mature ARM decompiler for a second opinion — transcode
*just that function's byte range* and load it as a small `ARM:LE:32:v4t` Thumb blob, which
sidesteps the data-corruption problem entirely; or (b) you want `llvm-objdump` / Capstone as a
third-party disassembly cross-check. Do **not** transcode the whole image as your primary
workspace: it mangles the font table, the HID descriptors and every literal pool, and it
misdecodes `treti`/`tmcsr`/`tmrss`/`tserv`.

### Not recommended

- **rgov/Ghidra_TELink_TC32** as your working module — no p-code, so no decompiler; code frozen
  since 2019. Still worth cloning for its `toolchain/win32/bin/tc32-elf-objdump.exe`, which
  gives you an independent Windows disassembler to sanity-check Ghidra against.
- **trust1995/Ghidra_TELink_TC32** — strictly superseded by ranma.
- **IDA** — no TC32 module exists, and even with one you would get disassembly only; Hex-Rays'
  decompiler cannot be extended to a new ISA.
- **Writing your own SLEIGH module** — Ghidra-Rare's objdump-differential results across all
  65,536 encodings would take weeks to match. No reason.

### Honest statement of uncertainty

- I verified every repository exists and read the key files (READMEs, `.pspec`, `.ldefs`,
  `extension.properties`, `tc32isa.py`, commit logs, issue threads, release asset lists) via
  the GitHub API. **I did not install Ghidra or run the extension**, so "step 1 works" rests on
  the author's published verification results, not my own test. The go/no-go is step 8 above,
  and it costs ten minutes.
- I **did** independently verify, by direct computation on `k733_flash.bin`: the base address
  (0), the reset and IRQ vector decodes (`0x0000` → `0x0020`, `0x0010` → `0x01D0`), the
  `KNLT` header layout, the complete TC32↔Thumb top-5-bit table (derived by hand from ranma's
  opcode table, matching `tc32isa.py` in all 32 entries), and that transcoding to Thumb yields
  correct disassembly — including reproducing the exact predicted misdecode of the TC32-only
  `tmrss` instruction.
- **Ghidra-Rare's TC32 module is three weeks old** (created 2026-11-01) and the repo has 25
  stars. Its testing discipline is far above average for this niche and it is the best option
  by a wide margin, but it has not had years of community shake-out. Expect to find the odd
  rough edge, and read `TC32/README.md`'s "Doesn't work" and "Unverified" rows before trusting
  any single decompilation of interrupt or mode-switching code.
- **`goyamamoto/llvm-tc32` and `tc32-devtools` have 0 and 1 stars** and a single author. Their
  documentation and self-verification are impressively rigorous, and I verified the ISA table
  they publish is correct, but they are unproven socially. Low risk for the ISA table (which I
  checked myself); higher risk as a production compiler path.
- There is an unresolved provenance conflict around the Ghidra-Rare TC32 module's clean-room
  claim versus a third-party PR description (see the note in §1a). I did not resolve it. It
  no longer matters practically: rgov's upstream is MIT as of 2026-11-01, so every module in
  this document is usable under a permissive licence either way.
- The chip-coverage match is good but not exact-model-verified: Ghidra-Rare names TLSR82xx /
  TLSR8x5x and the SDK's B80/B85/B87 families, citing TLSR8278 specifically. Your TLSR8270 is
  in the TLSR827x/B85-era family, and the TC32 core is common across all of them, so I expect
  no issue — but the SRAM size and the exact peripheral register set for the 8270 should be
  checked against its own datasheet rather than assumed from the 8258/8278.
- **Ghidra-Rare's ELF opinion says `e_machine 0x8800`, while your notes (and ranma's README)
  say machine type 58 (0x3A).** I did not reconcile this. It is irrelevant for a raw `.bin`
  import, which is what you are doing, but it would matter if you ever build a TC32 ELF and
  want auto-detection on import.
