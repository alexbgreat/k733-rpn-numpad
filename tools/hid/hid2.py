import sys
d = open(sys.argv[1],"rb").read()
# HID item prefix: bTag = bits7-4, bType = bits3-2, bSize = bits1-0
MAIN   = {8:"Input",9:"Output",11:"Feature",10:"Collection",12:"End Collection"}
GLOBAL = {0:"Usage Page",1:"Logical Min",2:"Logical Max",3:"Physical Min",
          4:"Physical Max",5:"Unit Exp",6:"Unit",7:"Report Size",
          8:"Report ID",9:"Report Count"}
LOCAL  = {0:"Usage",1:"Usage Min",2:"Usage Max"}
UPAGE  = {0x01:"Generic Desktop",0x07:"Keyboard",0x08:"LED",0x0C:"Consumer",
          0xFF60:"VENDOR 0xFF60 == VIA/QMK raw HID",0xFF01:"VENDOR 0xFF01",
          0xFF1C:"VENDOR 0xFF1C",0xFF00:"VENDOR 0xFF00"}

def decode(off, nitems=400, stop_at_end_depth0=True):
    i, depth, out = off, 0, []
    while i < len(d) and nitems > 0:
        b = d[i]
        sz = b & 3; sz = 4 if sz == 3 else sz
        typ, tag = (b >> 2) & 3, (b >> 4) & 15
        val = int.from_bytes(d[i+1:i+1+sz], "little") if sz else None
        if typ == 0:
            nm = MAIN.get(tag, f"Main/{tag}")
        elif typ == 1:
            nm = GLOBAL.get(tag, f"Global/{tag}")
        elif typ == 2:
            nm = LOCAL.get(tag, f"Local/{tag}")
        else:
            break
        extra = ""
        if nm == "Usage Page":
            extra = "   <<< " + UPAGE.get(val, hex(val))
        if nm == "Collection": depth += 1
        txt = f"{'  '*max(depth,0)}{nm}" + (f" = 0x{val:X}" if val is not None else "")
        out.append(txt + extra)
        if nm == "End Collection":
            depth -= 1
            if depth <= 0 and stop_at_end_depth0:
                out.append("--- end of top-level collection ---")
                i += 1 + sz
                break
        i += 1 + sz
        nitems -= 1
    return out, i

print("=== vendor usage page 0xFF01 found at 0x1D2E9 -- show its collection ===")
# Walk back to the enclosing Collection start by scanning a little before it.
start = 0x1D2E9
print("  raw from 0x1D2E4: " + " ".join(f"{x:02X}" for x in d[0x1D2E4:0x1D2E4+40]))
for l in decode(start, 40, False)[0]: print("   " + l)

print("\n=== descriptor at 0x1DB90: locate every vendor collection in it ===")
i = 0x1DB90
raw = d[i:i+400]
for k in range(len(raw)-3):
    if raw[k] == 0x06 and raw[k+2] == 0xFF:      # 2-byte usage page, high byte FF
        pg = raw[k+1] | 0xFF00
        print(f"  @0x{i+k:05X}  Usage Page 0x{pg:04X}  "
              f"{UPAGE.get(pg,'(unknown vendor)')}")
        print("     " + " ".join(f"{x:02X}" for x in raw[k:k+34]))
        for l in decode(i+k, 26, False)[0]: print("      " + l)
