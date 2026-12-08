# Tools

Host-side Python scripts for the K733. Two groups:

- **USB OTA tools** (`ota_*.py`) talk to a live numpad over USB, using the stock
  firmware's built-in update protocol (HID report ID 5).
- **Dump tools**: `capture.py` and `capture5.py` read flash through the SWire probe
  (see [docs/SWIRE.md](../docs/SWIRE.md)), and `hid/*.py` analyse a dump file offline.

New here? Follow **[GUIDE.md](../GUIDE.md)**, which walks through dumping, checking, building and
flashing in order. This page is the reference for each script.

**For normal use you only need `capture.py`, `check_dump.py` and `ota_reflash.py`**, or the
[web flasher](https://alexbgreat.github.io/k733-rpn-numpad/flasher/), which runs the same
protocol in the browser. The other OTA scripts are the experiments that worked the protocol
out. They're kept so the findings in [HANDOFF.md §2](../HANDOFF.md) can be reproduced.

## What worked in the end

### Getting the firmware out

One SWire dump, taken once, with `capture.py` and the Pico 2 W probe. What made it reliable:

- **A 3-byte SWire address.** The TLSR8270 uses 3 bytes; only the older 826x uses 2.
  With the wrong width the chip says nothing at all.
- **A byte spacing that suits the chip's clock.** The probe measures the chip's bit period and
  carries the spacing that got an answer into the dump. Spacings of 12 and 14 cells both gave
  identical dumps.
- **Every 128-byte chunk read twice**, and accepted only when both reads match.
- **A solid ground and firm connector pressure.** Most of the early corruption was electrical.
- **Checking the result properly:** the blank region must be all `0xFF`, a duplicated data block
  must match itself, and repeat dumps must agree. `capture5.py` showed six dumps agreeing on all
  524,288 bytes.

### Getting firmware back in

Only one sequence is needed. `ota_reflash.py` and the web flasher both do exactly this:

1. Open the HID collection with **usage page `0x0001`, usage `0x00`, on interface 1** (`Col05` on
   Windows). The keyboard collections belong to the OS.
2. Send **arm** (`0xFF01`). The device replies with next index `0`. This is the first real reply
   you'll ever see from it.
3. Send chunks `0 … size/16` in order. Each is `[index][16 bytes][CRC16-MODBUS]`. Wait for each
   reply; the next index should be the one after.
   The device takes the image size from **chunk 1** (the `firmware_size` field at offset `0x18`).
4. When the last chunk is acknowledged, the device has already checked the CRC-32 of the whole image.
   Send **commit** (`0xFF02`, `[last][last XOR 0xFFFF]`). The device switches to the new slot and
   reboots.

The image needs a valid **JAMCRC** trailer, stored in its last 4 bytes: CRC-32 with no final
inversion, `~zlib.crc32(img[:size-4])`. `patches/build.py` writes it.

### What didn't work, or wasn't needed

| Assumption | What actually happened |
|---|---|
| `0xFF00` returns a firmware version, as in other Telink OTA tools | The stock firmware accepts it but never replies. `ota_probe.py`, `ota_version.py` and `ota_reply.py` all came back empty. |
| A reply right after a write means the device answered | It was **Windows echoing the output report back**. `ota_control.py` proved this: invalid frames "replied" exactly the same way. |
| Feature or input reports carry status | `ota_reply.py` swept report IDs 1–8 both ways and found nothing. |
| Arm is read-only, so safe to poke | Arm enters update mode and **freezes the calculator** until a replug. Harmless, but not a no-op. |
| The image size goes in the arm frame (bytes 19–22) | The firmware ignores it. The scripts still send it, but chunk 1 is what counts. |
| Other Telink opcodes (`0xFF03` confirm, `0xFF05` unlock) are part of the flow | Never needed. Arm, chunks and commit are the whole protocol here. Unknown opcodes just reboot the device. |
| The static analysis ([analysis/OTA.md](../analysis/OTA.md)) had it right | It got the command table right, but couldn't confirm the magic bytes, the reply format or the CRC type. The hardware tests settled all three. See "Corrections" in HANDOFF.md. |
| Finding known strings in a dump means it's good | Early dumps had intact USB IDs and font tables while about 30% of the data was corrupt. |

The key break was `ota_control2.py`, the reboot test. Sending frames one at a time and watching which one
made the numpad drop off USB showed the firmware *was* parsing them: the correct magic and an
unknown opcode reboots it, and wrong magic is ignored. With that established, `ota_arm.py` found the
real reply channel, and `ota_noop_write.py` ran the whole write pipeline with data that can't
change any bits.

### How it was proven, step by step

Each step was tried on hardware before the next. Every step's image is built by
`patches/build.py` (except step 1) and flashed with `ota_reflash.py`.

1. **Reflash the identical stock image.** Programming flash can only clear bits, so writing
   identical bytes changes nothing physically, even over the running copy. That made the first full
   round trip, commit included, a safe test. The numpad came back normally.
2. **Change only the USB product string** to "RPN Numpad". The device accepted a *modified* image,
   which confirmed the JAMCRC trailer, and enumerated under the new name.
3. **Run injected code:** a display test patch (which produced the segment map), then SRAM and
   stack surveys. An early SRAM test crashed and revealed the instruction cache at `0x845500`. The
   RPN stack went elsewhere.
4. **A minimal knob menu, then RPN mode.** RPN mode is what the numpad runs today.

An aborted upload is never committed, so recovering from one is just a replug.

## Setup

```powershell
pip install hidapi
```

The scripts import it as `hid`. Plug the numpad in **by USB cable**, not the 2.4 GHz
dongle or Bluetooth. They were developed on Windows; hidapi also runs on macOS and Linux,
though the scripts haven't been tried there. On Linux you'll need a udev rule or root to open
the device.

Run them from the repo root, so default file names like `k733_flash.bin` resolve.

## How the numpad shows up

USB ID `320F:509D`. The firmware exposes two USB interfaces and seven HID collections.
The update channel is the collection with **usage page `0x0001`, usage `0x00`, on interface 1**.
On Windows its device path contains `Col05`. The scripts find it by those values.

Every command is a 33-byte output report:

```
[05] [n+9] [01] [n+7] [n+3] [04 52 28 00] [command or chunk index, LE16] [payload…]  zero-padded
```

The four magic bytes `04 52 28 00` are mandatory: without them the report is ignored.

**Windows echoes your own output report back** as if it were input. A "reply" that's
byte-for-byte what you sent is that echo, not the device. The device sends real replies
only while it's in update mode (after `0xFF01`). A reply carries the next chunk index it
expects, LE16, at bytes 9–10.

| Command | What it does | Risk |
|---|---|---|
| `0xFF00` | Recognised, but does nothing and gets no reply. | Safe. |
| `0xFF01` arm | Enters update mode. **The calculator freezes until the numpad is replugged** or a commit reboots it. A 180 s session timer starts: on expiry the device erases the spare slot and reboots. | Harmless; replug to recover. |
| data chunk | `[index][16 bytes][CRC16-MODBUS]`. Programmed, read back and acknowledged with the next index. | Writes the spare slot only. |
| `0xFF02` commit | Switches to the uploaded image and reboots. Refused unless the whole image's CRC passed. | Installs the image. |
| anything else | Reboots the device. An out-of-range chunk index can reach an erase path. | Don't send blind. |

The full protocol, and what the device verifies, is in [HANDOFF.md §2](../HANDOFF.md).

## `ota_reflash.py`: the flasher

```powershell
python tools/ota_reflash.py k733_rpn.bin
```

Flashes an image. With no argument it flashes `k733_flash.bin`, your stock dump, which is how
you **go back to stock**. The file can be a full 512 KiB dump or just the firmware. Only the
first `firmware_size` bytes (the size field at offset `0x18`) are sent.

What it does:

1. **Checks the file before touching the device**: the `KNLT` marker at `0x8`, the size
   rules (`(size & 0xF) == 4`, at most `0x40000`) and the JAMCRC trailer. A bad file is
   rejected with "image rejected, nothing sent".
2. **Arms** the device (`0xFF01`) and expects next index 0.
3. **Streams** every 16-byte chunk in order. It waits for each acknowledgement, retries once
   if the device asks for the same chunk again, and otherwise **aborts before the commit**.
4. After the final chunk is acknowledged, which means the device has verified the CRC-32 of the
   whole image, it sends **commit** (`0xFF02`).

A normal run takes about 16 seconds. Output looks like this (flashing `k733_rpn.bin`; timings will vary):

```
image 129412 bytes, 8089 chunks (0..8088), image-crc 41 A9 61 3B
collections before: 7
arm: next_index=0 (want 0)
  1024/8089 (2s)
  ...
all 8089 chunks acked in 16s
image CRC32 verified on device (final chunk acked)
committing: 05 0F 01 0D 09 04 52 28 00 02 FF 98 1F 67 E0 00

COMMIT SENT
collections after: …  (replug and check the calculator)
```

The numpad drops off USB and comes back within about a second. An image built by
`patches/build.py` enumerates as **RPN Numpad**.

| Message | Meaning / what to do |
|---|---|
| `Col05 not found -- replug` | The update collection isn't visible. Check the cable (not the dongle), then replug. |
| `arm did not ack index 0` | The device didn't enter update mode. Nothing was written. Replug and retry. |
| `chunk N not acked … ABORTED before commit` | The upload stopped partway. **Nothing was installed**, and the old firmware is still active. Replug to get the calculator back, then retry. |
| `image rejected, nothing sent: …` | The file failed a check. Rebuild it, or check you picked the right file. |

## The experiments

These scripts are how the protocol was established, in roughly this order. None of them
sends a commit. Some freeze the calculator or reboot the numpad; a replug fixes either.

| Script | What it sends | What it showed | Side effects |
|---|---|---|---|
| `ota_probe.py` | `0xFF00` to each of the numpad's HID collections | Lists the collections (usage page, interface, path), which ones Windows owns, and which accept report 5 | None |
| `ota_version.py` | `0xFF00`, then drains reads | Stock firmware sends no version reply; everything read back is the Windows echo | None |
| `ota_reply.py` | Feature/input report reads (IDs 1–8) before and after `0xFF00` | No hidden reply channel outside update mode | None |
| `ota_control.py` | `0xFF00` plus deliberately invalid frames (bad magic, unused opcode, zeros) | Replies are identical to requests, so they're echoes. Proved the echo, not parsing. | None |
| `ota_control2.py` | The same five frames one at a time, re-enumerating between each | **The reboot oracle**: frames with valid magic and an unknown opcode reboot the device, so the firmware parses the frames and checks the magic | Reboots the numpad (harmless) |
| `ota_arm.py` | `0xFF01` only | Arm enters update mode and the device replies with next index 0, which found the reply channel | **Freezes the calculator**: replug |
| `ota_noop_write.py` | Arm, then chunk 0 of sixteen `0xFF` bytes | The write pipeline works end to end. Writing `0xFF` can't clear any flash bit, so it changes nothing. | **Freezes the calculator**: replug |

## Dump tools

| Script | Use |
|---|---|
| `capture.py [out.bin] [COMnn]` | Read a chunk-confirmed flash dump from the SWire probe over its USB serial port. Default output `k733_flash.bin`. |
| `check_dump.py [file]` | Check a dump: firmware CRC, blank areas, and whether it's the stock build the RPN patch fits. Compares only the firmware region, since everything from `0x40000` up differs between units (settings, MAC, pairing keys). |
| `capture5.py [COMnn]` | Take five more dumps and compare them byte for byte with each other and with `k733_flash.bin`. Writes `dump1.bin`…, plus a per-byte majority vote if they disagree. |

## Offline firmware analysis (`hid/`)

Each script takes a dump file: `python tools/hid/usb.py k733_flash.bin`. They only read the file.

| Script | Prints |
|---|---|
| `hid/usb.py` | The USB configuration descriptor: interfaces, HID descriptors, endpoints. |
| `hid/hid.py` | Searches for vendor and VIA usage pages, and decodes the HID report descriptors. |
| `hid/hid2.py` | A fuller report-descriptor decode, including the vendor page `0xFF01` collection. Used to check for VIA/QMK raw HID (`0xFF60`): there isn't one. |
| `hid/ota.py` | Looks for firmware slots (the `KNLT` marker), a per-64 KB content census, and where the OTA opcodes appear. |
| `hid/via.py` | The keymap table at `0x46000`, decoded to key names. |
