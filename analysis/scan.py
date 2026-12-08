#!/usr/bin/env python
"""Scanners over the TC32 image: literal-pool word hunt, BL call graph,
peripheral/SRAM reference census.

Usage:
  python -I scan.py <image.bin> words   <lo_hex> <hi_hex> [scan_end_hex]
  python -I scan.py <image.bin> bl      [scan_end_hex]        -- list all BL edges
  python -I scan.py <image.bin> callers <target_hex> [scan_end_hex]
  python -I scan.py <image.bin> pools   <lo_hex> <hi_hex>     -- words + which fn loads them
  python -I scan.py <image.bin> regs    <lo_hex> <hi_hex>     -- words in a range, histogram
"""
import sys
import struct
import collections

sys.path.insert(0, __file__.rsplit("\\", 1)[0] if "\\" in __file__ else ".")
from tc32dis import to_thumb, transcode  # noqa: E402

CODE_END = 0x20000


def words(data, lo, hi, end=CODE_END):
    """Every 4-byte-aligned and unaligned LE word in [0,end) whose value is in [lo,hi)."""
    out = []
    for off in range(0, min(end, len(data)) - 3):
        v = struct.unpack_from("<I", data, off)[0]
        if lo <= v < hi:
            out.append((off, v))
    return out


def bl_edges(data, end=CODE_END):
    """Decode every TC32 BL (tjl) pair in [0,end). Returns list of (site, target)."""
    edges = []
    for off in range(0, min(end, len(data)) - 3, 2):
        hw1 = struct.unpack_from("<H", data, off)[0]
        hw2 = struct.unpack_from("<H", data, off + 2)[0]
        t1 = to_thumb(hw1)
        t2 = to_thumb(hw2)
        # Thumb BL: hi = 11110xxxxxxxxxxx (0xF000-0xF7FF), lo = 11111xxxxxxxxxxx (0xF800-0xFFFF)
        if (t1 & 0xF800) == 0xF000 and (t2 & 0xF800) == 0xF800:
            hi = t1 & 0x7FF
            lo = t2 & 0x7FF
            imm = (hi << 12) | (lo << 1)
            if imm & 0x400000:
                imm -= 0x800000
            tgt = off + 4 + imm
            if 0 <= tgt < end:
                edges.append((off, tgt))
    return edges


def main():
    path = sys.argv[1]
    cmd = sys.argv[2]
    with open(path, "rb") as f:
        data = f.read()

    if cmd == "words":
        lo = int(sys.argv[3], 16)
        hi = int(sys.argv[4], 16)
        end = int(sys.argv[5], 16) if len(sys.argv) > 5 else CODE_END
        for off, v in words(data, lo, hi, end):
            print("%08x: %08x%s" % (off, v, "  (aligned)" if off % 4 == 0 else ""))

    elif cmd == "bl":
        end = int(sys.argv[3], 16) if len(sys.argv) > 3 else CODE_END
        edges = bl_edges(data, end)
        print("# %d BL edges" % len(edges))
        for s, t in edges:
            print("%08x -> %08x" % (s, t))

    elif cmd == "callers":
        tgt = int(sys.argv[3], 16)
        end = int(sys.argv[4], 16) if len(sys.argv) > 4 else CODE_END
        edges = bl_edges(data, end)
        hits = [s for s, t in edges if t == tgt]
        print("# %d callers of %08x" % (len(hits), tgt))
        for s in hits:
            print("%08x" % s)

    elif cmd == "fanin":
        end = int(sys.argv[3], 16) if len(sys.argv) > 3 else CODE_END
        edges = bl_edges(data, end)
        c = collections.Counter(t for _, t in edges)
        for t, n in c.most_common():
            print("%08x  %d" % (t, n))

    elif cmd == "regs":
        lo = int(sys.argv[3], 16)
        hi = int(sys.argv[4], 16)
        end = int(sys.argv[5], 16) if len(sys.argv) > 5 else CODE_END
        c = collections.Counter()
        where = collections.defaultdict(list)
        for off in range(0, min(end, len(data)) - 3, 4):
            v = struct.unpack_from("<I", data, off)[0]
            if lo <= v < hi:
                c[v] += 1
                where[v].append(off)
        for v, n in sorted(c.items()):
            print("%08x  x%-3d  at %s" % (v, n, " ".join("%x" % o for o in where[v][:12])))

    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
