import sys, collections
d = open(sys.argv[1],"rb").read()

print("=== flash layout: is there a second firmware slot? ===")
print("  Telink firmware images carry 'KNLT' at image_base+8.")
for base in (0x00000,0x10000,0x20000,0x30000,0x40000,0x3E000,0x3F000,0x78000):
    print(f"   base 0x{base:05X}: +0 {' '.join(f'{x:02X}' for x in d[base:base+8])}"
          f"  +8 {d[base+8:base+12]!r}"
          + ("   <<< KNLT" if d[base+8:base+12]==b'KNLT' else ""))

print("\n=== content census per 64KB on the VERIFIED image ===")
for off in range(0, len(d), 0x10000):
    blk = d[off:off+0x10000]
    c = collections.Counter(blk)
    ff = c.get(0xFF,0); z = c.get(0x00,0)
    print(f"  0x{off:05X}: distinct={len(c):3d}  0xFF={100*ff/len(blk):6.2f}%  "
          f"0x00={100*z/len(blk):6.2f}%"
          + ("   (erased/spare)" if ff/len(blk) > 0.95 else ""))

print("\n=== Telink OTA control opcodes as LE16 (01 FF, 02 FF, ...) ===")
for v,name in ((0xFF00,"FW_VERSION_REQ"),(0xFF01,"OTA_START"),(0xFF02,"OTA_END"),
               (0xFF03,"OTA_START_EXT"),(0xFF04,"FW_VERSION_RSP"),(0xFF05,"OTA_RESULT")):
    pat = bytes([v & 0xFF, v >> 8])
    hits, s = [], 0
    while True:
        k = d.find(pat, s)
        if k < 0: break
        if k < 0x20000: hits.append(k)        # code region only
        s = k+1
        if len(hits) > 10: break
    print(f"  0x{v:04X} {name:<16} " + (", ".join(f"0x{h:05X}" for h in hits) if hits else "not in code"))

print("\n=== CRC16 evidence (Telink OTA uses CRC16, poly 0xA001 reflected) ===")
for pat,name in ((bytes([0x01,0xA0]),"poly 0xA001 literal"),
                 (bytes([0x05,0x80]),"poly 0x8005 literal"),
                 (bytes([0x21,0x10]),"poly 0x1021 literal")):
    hits, s = [], 0
    while True:
        k = d.find(pat, s)
        if k < 0: break
        if k < 0x20000: hits.append(k)
        s = k+1
        if len(hits) > 6: break
    print(f"  {name:<22} " + (", ".join(f"0x{h:05X}" for h in hits) if hits else "not found"))

print("\n=== strings hinting at an update path ===")
for pat in (b"OTA", b"ota", b"boot", b"Boot", b"BOOT", b"upd", b"Upd", b"DFU", b"flash"):
    hits, s = [], 0
    while True:
        k = d.find(pat, s)
        if k < 0: break
        hits.append(k); s = k+1
        if len(hits) > 4: break
    print(f"  {pat.decode():<8} " + (", ".join(f"0x{h:05X}" for h in hits) if hits else "not found"))
