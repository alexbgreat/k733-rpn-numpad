import sys
d = open(sys.argv[1],"rb").read()
DT = {1:"DEVICE",2:"CONFIG",3:"STRING",4:"INTERFACE",5:"ENDPOINT",
      0x21:"HID",0x22:"REPORT"}
print("=== candidate USB CONFIGURATION descriptors (09 02 ...) ===")
for k in range(len(d)-9):
    if d[k] == 9 and d[k+1] == 2:
        total = d[k+2] | (d[k+3] << 8)
        nif, cfgv = d[k+4], d[k+5]
        if not (1 <= nif <= 6 and 16 <= total <= 512): continue
        # must be followed by an interface descriptor
        if not (d[k+9] == 9 and d[k+10] == 4): continue
        print(f"\n@0x{k:05X}  wTotalLength={total} bNumInterfaces={nif}")
        i, end = k, k + total
        while i < end and i < len(d):
            bl, bt = d[i], d[i+1]
            if bl == 0: break
            nm = DT.get(bt, f"type{bt}")
            if nm == "INTERFACE":
                print(f"   INTERFACE  num={d[i+2]} alt={d[i+3]} nEP={d[i+4]} "
                      f"class={d[i+5]:02X} sub={d[i+6]:02X} proto={d[i+7]:02X}"
                      + ("  (HID)" if d[i+5] == 3 else ""))
            elif nm == "ENDPOINT":
                a = d[i+2]
                mps = d[i+4] | (d[i+5] << 8)
                print(f"     ENDPOINT  0x{a:02X} {'IN ' if a & 0x80 else 'OUT'} "
                      f"attr={d[i+3]:02X} maxpkt={mps} interval={d[i+6]}")
            elif nm == "HID":
                rl = d[i+7] | (d[i+8] << 8)
                print(f"     HID        bcd={d[i+3]|(d[i+4]<<8):04X} "
                      f"numdesc={d[i+5]} reportType={d[i+6]:02X} reportLen={rl}")
            else:
                print(f"   {nm} (len {bl})")
            i += bl
