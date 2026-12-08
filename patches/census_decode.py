#!/usr/bin/env python
"""Decode a segment-census observation into wire-buffer bit indices.

For each physical mark, note which frame it lit in each group (0-based):
  python patches/census_decode.py 1 3 5      # lit in mod-3 frame 1, mod-5 frame 3, mod-7 frame 5
prints the bit index i (byte*8 + bit) and the wire byte / bit.

With no arguments, prints the full frame table (which bits each frame lights).
"""
import sys


def solve(r3, r5, r7):
    for i in range(104):
        if i % 3 == r3 and i % 5 == r5 and i % 7 == r7:
            return i
    return None


def main():
    if len(sys.argv) == 4:
        r = [int(a) for a in sys.argv[1:]]
        i = solve(*r)
        if i is None:
            sys.exit("no bit has residues %s (i < 104) - recheck the frames" % r)
        print("bit %d = wire[%d] bit %d (mask 0x%02X)" % (i, i // 8, i % 8, 1 << (i % 8)))
        return
    for p in (3, 5, 7):
        for r in range(p):
            print("mod %d frame %d: %s" % (p, r, [i for i in range(104) if i % p == r]))


if __name__ == "__main__":
    main()
