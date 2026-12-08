# ZMK / open firmware on the Telink TC32 (VS11K34A = TLSR8270)

Research date: 2026-11-24. Target: Redragon K733 COVE numpad, eVision VS11K34A = rebranded
Telink TLSR8270, TC32 core (ARMv4T Thumb-1 with the top 5 bits of each halfword permuted).

**Headline, up front: a real ZMK port to the Telink TC32 exists.** It was not there a year ago.
It is a one-person project, it targets the TLSR8278 — the *same TLSR827x / B87 family* as the
TLSR8270 in this device — and it already runs on retail keyboards, including a 21-key numpad with
a knob. That makes "put ZMK on this numpad" a *port within a supported SoC series*, not an
architecture port. It is still the harder of the two available paths, and it is young, lightly
hardware-verified, single-maintainer and entirely out of tree, so the stock-firmware-patching path
remains competitive. Details and the ranked verdict are below.

---

## 1. `scholzri/rainy75-zmk` — real ZMK port, but on RISC-V, not TC32

Verified: I read the repository tree via the GitHub API and the contents of `docs/evision-platform.md`.

- <https://github.com/scholzri/rainy75-zmk>
- <https://github.com/scholzri/rainy75-zmk/blob/main/docs/evision-platform.md>

**What it is:** a genuine, substantial ZMK port — not a config repo. The tree contains
`zmk/boards/rainy75/` (`rainy75.dts`, `Kconfig.rainy75`, `rainy75_defconfig`, `board.cmake`),
hand-written Zephyr drivers (`zmk/drivers/usb/usb_dc_b91.c`, `zmk/drivers/led_strip/led_strip_b91_spi.c`,
`zmk/drivers/watchdog/wdt_b91.c`, `zmk/drivers/sensor/battery_b91_adc.c`), an in-tree open BLE link
layer (`zmk/drivers/bluetooth/openll/` — ~16 `ll_*.c` modules with host tests), DT bindings named
`telink,b91-*`, 12 Zephyr patches and 8 ZMK patches.

**What chip it actually runs on: Telink TLSR9511 — B91 series, RISC-V Andes D25F.** Every driver,
binding and patch in the repo is named `b91`. One patch is literally
`patches/mcuboot/0001-b91-riscv-boot-fixes.patch`.

**So the eVision link is background only.** `docs/evision-platform.md` is a rebrand table that the
author compiled while reverse-engineering the stock firmware. Its content:

| eVision part | Underlying silicon | Architecture |
|---|---|---|
| VS11K09A-1 | Sonix SN32F248B | ARM Cortex-M0 |
| VS11K16A / VS11K17A / VS11K20A | Sonix SN32F268 | ARM Cortex-M0 |
| VS11K28A | WCH CH555L | Intel 8051 |
| **VS11K34A** | **Telink TLSR8270** | **Telink TC32** |
| unmarked (Rainy 75) | Telink TLSR9511 | RISC-V Andes D25F |

The document itself draws the distinction explicitly: the Rainy 75 is a RISC-V device, *not* a TC32
one. It independently corroborates the VS11K34A → TLSR8270 → TC32 identification in the background
brief, which is useful, but **this repo is not a precedent for running ZMK on this numpad's MCU.**
Its real value here is as a template: it shows exactly what a from-scratch ZMK port to an
out-of-tree Telink part costs (board + ~6 drivers + a whole BLE link layer + ~20 patches).

## 2. Zephyr upstream: no TC32, and no ARMv4T at all

Verified against the live `main` tree via the GitHub contents API.

- `soc/telink/` contains exactly one entry: `tlsr/` —
  <https://github.com/zephyrproject-rtos/zephyr/tree/main/soc/telink>
- `soc/telink/tlsr/` contains `CMakeLists.txt`, `Kconfig`, `Kconfig.defconfig`, `Kconfig.soc`,
  `soc.yml` and **one** SoC series subdirectory: `tlsr951x/` (B91, RISC-V).
  `Kconfig.soc` defines only `SOC_FAMILY_TELINK_TLSR` and `rsource "*/Kconfig.soc"`.
- `boards/telink/` contains `index.rst` and **one** board: `tlsr9518adk80d/` —
  <https://github.com/zephyrproject-rtos/zephyr/tree/main/boards/telink>,
  <https://docs.zephyrproject.org/latest/boards/telink/tlsr9518adk80d/doc/index.html>
- `arch/` contains: `arc`, `arm`, `arm64`, `hexagon`, `mips`, `openrisc`, `posix`, `riscv`, `rx`,
  `sparc`, `tricore`, `x86`, `xtensa` (plus `common`) —
  <https://github.com/zephyrproject-rtos/zephyr/tree/main/arch>

**Verdict: there is zero upstream Zephyr support for TC32, TLSR82xx or TLSR827x.** Upstream Telink
support is RISC-V only (B91 / TLSR951x). Note the second, harder point: `arch/arm` in Zephyr covers
Cortex-M / R / A — there is no ARMv4T or Thumb-1-only backend to piggyback on either, so TC32 needs
a *new architecture* in Zephyr terms, not a tweak to an existing one.

## 3. Telink's own Zephyr activity, and the toolchain constraint

Verified via the `telink-semi` org repo listing — <https://github.com/orgs/telink-semi/repositories>

- `telink-semi/tl_zephyr` — "Zephyr RTOS fork with Telink board support packages for **TLSR9 series**
  SoCs (BLE, Zigbee, Thread, Matter)". <https://github.com/telink-semi/tl_zephyr>
- `telink-semi/hal_telink` — the Zephyr HAL module. <https://github.com/telink-semi/hal_telink>
- TLSR8-era support lives in the separate, non-Zephyr `tc_*` SDKs:
  `tc_platform_sdk`, `tc_ble_sdk`, `tc_ble_mesh` — note the `project/tlsr_tc32` path inside
  `tc_platform_sdk`. <https://github.com/telink-semi/tc_platform_sdk>
- `unisdk` / `unisdk_mcu_package_B92` — Telink's newer unified SDK, again B9x.
- **No ZMK-related repo in the org.** No `tc32` repo.

So Telink's own split mirrors Zephyr's: **TLSR9/B9x gets Zephyr; TC32/TLSR8 gets only Telink's
bare-metal `tc_*` SDKs.**

**Toolchain:** confirmed that Telink has not published TC32 GCC/binutils *source*. Its SDKs ship
prebuilt `tc32-elf-gcc` / `-as` / `-objdump` x86-64 Linux binaries; the third-party
`Ghidra_TELink_TC32` project had to reverse-engineer the shipped `objdump` to recover the encoding
(<https://github.com/rgov/Ghidra_TELink_TC32>). Prebuilt-binary toolchains also exist as mirrors
(<https://github.com/flyskywhy/tc32>). Crucially, `goyamamoto/zmk-tc32` states plainly that
**Telink's own gcc cannot build Zephyr 4.4 or ZMK, because it lacks C11.** That constraint is what
forced the LLVM work described next — and it is also why this was impossible until recently.

## 4. The actual TC32 port — `goyamamoto`, 2026

This is the find. Verified by reading `TC32.md`, `tc32/README.md`, `tc32/docs/known-gaps.md`,
`soc/telink/tlsr/tlsr827x/Kconfig.soc` and the repo trees directly.

### `goyamamoto/zephyr-tc32` — Zephyr with a TC32 architecture port
<https://github.com/goyamamoto/zephyr-tc32> · <https://github.com/goyamamoto/zephyr-tc32/blob/main/TC32.md>

Zephyr **v4.5.0-rc1** plus:

- `arch/tc32` — TC32 CPU, interrupt dispatch, hardware-assisted 32-bit division. The architecture
  layer is credited to **devbis's `zephyr-tlsr8258`** (<https://github.com/devbis/zephyr-tlsr8258>)
  and still carries its `tlsr825x` naming. (I confirmed `devbis/zephyr-tlsr8258` exists; its visible
  branch is `zigbee-generic-stack` and its README documents nothing, so treat it as the seed, not a
  usable port.)
- `soc/telink/tlsr/tlsr827x/` — verified to exist, 18 entries including `soc.c` (19.5 KB),
  `tlsr_radio.c` (17.2 KB), `tlsr_pke.c` (9 KB), `tlsr8278_mspi.c`, `irq.h`, `pinctrl_soc.h`.
- `dts/tc32/telink/tlsr8278.dtsi`; board `boards/telink/tlsr8278_generic`.
- Drivers: system timer, GPIO, USB device controller, flash, hwinfo, watchdog, pinctrl, clock
  control, ADC, SPI, plus radio registers.
- Crypto: `subsys/tc32_rng`, AES-128 (HW block or software), P-256 for LE Secure Connections.
- **Not provided:** CPU fault/exception handling, entropy driver, direct interrupts, interrupt
  priorities, Zephyr PM subsystem, UART, I2C, PWM, counter, QDEC, Bluetooth controller, 802.15.4.
- **Test status:** 95 of 107 `tests/kernel` + `tests/arch/common` configurations pass with zero
  failures (11 of the rest exceed available RAM, 1 is a soak test twister skips), run under twister
  on `tlsr8278_generic` **in an emulator**.

The SoC Kconfig is the single most load-bearing file for this project's question:

```
# soc/telink/tlsr/tlsr827x/Kconfig.soc
config SOC_SERIES_TLSR827X   # "TLSR827x series (B87 family)"
config SOC_TLSR8278          # TC32 core, 64 KB SRAM, 1 MB internal flash
```

The series is **TLSR827x / B87** — the family the TLSR8270 belongs to. Only `SOC_TLSR8278` is
defined today.

### `goyamamoto/zmk-tc32` — ZMK with a TLSR8278 module
<https://github.com/goyamamoto/zmk-tc32> · <https://github.com/goyamamoto/zmk-tc32/blob/main/tc32/README.md>

Topics: `keyboard-firmware`, `tc32`, `telink`, `tlsr8278`, `zephyr`, `zmk`. Contains `tc32/` with
`Kconfig` (42 KB), `README.md` (26 KB), and `compat/ docs/ drivers/ dts/ include/ scripts/ src/ tests/ zephyr/`.
What the module provides:

- **Its own BLE stack** in one thread: LE Secure Connections (Passkey Entry default), link
  encryption, GATT server (GAP, DIS, Battery, HID), three bonded profiles driven by ZMK's `&bt`
  behaviours. Explicitly: *Zephyr's Bluetooth host is not used — it does not fit the 32 KB of RAM.*
- **A proprietary 2.4 GHz link** to the keyboard vendor's USB dongle, paired via `&p24_pair`.
- **A legacy-stack USB device driver** (the new Zephyr `device_next` USB stack does not fit).
- **OTA over USB using the stock firmware's own HID protocol** (report ID 5), so stock and ZMK can
  each install the other. Host tool `tc32/scripts/telink_ota.py`.
- **Two 128 KB firmware slots** (A @ 0x00000, B @ 0x20000) with a boot guard: watchdog + boot
  counter, automatic fallback after 3 unconfirmed boots, plus a power-on chord and a `&prev_fw` key.
- Settings backend for ZMK Studio, battery ADC, detent encoder driver, US-JIS substitution,
  deep sleep and a low-power connected state.
- Tests: 246 ZMK snapshot tests pass on `native_sim`; 239 pass on the TC32 emulator.

Limitations it states: 128 KB image slot, 32 KB SRAM, no FPU (integer colour math), and it builds
against `zephyr-tc32` v4.5.0-rc1 while ZMK main expects Zephyr 4.1, bridged by shims in `tc32/compat/`.

### `goyamamoto/tc32-keyboards` — boards that actually run
<https://github.com/goyamamoto/tc32-keyboards>

| Board | Keyboard | Image size |
|---|---|---|
| `cidoo_v75pro` | CIDOO V75 Pro, 75% ANSI + knob | 127,860 B |
| `cidoo_v65v3` | CIDOO V65 V3, 65% ANSI + knob | 127,492 B |
| `cidoo_v21` | **CIDOO V21 — a numpad with a knob, 21 keys** | 119,300 B |

Board files live under `boards/cidoo/`, generated in part by `gen_*.py` scripts fed from VIA
definitions. The V65 V3's 2.4 GHz link is emulator-only; the others were exercised on hardware.
**No eVision or VS11K mention** — these are Telink-marked parts. Status indication is shown on the
*backlight* (`&sts`), and the README is explicit that there is **no segment-LED or display driver**.

### Toolchain — this is the part that makes it possible
<https://github.com/goyamamoto/llvm-tc32> · <https://github.com/goyamamoto/tc32-devtools>

`llvm-tc32` is a fork of `llvm/llvm-project` at `llvmorg-23.1.2` (branch `tc32/23.1.2`) adding a
TC32 target for TLSR825x/TLSR827x. Its insight is exactly the one in the background brief: TC32 is
ARMv4T Thumb-1 without ARM state, so LLVM's existing Thumb-1 codegen already serves it. Three
changes: a `noarm` feature so returns use `pop {..., pc}`; `-mcpu=tc32` emitting Telink's permuted
encoding across assembler/emitter/disassembler with `Tag_CPU_name = "tc32"`; and lld linking
tc32-tagged objects while rejecting what it cannot encode. Reported: 3,820 lit tests pass, 0 fail;
Csmith differential testing against host results. Caveat recorded in that README: *firmware built
from that branch has not run on hardware yet* — the hardware-proven route is the Thumb path
(compile `-mcpu=arm7tdmi -mthumb` with mainstream clang, then re-encode the linked image to TC32
with `thumb2tc32.py`). Both paths are claimed byte-identical.

`tc32-devtools` supplies `tc32-cc`, `thumb2tc32.py`, `tc32asm2thumb.py`, `image_check.py`,
`forms_check.py`, and **`tc32emu`**, an emulator of TC32 *and the TLSR8278* — boot ROM, flash XIP,
64 KB SRAM, clocks, timers, watchdog, interrupt controller, GPIO, MSPI flash, hardware divider,
RNG, ADC DMA, suspend, a USB device controller with a scripted host, and a BLE / 2.4 GHz radio
model. Telink's closed toolchain is **not needed for a build**; it is used only by optional
cross-check scripts (`isa_check.py`, `asm_check.py`, `ccdiff.py --compiler telink`) run in Docker.

### Honest caveats — read `tc32/docs/known-gaps.md`
<https://github.com/goyamamoto/zmk-tc32/blob/main/tc32/docs/known-gaps.md>

The maintainer is candid, which raises rather than lowers confidence, but the content matters:

- **Most test evidence is emulator evidence, not silicon evidence.** The doc says so outright, and
  notes the emulator accepts things real hardware or a real host would not (an uncompared CRC init,
  non-fatal MIC failures), so a defect of that class can pass every scenario.
- Open hardware items: PA7 deep-sleep drive (a bench measurement — if it is not held, the chip may
  wake repeatedly and drain the battery; if it is, ~0.33 mA flows through sleep), USB endpoint data
  toggle after `CLEAR_FEATURE`, stock dongle VIA responses.
- Functional gaps: hosts bonded before Service Changed existed never enable indications (Caps/Num
  Lock may not reach the keyboard until re-pairing, with no firmware fix); ATT/signalling frames
  split across multiple link-layer PDUs are dropped; a knob detent in low-power connected state is
  lost; a key press during a flash sector erase can be missed; one misread settings record at boot
  truncates the log and loses all later saves.
- Flash: only GD25LD40C/80C and ZB25WD40B/80B are unlocked for writes — **other flash parts get no
  write at all**, which is a hard gate for a new device. The firmware also does not re-lock flash
  after clearing the stock block protection.
- Recovery: a fault during SoC setup happens *before* the boot guard, and is recoverable only over
  the SWS debug interface.
- Stacks were sized from emulator runs and TC32 has no stack protection.
- Single maintainer, 0–2 stars per repo, nothing upstream, no third-party users evident.

## 5. The wider TC32 scene — custom firmware on Telink's SDK is the mature model

Verified via GitHub repository search. The hobbyist ecosystem around TC32 is large and healthy, but
it is almost entirely **bare-metal firmware on Telink's own `tc_*` SDK**, not Zephyr:

- `pvvx/ZigbeeTLc` — custom firmware for Zigbee 3.0 devices on TLSR825x, ~821 stars.
  <https://github.com/pvvx/ZigbeeTLc>
- `pvvx/ATC_MiThermometer` — the canonical example: TLSR8250/8251/8253/8258/8359/8656, built with
  Telink's "IDE for TLSR8 Chips" on Windows or `make` plus the 2020-06-26 Telink Linux toolchain.
  <https://github.com/pvvx/ATC_MiThermometer>
- `pvvx/TLSR825x_OTA_Flash_Hacker` — read firmware over BLE, **restore and patch the original
  firmware**. Directly analogous to the fallback path here.
  <https://github.com/pvvx/TLSR825x_OTA_Flash_Hacker>
- `pvvx/TlsrComProg825x`, `pvvx/TlsrTools825x`, `Dzantemir/tlsr-tc32-programmer` (SWS via FTx232),
  `xyzroe/XZG-MT` — flashing/recovery tooling.
- `slacky1965/*` — a dozen Tuya/Zigbee TLSR8258 custom firmwares.
- `jbonadiman/telink-usb-ota` — Rust host tool for Telink's USB-HID OTA protocol.
  <https://github.com/jbonadiman/telink-usb-ota>
- `jgus-org/8bitdo-2c-re-flake`, `VtnDenis/8bitdo-ultimate-2c-switch2` — HID-device RE on Telink
  parts, both active this month.
- Reverse-engineering: `rgov/Ghidra_TELink_TC32`, `leommxj/ghidra_tc32`,
  `stephanosio/tc32-soft-float`.
- `HackSucks/OpenTC32` — verified to be **README-only**: 3 commits, `README.md` and
  `TC32_ARCH_DOCUMENTATION.md`, no code, Clang/LLVM port stated as a future goal. Not a resource.

**No QMK or SonixQMK work on Telink/TLSR82xx was found.** QMK's non-mainstream-MCU ports go to WCH
(`rgoulter/qmk_port_ch5xx`), not Telink. QMK is also the wrong lineage for a tri-mode wireless
device.

So: for TC32 in general, "custom firmware on Telink's SDK" remains the proven model with hundreds of
shipped examples, and `goyamamoto`'s work is the *single* exception that puts Zephyr/ZMK on it.

## 6. Comparable-architecture precedent

Brief, because it is no longer the binding question. The `goyamamoto` TC32 port *is itself* the
precedent, and it is instructive about cost: one person, a new `arch/` in Zephyr, a new LLVM target,
a whole-SoC emulator written to test it, a hand-rolled BLE link layer because the Zephyr host does
not fit 32 KB, and a proprietary 2.4 GHz link reverse-engineered from the vendor dongle. Compare
`scholzri/rainy75-zmk`, which had upstream Zephyr *and* a RISC-V toolchain handed to it and *still*
needed ~6 custom drivers, 20 patches and an open link layer. Those two data points bracket the
effort honestly: with the arch and toolchain already done, a new board in a supported series is
weeks; without them it is person-years.

---

## Verdict, ranked

### (a) Does a ZMK port for this chip exist today?

**For the TC32 architecture and the TLSR827x/B87 series: yes — `goyamamoto/zmk-tc32` +
`goyamamoto/zephyr-tc32`, verified by reading the source trees.**

**For the TLSR8270 specifically: no.** `Kconfig.soc` defines only `SOC_TLSR8278`. The port targets
one SoC variant and three CIDOO keyboards. So the correct statement is: *the architecture port
exists and your chip is in its series, but your part number, your board and your flash chip are
not supported.*

Nothing exists from Telink, nothing upstream in Zephyr, nothing in QMK, and
`scholzri/rainy75-zmk` is a RISC-V port that only documents the eVision rebrand as background.

### (b) Is writing one realistic, and what would it require?

**Realistic-ish, and far more so than it would have been a year ago** — because the three things
that used to make it impossible are now done by someone else:

| Previously blocking | Status |
|---|---|
| Zephyr TC32 architecture | **Done** — `arch/tc32` in `zephyr-tc32` |
| C11-capable TC32 compiler (Telink's gcc cannot build ZMK) | **Done** — `llvm-tc32`, plus a mainstream-clang Thumb + re-encode path |
| BLE stack in 32 KB RAM | **Done** — custom stack in the `tc32` module |
| Proprietary 2.4 GHz dongle link | **Done for CIDOO dongles** — must be re-RE'd for Redragon's |
| TLSR8270 SoC variant | **To do** — new `SOC_TLSR8270` Kconfig + any peripheral/memory deltas vs 8278 |
| K733 board definition | **To do** — DTS, matrix, pinctrl, keymap |
| K733 flash part unlock | **To do** — only 2 flash parts are write-unlocked today; a hard gate |
| Redragon/eVision OTA protocol (VID 0x320F) | **To do** — may or may not resemble the Telink HID report-ID-5 protocol the module implements |
| 7-segment calculator display driver | **To do** — explicitly absent; no display driver of any kind exists |

Concretely: port the SoC variant, write the board, reverse-engineer the display multiplexing and the
2.4 GHz pairing from the 512 KB dump you already have, get the flash part unlocked, and fit it all
in a 128 KB slot with 32 KB of SRAM. Then write the RPN mode as a ZMK behaviour plus a display
driver. Realistic estimate: **weeks to a few months of focused work**, with genuine brick risk
mitigated only partly by the boot guard — and note the guard runs *after* SoC setup, so a bad early
image needs SWS recovery. You would also be depending on an unupstreamed, emulator-validated,
single-maintainer stack.

### (c) Pragmatic alternative, and how they compare for an RPN calculator mode

Three options, ranked for the specific goal:

**1. Patch the stock firmware (recommended).** You already have a verified 512 KB dump, Ghidra
processor modules for TC32 exist (`rgov/Ghidra_TELink_TC32`, `leommxj/ghidra_tc32`), and
`pvvx/TLSR825x_OTA_Flash_Hacker` is direct precedent for reading, patching and restoring stock
TLSR8-series firmware. Decisive advantage for *this* feature: the stock firmware **already drives
the 7-segment display and already has a calculator mode**. An RPN mode is a change to existing key
handling and existing display routines, not a new display driver. USB, BLE and the 2.4 GHz link all
keep working untouched — and that 2.4 GHz link is the single most expensive thing to re-implement.
Lowest risk, smallest scope, highest chance of a working numpad at the end.

**2. Fresh firmware on Telink's own `tc_*` SDK.** The mature, proven model — `tc_ble_sdk` /
`tc_platform_sdk`, hundreds of shipped examples from pvvx, slacky1965 and others, and the toolchain
question is moot because Telink's prebuilt `tc32-elf-gcc` is exactly what the SDK expects. Full
control, no Zephyr-sized RAM problem. But you re-implement HID, the display, key scanning, BLE
pairing *and* the proprietary 2.4 GHz dongle protocol from scratch, on a C99 bare-metal SDK, and you
get none of ZMK's keymap tooling. Reasonable if patching proves intractable; worse than patching for
one feature.

**3. Port ZMK via `zephyr-tc32` / `zmk-tc32`.** The interesting option and the worst fit for the
stated goal. You would get ZMK Studio, a proper keymap system, dual firmware slots and a clean
place to write an RPN behaviour — and if the goal grows into "fully open numpad firmware", this is
the path. But for *adding one mode to a numpad that already has a calculator*, it means rebuilding
everything that currently works in order to change one thing, plus writing the 7-segment driver
that neither the module nor any TC32 Zephyr code has, inside 128 KB / 32 KB, on an out-of-tree
stack whose own documentation says most of its evidence is emulator evidence.

**Bottom line:** patch the stock firmware. Keep `goyamamoto/zephyr-tc32` and `goyamamoto/zmk-tc32`
bookmarked — they have removed the architecture and toolchain barriers that used to make ZMK on this
chip a flat no, and a `SOC_TLSR8270` + K733 board contribution would be a genuinely valuable thing
to exist. But it is a project in its own right, not a route to an RPN mode.

---

## Source list (all verified reachable on 2026-11-24 unless noted)

ZMK on Telink:
- <https://github.com/scholzri/rainy75-zmk> (tree + `docs/evision-platform.md` read)
- <https://github.com/goyamamoto/zmk-tc32> (`TC32.md`, `tc32/README.md`, `tc32/docs/known-gaps.md` read)
- <https://github.com/goyamamoto/zephyr-tc32> (`TC32.md`, `soc/telink/tlsr/tlsr827x/Kconfig.soc` read)
- <https://github.com/goyamamoto/tc32-keyboards>
- <https://github.com/goyamamoto/tc32-devtools>
- <https://github.com/goyamamoto/llvm-tc32>
- <https://github.com/devbis/zephyr-tlsr8258> (exists; README uninformative)

Zephyr upstream:
- <https://github.com/zephyrproject-rtos/zephyr/tree/main/soc/telink>
- <https://github.com/zephyrproject-rtos/zephyr/tree/main/boards/telink>
- <https://github.com/zephyrproject-rtos/zephyr/tree/main/arch>
- <https://docs.zephyrproject.org/latest/boards/telink/tlsr9518adk80d/doc/index.html>

Telink:
- <https://github.com/orgs/telink-semi/repositories>
- <https://github.com/telink-semi/tl_zephyr>
- <https://github.com/telink-semi/tc_platform_sdk>
- <https://github.com/telink-semi/hal_telink>
- <https://www.telink-semi.com/products/bluetooth-le/tlsr827x>
- TLSR8278 datasheet (PDF, Mouser mirror): <https://www.mouser.com/datasheet/2/1039/DS_TLSR8278_E_Datasheet_for_Telink_BLE__2b_IEEE_80-2301386.pdf>
- TLSR8271 datasheet (PDF, Mouser mirror): <https://www.mouser.com/datasheet/2/1039/DS_TLSR8271_E_Datasheet_for_Telink_Bluetooth_LE_So-2301496.pdf>
- Note: no public TLSR8270 datasheet was located. Family memory figures are only partly public
  (e.g. TLSR8271F512ET24 is listed as 32 KB RAM / 512 KB flash). Treat part-specific memory sizes
  as unconfirmed until read off the device.

TC32 tooling and RE:
- <https://github.com/rgov/Ghidra_TELink_TC32>
- <https://github.com/leommxj/ghidra_tc32>
- <https://github.com/stephanosio/tc32-soft-float>
- <https://github.com/flyskywhy/tc32>
- <https://github.com/HackSucks/OpenTC32> (README-only, no code)

TC32 custom-firmware scene:
- <https://github.com/pvvx/ATC_MiThermometer>
- <https://github.com/pvvx/ZigbeeTLc>
- <https://github.com/pvvx/TLSR825x_OTA_Flash_Hacker>
- <https://github.com/pvvx/TlsrComProg825x>
- <https://github.com/Dzantemir/tlsr-tc32-programmer>
- <https://github.com/jbonadiman/telink-usb-ota>
- <https://github.com/xyzroe/XZG-MT>

### Method and confidence notes

- "Verified" above means I fetched the repository tree via the GitHub API or read the raw file
  contents, not that I saw it referenced elsewhere. Every claim about `rainy75-zmk`, the Zephyr
  `soc/`, `boards/` and `arch/` trees, and the `goyamamoto` repos is verified in that sense.
- Not verified: the TLSR8270's exact flash/SRAM/peripheral set (no public datasheet found), and the
  TLSR8270↔TLSR8278 peripheral delta. Both need to come from the device and the dump.
- `SOC_SERIES_TLSR827X` self-describes as the "B87 family", which is what places the TLSR8270 in the
  ported series. That inference rests on the Kconfig help text plus Telink's TLSR827x product
  grouping, not on a datasheet statement.
- Not independently verified: `goyamamoto`'s test-pass counts and hardware-verification claims.
  They are taken from the project's own documentation, which is unusually candid about its own
  limits — but they are self-reported.
