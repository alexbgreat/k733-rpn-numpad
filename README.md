# K733 RPN Numpad

<p align="center"><img src="docs/k733.png" alt="Redragon K733 COVE numpad" width="240"></p>

<p align="center">
  <b><a href="GUIDE.md">Step-by-step guide</a></b> ·
  <b><a href="https://alexbgreat.github.io/k733-rpn-numpad/">Project write-up</a></b> ·
  <b><a href="https://alexbgreat.github.io/k733-rpn-numpad/flasher/">Web flasher</a></b> ·
  <b><a href="https://alexbgreat.github.io/k733-rpn-numpad/segment-map.html">Segment map</a></b>
</p>

Reverse engineering the **Redragon K733 COVE** numpad (a calculator numpad with a
segment display and a knob) and patching its stock firmware to add an
**RPN calculator mode**. The patch is flashed over plain USB, with no case opening.

The keypad's MCU is an eVision **VS11K34A**, a rebranded **Telink TLSR8270**
(TC32 core, 512 KB flash, USB VID `0x320F`, PID `0x509D`).

What this repo contains:

- **An SWire probe** for an RP2350 (Raspberry Pi Pico 2 W) that dumped the
  keypad's flash over Telink's single-wire debug interface, with every chunk
  read twice and checked. Six separate dumps matched byte for byte.
- **Firmware analysis**: a TC32 disassembler (TC32 is Thumb-1 with permuted
  opcode bits) and notes mapping the calculator, display, keyscan, knob,
  settings storage and the USB OTA updater. Includes an
  **[interactive display segment map](https://alexbgreat.github.io/k733-rpn-numpad/segment-map.html)**
  showing which firmware bit lights each segment, mapped on hardware.
- **The stock USB HID OTA protocol**, worked out from the firmware and proven
  on hardware, plus a Python flasher and a browser (WebHID) flasher.
- **RPN mode**: C/assembly patches linked into free flash after the stock image,
  hooked into the stock calculator. Features: an HP-style stack-lift entry, a
  200-level stack, a knob menu (RPN on/off, negate, swap, roll, clear), stack
  scrolling with the knob, separators that show the stack depth, the SEND key typing
  the value shown, and the RPN on/off setting saved to flash.

**No firmware images are included.** The stock firmware is Redragon/eVision's
copyrighted code, and a full flash dump also contains the device's own MAC
address and Bluetooth pairing keys. Every patched image here is built from your own
dump (see [Building](#building)).

## Status

| | |
|---|---|
| SWire flash dump | Done, verified byte for byte across 6 captures |
| TC32 disassembly / firmware map | Done for everything RPN mode needs (`analysis/DECOMP.md`) |
| USB OTA reflash (stock and modified images) | Proven on hardware, round trip included |
| RPN mode | Done and in daily use on hardware ([RPN.md](RPN.md)) |
| VIA / remapping | Not started |

## Layout

| Path | What |
|---|---|
| [GUIDE.md](GUIDE.md) | **Start here to do it yourself:** parts, wiring, dump, check, build, flash, restore, and writing your own patch. |
| [HANDOFF.md](HANDOFF.md) | Technical reference. Memory map, flash regions, address map for the patch, full OTA procedure, safety notes. |
| [RPN.md](RPN.md) | RPN mode: behaviour, RAM layout, hooks, how it was built. |
| `src/`, `platformio.ini`, `swire.pio`, `test_codec.py` | The SWire probe firmware (PlatformIO, Pico 2 W). See [docs/SWIRE.md](docs/SWIRE.md). |
| `tools/` | Host scripts: `capture*.py` (dump via the probe), `ota_reflash.py` (USB flasher), the OTA experiments, `hid/` (USB/HID descriptor dumpers). **[tools/README.md](tools/README.md)** explains each one and how to use it. |
| `analysis/` | `tc32ann.py` (TC32 disassembler), `scan.py`, [DECOMP.md](analysis/DECOMP.md) (firmware map), [OTA.md](analysis/OTA.md), annotated listings. |
| `patches/` | RPN mode sources (`rpn.c`, `menu.c`, `disp.c`, `nv.c`, hooks in `*.S`), linker script, and `build.py`. |
| `flasher/` | WebHID flasher page template, builder and changelog. `docs/flasher/` is the hosted build, with no firmware bundled. |
| `docs/` | SWire probe notes, Ghidra/TC32 decompiler notes, ZMK assessment, display segment map. |

## Building

> The full walkthrough, from parts list to flashing, with expected output and fixes at
> each step, is in **[GUIDE.md](GUIDE.md)**. The short version follows.

You need a dump of your own keypad (`k733_flash.bin`), taken with the SWire probe
(`tools/capture.py`, see [docs/SWIRE.md](docs/SWIRE.md)), and the `arm-none-eabi`
GCC that PlatformIO installs when you build the probe (`build.py` looks for it under
`~/.platformio/packages/toolchain-rp2040-earlephilhower`).

```powershell
python patches/build.py rpn k733_flash.bin k733_rpn.bin
```

`build.py` takes your raw dump as is. It first checks the firmware is the known stock
build (CRC `0x8BFAD43F`), since the patch's hook addresses only fit that build, and renames
the USB product string to `RPN Numpad`. Then it compiles the patch as Thumb, translates it
to TC32, links it in after the stock image, installs the hooks, updates the size field and
the image CRC, and checks that only the intended bytes changed. Built from a stock dump, the
output is byte-identical to the image running on the author's numpad.

## Flashing

```powershell
python tools/ota_reflash.py k733_rpn.bin
```

See [tools/README.md](tools/README.md) for what it prints and what to do if it stops.

Or use the **[web flasher](https://alexbgreat.github.io/k733-rpn-numpad/flasher/)**
in desktop Chrome or Edge (it uses WebHID). It bundles no firmware: pick the image
you built, and it checks the image's size field and CRC before it sends anything. To go back to stock, flash your original dump:
`python tools/ota_reflash.py k733_flash.bin`. HANDOFF §2 explains the protocol
and what the bootloader checks before it switches to the new image.

> **Use at your own risk.** This rewrites the keypad's firmware. The OTA path has
> been reliable here, and an upload that goes wrong aborts before the commit step,
> but keep your dump: it is the only way back to stock.

## Acknowledgements

This project stands on a lot of earlier work by people who took Telink chips apart first.

**SWire and Telink flashing**
- [MostEmpire/telink-opensource-debugger](https://github.com/MostEmpire/telink-opensource-debugger):
  the logic-analyser-verified SWire timing and the MSPI flash-read sequence the probe is built on.
- [pvvx](https://github.com/pvvx): [TLSRPGM](https://github.com/pvvx/TLSRPGM) and its
  TelinkSWire notes (Telink's original SWire register table, the 2- vs 3-byte address
  width), [TlsrComProg825x](https://github.com/pvvx/TlsrComProg825x), and
  [TLSR825x_OTA_Flash_Hacker](https://github.com/pvvx/TLSR825x_OTA_Flash_Hacker), the
  precedent for dumping, patching and restoring stock Telink firmware.
- [jbonadiman/telink-usb-ota](https://github.com/jbonadiman/telink-usb-ota): a Rust host tool
  for Telink's USB HID OTA protocol (prior art; the details here were worked out from this
  keypad's own firmware).

**Identifying the chip**
- [scholzri/rainy75-zmk](https://github.com/scholzri/rainy75-zmk): the eVision rebrand table
  that identified the VS11K34A as a Telink TLSR8270. It was compiled from the SonixQMK
  Mechanical Keyboard Database.

**TC32 tooling**
- [goyamamoto/tc32-devtools](https://github.com/goyamamoto/tc32-devtools): the TC32 ↔ Thumb
  opcode permutation table (`common/tc32isa.py`, Apache-2.0) that `analysis/tc32dis.py`
  uses. Also [llvm-tc32](https://github.com/goyamamoto/llvm-tc32),
  [zephyr-tc32](https://github.com/goyamamoto/zephyr-tc32) and
  [zmk-tc32](https://github.com/goyamamoto/zmk-tc32), assessed in [docs/ZMK.md](docs/ZMK.md).
- The Ghidra TC32 processor modules: [rgov/Ghidra_TELink_TC32](https://github.com/rgov/Ghidra_TELink_TC32)
  and its forks by [trust1995](https://github.com/trust1995/Ghidra_TELink_TC32) and
  [ranma](https://github.com/ranma/Ghidra_TELink_TC32),
  [aleph-void/Ghidra-Rare](https://github.com/aleph-void/Ghidra-Rare) and
  [leommxj/ghidra_tc32](https://github.com/leommxj/ghidra_tc32). See [docs/GHIDRA.md](docs/GHIDRA.md).
- [Capstone](https://www.capstone-engine.org/), which does the actual Thumb disassembly.

**Probe platform**
- [earlephilhower/arduino-pico](https://github.com/earlephilhower/arduino-pico) and
  [maxgerhardt/platform-raspberrypi](https://github.com/maxgerhardt/platform-raspberrypi),
  which bring RP2350 / Pico 2 W support to PlatformIO.

## License

The code and documentation in this repository are MIT licensed (see [LICENSE](LICENSE)).
The one exception is the 32-entry TC32 opcode permutation table in `analysis/tc32dis.py`,
which comes from goyamamoto/tc32-devtools (Apache-2.0) and is credited in that file.
The repo contains no Redragon/eVision firmware. Patched images built with it
include the vendor's code, so don't redistribute them. Product names belong to
their owners, and this project has no connection to Redragon, eVision or Telink.

The SWire probe is an independent implementation written from published protocol
descriptions. See [docs/SWIRE.md](docs/SWIRE.md#licence) for sources.
