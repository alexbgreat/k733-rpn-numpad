import sys
d = open(sys.argv[1],"rb").read()
KC = {0x04:"A",0x1E:"1",0x28:"Enter",0x29:"Esc",0x2A:"Bspc",0x2B:"Tab",
      0x39:"Caps",0x43:"F10",0x49:"Ins",0x4A:"Home",0x4B:"PgUp",0x4C:"Del",
      0x4D:"End",0x4E:"PgDn",0x4F:"Right",0x50:"Left",0x51:"Down",0x52:"Up",
      0x53:"NumLk",0x54:"KP/",0x55:"KP*",0x56:"KP-",0x57:"KP+",0x58:"KPEnt",
      0x59:"KP1",0x5A:"KP2",0x5B:"KP3",0x5C:"KP4",0x5D:"KP5",0x5E:"KP6",
      0x5F:"KP7",0x60:"KP8",0x61:"KP9",0x62:"KP0",0x63:"KP.",0x67:"KP=",
      0x00:"----",0xFF:"TRNS?"}
def nm(v): return KC.get(v, f"0x{v:02X}")

print("=== 0x46000 raw, 16 bytes per line ===")
for r in range(0, 96, 16):
    o = 0x46000 + r
    print(f"  0x{o:05X}  " + " ".join(f"{x:02X}" for x in d[o:o+16]))

print("\n=== grouping hypotheses ===")
blk = d[0x46000:0x46000+96]
for g in (2, 3, 4):
    print(f"\n  -- {g}-byte entries --")
    for i in range(0, 48, g):
        e = blk[i:i+g]
        guess = " ".join(nm(x) for x in e)
        print(f"     +{i:03d}  " + " ".join(f"{x:02X}" for x in e) + f"   [{guess}]")

print("\n=== VIA stores dynamic keymap keycodes BIG-endian 16-bit; test both ===")
for lbl, be in (("big-endian", True), ("little-endian", False)):
    vals = []
    for i in range(0, 32, 2):
        hi, lo = blk[i], blk[i+1]
        v = (hi << 8) | lo if be else (lo << 8) | hi
        vals.append(v)
    print(f"  {lbl:<14} " + " ".join(f"{v:04X}" for v in vals))
    plaus = sum(1 for v in vals if 0x0004 <= v <= 0x00A4)
    print(f"                 plausible basic HID keycodes (0x04-0xA4): {plaus}/16")

print("\n=== VIA protocol-version constants anywhere in image? ===")
for v in (0x0009, 0x000A, 0x000B, 0x000C, 0x000D):
    for order, pat in (("LE", bytes([v & 0xFF, v >> 8])), ("BE", bytes([v >> 8, v & 0xFF]))):
        n = d.count(pat)
        if order == "BE" and v == 0x000C:
            print(f"  proto 0x{v:04X} {order}: {n} occurrences (weak signal, short pattern)")
print("\n=== strings that would betray a VIA/QMK lineage ===")
import re
for pat in (b"via", b"VIA", b"vial", b"qmk", b"QMK", b"keymap", b"Redragon", b"K733", b"COVE"):
    hits, s = [], 0
    while True:
        k = d.find(pat, s)
        if k < 0: break
        hits.append(k); s = k + 1
        if len(hits) > 4: break
    print(f"  {pat.decode():<10} " + (", ".join(f"0x{h:05X}" for h in hits) if hits else "not found"))
print("\n=== USB string descriptors (type 0x03) near the config descriptor ===")
for k in range(0x1E800, 0x1EC00):
    if d[k+1] == 0x03 and 4 <= d[k] <= 64 and (d[k] % 2) == 0:
        try: s = d[k+2:k+d[k]].decode("utf-16-le")
        except Exception: continue
        if s.isprintable() and len(s.strip()) > 2:
            print(f"  0x{k:05X}  {s!r}")
