#!/usr/bin/env python
"""TC32 (Telink TLSR8x) disassembler: inverse-permute top 5 bits of each
halfword to get ARM Thumb-1, then disassemble with Capstone.

Permutation table TOP/INV from common/tc32isa.py in
github.com/goyamamoto/tc32-devtools (Apache-2.0).

Usage:
  python -I tc32dis.py <image.bin> <start_hex> <length_hex> [--raw]
"""
import sys

# TC32 top five bits -> Thumb top five bits.
TOP = [0x08, 0x09, 0x0a, 0x0b, 0x10, 0x11, 0x12, 0x13, 0x0e, 0x0f, 0x0c, 0x0d, 0x16, 0x17, 0x14, 0x15,
       0x1c, 0x1d, 0x1e, 0x1f, 0x04, 0x05, 0x06, 0x07, 0x1a, 0x1b, 0x18, 0x19, 0x02, 0x03, 0x00, 0x01]
INV = [0] * 32
for _tc, _th in enumerate(TOP):
    INV[_th] = _tc

assert sorted(TOP) == list(range(32))


def to_thumb(hw):
    return (TOP[hw >> 11] << 11) | (hw & 0x7FF)


def to_tc32(hw):
    return (INV[hw >> 11] << 11) | (hw & 0x7FF)


def transcode(data):
    """TC32 bytes -> Thumb bytes (little-endian halfwords)."""
    out = bytearray(len(data) & ~1)
    for i in range(0, len(data) - 1, 2):
        hw = data[i] | (data[i + 1] << 8)
        th = to_thumb(hw)
        out[i] = th & 0xFF
        out[i + 1] = th >> 8
    return bytes(out)


# --- TC32-only encodings living in Thumb's undefined space -----------------
# ranges given by tc32isa.py docstring (these are TC32 halfword values)
def tc32_only(hw):
    if 0x6BC0 <= hw <= 0x6BDF:
        return "tc32-only (0x6bc0-0x6bdf: treti/tmcsr/tmrss class)"
    if 0x6800 <= hw <= 0x69FF:
        return "tc32-only (0x6800-0x69ff)"
    if 0xCF00 <= hw <= 0xCFFF:
        return "tc32-only (0xcf00-0xcfff: tserv class)"
    return None


def make_md():
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    return md


def disasm(data, base, start, length, show_raw=False):
    """Yield (addr, tc32_bytes, mnemonic, op_str) lines as strings."""
    md = make_md()
    off = start - base
    chunk = data[off:off + length]
    th = transcode(chunk)
    lines = []
    pos = 0
    while pos < len(chunk) - 1:
        addr = start + pos
        hw = chunk[pos] | (chunk[pos + 1] << 8)
        only = tc32_only(hw)
        if only:
            lines.append("%08x  %04x        .hword 0x%04x  ; %s" % (addr, hw, hw, only))
            pos += 2
            continue
        got = list(md.disasm(th[pos:pos + 4], addr, count=1))
        if not got:
            lines.append("%08x  %04x        .hword 0x%04x  ; undefined" % (addr, hw, hw))
            pos += 2
            continue
        i = got[0]
        rawtc = " ".join("%02x" % b for b in chunk[pos:pos + i.size])
        lines.append("%08x  %-11s %-8s %s" % (addr, rawtc, i.mnemonic, i.op_str))
        pos += i.size
    return lines


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 1
    path = sys.argv[1]
    start = int(sys.argv[2], 16)
    length = int(sys.argv[3], 16)
    with open(path, "rb") as f:
        data = f.read()
    for ln in disasm(data, 0, start, length):
        print(ln)
    return 0


if __name__ == "__main__":
    sys.exit(main())
