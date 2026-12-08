#!/usr/bin/env python3
"""Check a K733 flash dump before you build from it.

  python tools/check_dump.py [k733_flash.bin]

Reports whether the file is a complete, uncorrupted K733 dump, and whether its
firmware is the build the RPN patch was written for. Reads the file only.

Exit status: 0 = good and supported, 1 = damaged (dump again),
2 = intact but a different firmware build (the patch won't apply).

Only the firmware region (0x0 up to firmware_size, 0x1EB14 on stock) is compared
against the known build. Everything unit-specific lives at 0x40000 and above:
settings, keymap, the MAC address and Bluetooth pairing keys, connection state.
So two K733s on the same firmware give different whole-file hashes but the same
firmware CRC. Never compare whole dumps between units.
"""
import struct
import sys
import zlib

STOCK_SIZE = 0x1EB14
STOCK_CRC = 0x8BFAD43F      # the stock firmware the patch was written against
RPNNAME_CRC = 0xCBC81E8C    # same, with the product string renamed to "RPN Numpad"
FLASH_LEN = 0x80000         # 512 KiB


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "k733_flash.bin"
    d = open(path, "rb").read()
    print(f"{path}: {len(d)} bytes")
    problems = []

    if len(d) != FLASH_LEN:
        problems.append(f"size is {len(d)}, a full dump is {FLASH_LEN} (fine for flashing, "
                        "but not a complete backup)")
    ee = d.count(b"\xEE" * 16)
    if ee:
        problems.append(f"{ee} runs of 0xEE: chunks the probe could not confirm. Dump again.")

    if d[8:12] != b"KNLT":
        print("FAIL  no KNLT marker at 0x8: this is not a K733 firmware image, or the read failed")
        return 1
    size = struct.unpack_from("<I", d, 0x18)[0]
    if size & 0xF != 4 or size > 0x40000 or size > len(d):
        print(f"FAIL  firmware_size 0x{size:X} is invalid: the dump is corrupt")
        return 1
    stored = struct.unpack_from("<I", d, size - 4)[0]
    calc = (~zlib.crc32(d[:size - 4])) & 0xFFFFFFFF
    if stored != calc:
        print(f"FAIL  firmware CRC mismatch (stored 0x{stored:08X}, computed 0x{calc:08X}):")
        print("      the firmware part of the dump is corrupt. Check ground and the SWS")
        print("      connection, then dump again.")
        return 1
    print(f"OK    firmware intact: {size} bytes, CRC 0x{calc:08X}")
    nv = d[0x40000:]
    if len(nv) and nv.count(0xFF) == len(nv):
        problems.append("0x40000 and up is all blank: a real dump has settings, keymap and pairing "
                        "data there. Was the read cut short?")

    blank = d[0x20000:0x40000]
    if len(blank) == 0x20000 and blank.count(0xFF) != len(blank):
        bad = sum(1 for o in range(0, len(blank), 128) if blank[o:o + 128] != b"\xFF" * 128)
        problems.append(f"{bad} chunks in the spare slot (0x20000-0x3FFFF) aren't blank. Usually a "
                        "read error, but a pending update can leave data there.")

    for p in problems:
        print("WARN  " + p)

    if size == STOCK_SIZE and calc == STOCK_CRC:
        print("OK    stock firmware build 0x8BFAD43F: the RPN patch applies.")
    elif size == STOCK_SIZE and calc == RPNNAME_CRC:
        print("OK    stock firmware with the RPN Numpad rename: the RPN patch applies.")
    elif size != STOCK_SIZE:
        print(f"NOTE  firmware_size 0x{size:X} is not stock 0x{STOCK_SIZE:X}: this is a patched")
        print("      image, not a stock dump. Build from a stock dump instead.")
        return 2
    else:
        print(f"NOTE  firmware build 0x{calc:08X} is not the one the patch was written for")
        print(f"      (0x{STOCK_CRC:08X}). The dump looks intact, but the patch's addresses")
        print("      won't match, and build.py will refuse it. Keep the dump as your backup.")
        return 2
    print("\nKeep this file somewhere safe: it is the only way back to stock, and it holds this")
    print("numpad's MAC address and Bluetooth pairing keys, so don't share it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
