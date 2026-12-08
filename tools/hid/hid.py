import sys
d = open(sys.argv[1],"rb").read()

print("=== search for a VIA/QMK raw-HID vendor page (06 60 FF = usage page 0xFF60) ===")
for pat,name in [(bytes([0x06,0x60,0xFF]),"usage page 0xFF60 (QMK/VIA raw HID)"),
                 (bytes([0x06,0x00,0xFF]),"usage page 0xFF00 (generic vendor)"),
                 (bytes([0x06,0x01,0xFF]),"usage page 0xFF01 (vendor)"),
                 (b"vial",             "'vial' magic"),
                 (bytes([0x09,0x61]),     "usage 0x61")]:
    hits, s = [], 0
    while True:
        k = d.find(pat, s)
        if k < 0: break
        hits.append(k); s = k+1
        if len(hits) > 8: break
    print(f"  {name:<38} " + (", ".join(f"0x{h:05X}" for h in hits) if hits else "not found"))

# Minimal HID report-descriptor item decoder.
TAGS = {(0,1):"Usage Page",(0,2):"Logical Min",(0,3):"Logical Max",
        (0,7):"Report Size",(0,8):"Report ID",(0,9):"Report Count",
        (1,0):"Usage",(1,1):"Usage Min",(1,2):"Usage Max",
        (2,8):"Input",(2,9):"Output",(2,11):"Feature",
        (2,10):"Collection",(2,12):"End Collection"}
UPAGE = {0x01:"Generic Desktop",0x07:"Keyboard",0x08:"LED",0x0C:"Consumer",
         0xFF60:"VENDOR 0xFF60 (VIA raw HID)"}

def parse(off, limit=160):
    i, out = off, []
    while i < off+limit and i < len(d):
        b = d[i]
        if b == 0: break
        size = b & 3; size = 4 if size == 3 else size
        typ, tag = (b >> 2) & 3, (b >> 4) & 15
        val = int.from_bytes(d[i+1:i+1+size], "little") if size else 0
        nm = TAGS.get((typ,tag), f"t{typ}/g{tag}")
        extra = ""
        if nm == "Usage Page": extra = f"  <- {UPAGE.get(val,hex(val))}"
        out.append(f"      {nm:<14} 0x{val:04X}{extra}")
        i += 1 + size
        if nm == "End Collection" and len(out) > 6: break
    return out

for off in (0x1D204, 0x1DB30, 0x1DB90):
    print(f"\n=== HID report descriptor at 0x{off:05X} ===")
    print("   raw: " + " ".join(f"{x:02X}" for x in d[off:off+28]))
    for l in parse(off): print(l)
