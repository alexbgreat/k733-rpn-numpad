#!/usr/bin/env python
"""Annotated TC32 disassembly: resolves `ldr rN,[pc,#imm]` literals to their
values and tags them (FLASH/REG/SRAM), resolves BL targets, and labels
TC32-only encodings.

Usage:
  python -I tc32ann.py <image.bin> <start_hex> <length_hex>
"""
import sys
import os
import struct

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tc32dis import to_thumb, transcode, tc32_only  # noqa: E402

import capstone  # noqa: E402


def tag(v):
    if 0x800000 <= v < 0x810000:
        return "REG"
    if 0x840000 <= v < 0x860000:
        return "SRAM"
    if v < 0x80000:
        return "FLASH"
    return ""


def run(data, start, length):
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_LITTLE_ENDIAN)
    md.detail = False
    chunk = data[start:start + length]
    th = transcode(chunk)
    out = []
    pos = 0
    while pos < len(chunk) - 1:
        addr = start + pos
        hw = struct.unpack_from("<H", chunk, pos)[0]
        only = tc32_only(hw)
        if only:
            out.append("%08x  %-11s .hword 0x%04x        ; %s" % (addr, "%04x" % hw, hw, only))
            pos += 2
            continue
        # TC32 is Thumb-1 only: a 32-bit decode is legitimate ONLY for the
        # BL/BLX halfword pair (hi 0xF000-0xF7FF + lo 0xF800-0xFFFF).
        t1 = struct.unpack_from("<H", th, pos)[0]
        t2 = struct.unpack_from("<H", th, pos + 2)[0] if pos + 3 < len(th) else 0
        is_bl = (t1 & 0xF800) == 0xF000 and (t2 & 0xF800) in (0xF800, 0xE800)
        got = list(md.disasm(th[pos:pos + (4 if is_bl else 2)], addr, count=1))
        if got and got[0].size == 4 and not is_bl:
            got = []
        if not got:
            out.append("%08x  %-11s .hword 0x%04x        ; undefined" % (addr, "%04x" % hw, hw))
            pos += 2
            continue
        i = got[0]
        raw = " ".join("%02x" % b for b in chunk[pos:pos + i.size])
        note = ""
        # PC-relative literal load
        if i.mnemonic == "ldr" and "[pc," in i.op_str:
            imm = int(i.op_str.split("#")[1].rstrip("]"), 0)
            lit = ((addr + 4) & ~3) + imm
            if 0 <= lit <= len(data) - 4:
                v = struct.unpack_from("<I", data, lit)[0]
                note = "; [%05x] = 0x%08x %s" % (lit, v, tag(v))
        elif i.mnemonic in ("bl", "blx", "b", "bne", "beq", "blt", "bge", "bgt", "ble",
                            "bhi", "bls", "bcs", "bcc", "bmi", "bpl", "bvs", "bvc"):
            note = ""
        out.append("%08x  %-11s %-8s %-24s %s" % (addr, raw, i.mnemonic, i.op_str, note))
        pos += i.size
    return out


def main():
    path, start, length = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    with open(path, "rb") as f:
        data = f.read()
    for ln in run(data, start, length):
        print(ln)


if __name__ == "__main__":
    main()
