# Do it yourself: dump, build, flash, modify

This takes your own K733 from stock to RPN mode, and shows how to make changes of your own.
Each step says what you need, what to run, what you should see, and what to do if you don't.

| Step | You do it | Result |
|---|---|---|
| [1. Gather parts and software](#1-gather-parts-and-software) | once | |
| [2. Build and load the probe](#2-build-and-load-the-probe) | once | A Pico 2 W running the SWire probe |
| [3. Wire it to the numpad](#3-wire-it-to-the-numpad) | once | |
| [4. Dump the flash](#4-dump-the-flash) | once | `k733_flash.bin`, your backup |
| [5. Check the dump](#5-check-the-dump) | once | Confirmation it's intact and supported |
| [6. Build the patched image](#6-build-the-patched-image) | per change | `k733_rpn.bin` |
| [7. Flash it over USB](#7-flash-it-over-usb) | per change | The numpad runs your firmware |
| [8. Go back to stock](#8-go-back-to-stock) | if wanted | |
| [9. Make your own changes](#9-make-your-own-changes) | | |

Steps 1–5 need the case open, **once**. After that, every build is flashed over the normal USB cable.

## 1. Gather parts and software

**Hardware**
- A Redragon K733 COVE numpad (USB ID `320F:509D`).
- A **Raspberry Pi Pico 2 W** (RP2350). The probe is built for this board.
- Three short wires. Keep them short: wire capacitance is what limits the signal.
- A **1 kΩ resistor**. The working dump was taken with one fitted. Without it the probe
  falls back to the RP2350's weak internal pull-up and has to run much slower.
- Two USB cables: one for the Pico, one for the numpad.
- A multimeter, to find ground on the board.

**Software**
- Python 3 with `pip install pyserial hidapi`
  (`pyserial` for the dump, `hidapi` for flashing over USB).
- [PlatformIO](https://platformio.org/install/cli) (the CLI, or the VS Code extension). Building the
  probe also installs the `arm-none-eabi` GCC that `patches/build.py` uses, so you don't need a
  separate ARM toolchain.
- Optional, for flashing from a browser instead of Python: desktop Chrome or Edge.
- Optional, for reading the firmware yourself: `pip install capstone`.

Clone the repo and run everything from its top-level folder.

## 2. Build and load the probe

Hold **BOOTSEL** on the Pico 2 W while you plug it in, then:

```powershell
pio run -t upload
```

The first build downloads the RP2350 platform and toolchain, which takes a while. If the
upload can't find the board, copy `.pio/build/pico2w/firmware.uf2` onto the `RPI-RP2` drive
that appears in BOOTSEL mode.

To check it's alive, open its serial port with `pio device monitor`. Unplug and replug the Pico,
and with **nothing connected** you should see:

```
=== Telink SWire probe (Pico 2 W) ===
NODE GP2: float=... pulldown=... pullup=...
...
SELFTEST: OK at unit = ... ns
>>> REPLUG the numpad USB to open the activation window <<<
```

`SELFTEST: OK` means the probe can encode and decode its own signal. Close the monitor before step 4:
only one program can hold the serial port.

## 3. Wire it to the numpad

**Opening the case:** the screws are under the rubber feet on the bottom. Don't peel the feet off:
press into the rubber with a thumbnail to feel the indentation over each screw, so you only have
to get at that one spot. Taking the whole foot off tends to ruin its adhesive.

With the case open, the connection point is the unpopulated **3-pin header in the bottom-right
corner** of the main board (boxed in the photo).

![K733 main board with the 3-pin header boxed](docs/board_pins.png)

The header's pinout was never written down, so identify it before connecting anything:

1. **Ground**: the pin whose pad has a star-shaped pattern joining the surrounding copper.
   Confirm with the meter: it has continuity to the USB connector's shield.
2. **SWS**: believed to be the pin next to ground.
3. The remaining pin is most likely a supply rail. **Don't connect the Pico to it.**

| Pico 2 W pin | Connect to |
|---|---|
| Physical pin 3 (GND) | Header ground |
| Physical pin 4 (GP2) | Header SWS |
| Physical pin 5 (GP3) | Through the 1 kΩ resistor, to SWS as well |

The numpad is powered by its **own USB cable**, not by the Pico. The probe needs you to replug
that cable to catch the chip just after power-up (step 4).

**Checking you're on the right pin:** the probe's `NODE GP2:` line tests the pin when it starts.
If it prints `!! cannot sink this node low -> wrong pad (rail?), not SWS`, you're on a supply
rail. Disconnect, and try the other pin.

## 4. Dump the flash

With the probe plugged into the PC, the numpad's cable unplugged, and the serial monitor closed:

```powershell
python tools/capture.py k733_flash.bin
```

It finds the probe by its USB ID (add the port, e.g. `COM7`, as a second argument if it doesn't),
then prints:

```
[capture] waiting for the target -- replug the numpad's USB now
```

**Plug the numpad's USB cable in now.** The probe tries to halt the chip in the first moments after
power-up, before the firmware takes over the SWS pin. If nothing happens, unplug and replug again.
The probe prints `sweep N, no answer` while it keeps trying. Once it connects:

```
*** ANSWERED addr_bytes=3 stride=12 frame=... ChipID=0x....
PASS 1/5
DUMP BEGIN 524288
    131072/524288 (...s)
    ...
DUMP END unconfirmed=0 extrareads=...
```

Every 128-byte chunk is read twice and only accepted if both reads match. `capture.py` saves the first
pass and checks it:

```
firmware CRC         : 0x8BFAD43F over 0x1EB14 bytes  OK
blank-region chunks  : 1065/1065 perfectly 0xFF (0x1EB80-0x3FFFF)
=> GOOD: firmware intact. Run tools/check_dump.py for the full check.
```

| You see | Meaning / fix |
|---|---|
| Never `ANSWERED`, however often you replug | Wrong pin, no shared ground, or a loose connection. Check the `NODE GP2:` line (step 3). |
| `unconfirmed=` above 0, or `CORRUPT` | Reads are failing. Nearly always electrical: shorten the wires, make the ground solid, and press the contacts firmly. Then dump again. |
| `no probe found (USB VID 2E8A)` | The probe isn't plugged in, or another program holds its serial port. |

The probe keeps sending passes 2–5 after `capture.py` exits. That's harmless. Press the Pico's reset,
or replug it, before the next run.

You can now **close the numpad back up**. You won't need the probe again unless you want another dump.

## 5. Check the dump

```powershell
python tools/check_dump.py k733_flash.bin
```

```
OK    firmware intact: 125716 bytes, CRC 0x8BFAD43F
OK    stock firmware build 0x8BFAD43F: the RPN patch applies.
```

This checks the firmware region (the first `0x1EB14` bytes) against the CRC stored in the image,
then compares it with the firmware build the patch was written for.

- **`FAIL`**: the dump is damaged. Go back to step 4.
- **`NOTE … firmware build … is not the one the patch was written for`**: your numpad shipped with
  different firmware. The dump is fine as a backup, but the patch's addresses won't match it, and
  `build.py` will refuse to build. Please open an issue with the CRC it reports.

**Your dump won't be byte-identical to anyone else's**, and that's expected. Everything from
`0x40000` up is specific to your numpad: settings, keymap, its MAC address and Bluetooth pairing
keys. Only the firmware region is the same across units, so compare that CRC, never a hash of the
whole file.

**Back up `k733_flash.bin`, and don't share it.** It's your only way back to stock, and it holds your
numpad's pairing keys.

## 6. Build the patched image

```powershell
python patches/build.py rpn k733_flash.bin k733_rpn.bin
```

```
base: k733_flash.bin (stock; renamed USB Numpad -> RPN Numpad, CRC 0xCBC81E8C)
code 0x1EB20..0x1F977 (3671 B, 1567 code halfwords); size 0x1EB14 -> 0x1F984; crc 3B61A941
hook 0x1DB24 -> stub_knob_click @ 0x1EB20
...
wrote k733_rpn.bin
```

`build.py`:
1. checks your dump holds the known stock firmware,
2. renames the USB product string to "RPN Numpad",
3. compiles the patch as ARM Thumb and translates it to TC32,
4. places it after the stock code and installs the hooks, checking each one still holds the
   stock bytes it expects,
5. updates the size field and CRC, and checks that nothing else changed.

From a stock dump, the CRC should come out as `3B61A941`. That's the image running on the author's
numpad, which the web flasher's changelog also lists.

| You see | Fix |
|---|---|
| `FAILED: …arm-none-eabi-gcc…` or "file not found" | The toolchain isn't installed yet. Do step 2 (`pio run`) at least once. |
| `firmware CRC … is not the known stock build` | See step 5: a different firmware build. |
| `firmware_size is not the stock 0x1EB14` | You passed a patched image. Pass your stock dump. |

## 7. Flash it over USB

Close the numpad, plug it into the PC by **USB cable** (not the 2.4 GHz dongle), and use either:

- **The browser:** open the [web flasher](https://alexbgreat.github.io/k733-rpn-numpad/flasher/)
  in desktop Chrome or Edge. Choose `k733_rpn.bin`, click **Connect numpad**, pick it in the
  browser's list, then click **Flash**.
- **Python:**
  ```powershell
  python tools/ota_reflash.py k733_rpn.bin
  ```

It takes about 16 seconds. The device checks every chunk and the whole image before it switches over.
If anything goes wrong, the upload stops **before** that point and nothing is installed: just replug
and try again. On success the numpad reboots and shows up as **RPN Numpad**. Put it in CAL mode,
click the knob, and choose `rPn on`. See [RPN.md](RPN.md) for how to use it.

[tools/README.md](tools/README.md) lists the flasher's messages and what each means.

## 8. Go back to stock

Flash your dump the same way:

```powershell
python tools/ota_reflash.py k733_flash.bin
```

Only the firmware part is sent, so your settings and pairing data are untouched. The RPN on/off
setting is left behind in a flash sector the stock firmware never reads. It does no harm.

## 9. Make your own changes

### Change what RPN mode does

Edit the sources in `patches/`, then repeat steps 6 and 7.

| File | Contains |
|---|---|
| `rpn.c` | The RPN engine: keys, stack, number formatting, errors, separators, SEND |
| `menu.c` | The knob menu and knob routing |
| `overlay.c` | Drawing RPN's digits onto the display |
| `nv.c` | Saving the on/off setting to flash |
| `rpnmem.h` | Where RPN's state and stack live in RAM |
| `fw.h` | Addresses of stock firmware routines and variables the patch uses |

Each build writes a disassembly listing (`patches/build/patch.lst`) and a link map (`patch.map`).

### Rules for patch code

The patch runs inside the stock firmware, with no C runtime of its own:

- **Plain C, compiled for ARM Thumb-1** (ARMv4T). `build.py` turns it into TC32.
- **No C library and no compiler helper library.** Anything that needs one fails at link time,
  deliberately. That includes integer division, `%`, `memcpy`/`memset` calls the compiler inserts
  for you, and `double` arithmetic. For floating point, call the stock routines bound in `calc.S`:
  `fw_calc_apply` (+ − × ÷, √, %), `fw_strtod` and `fw_sprintf("%f")`.
- **No global or static variables.** The patch lives in flash and owns no RAM: `build.py` fails if
  `.data` or `.bss` isn't empty. Keep state at fixed addresses, the way `rpnmem.h` does. The known-free
  RAM is `0x847460`–`0x847AE4`, and RPN mode already uses all of it (DECOMP §7.4).
- **About 5 KB of code space**: `0x1EB20` up to `0x1FF00`. RPN mode uses about 3.7 KB, leaving
  about 1.4 KB.
- To use another stock routine, declare it in `fw.h` and bind its address in `calc.S` or `stub.S`
  with `.thumb_set name, 0xADDRESS`. Only do this for routines whose calling convention you've
  checked against their stock callers.

### Hooking in somewhere new

Hooks are listed in `patches/build.py`:

- **Jump-table hooks** `(address, expected stock value, your symbol)` replace a pointer. The
  special-key table at `0x1DB04` has one entry per key code from `0x42` up.
- **Call hooks** `(address, expected 4 stock bytes, your symbol)` replace 4 bytes of code with a
  call to your function.
- A patch is a `PATCHES` entry: `name: ([source files], call hooks[, extra jump-table hooks])`.
  Build it with `python patches/build.py name k733_flash.bin out.bin`.

`build.py` checks that every hook location still holds the stock bytes it expects, so a wrong
address stops the build instead of producing a broken image.

To find addresses, start with [analysis/DECOMP.md](analysis/DECOMP.md). It maps the display, keys,
calculator, knob and settings storage, with addresses. Then read the code around them:

```powershell
python analysis/tc32ann.py k733_flash.bin 0x9680 0x100
```

This disassembles 0x100 bytes from `0x9680`, with literal values and call targets resolved.
Addresses tagged `FLASH`, `REG` or `SRAM` show what each load refers to.

### Test small first

The updater checks that an image arrived intact, not that it works. The updater also runs inside
the firmware, so a patch that crashes **at power-up** takes USB flashing away with it, and there's no
tested way back from that yet. Lower the risk:

- **Start from something known to work.** `census` and `stacktest` in `build.py` are small patches
  that ran on hardware.
- **Change one thing at a time**, and flash stock (step 8) between experiments if unsure.
- **Only run new code from a key or knob hook at first.** If it crashes when you press the key, the
  numpad still boots, and a replug plus a stock flash recovers it. Code in the main loop or the
  display refresh runs from power-up, so a bug there is much harder to recover from.
