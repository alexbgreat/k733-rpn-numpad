#!/usr/bin/env python3
"""Read the firmware's actual CMD_VERSION reply.

The first thing Windows hands back is the echoed OUTPUT report, which is not a
response. So drain several reads and report every frame that is NOT the echo.
Only opcode 0xFF00 is sent -- the one opcode proven not to reset the device.
"""
import struct, time, hid

VID, PID, REPORT_ID, REPORT_LEN = 0x320F, 0x509D, 0x05, 33


def frame(payload, magic=(0x04, 0x52, 0x28, 0x00)):
    n = len(payload)
    r = bytes([REPORT_ID, n + 9, 0x01, n + 7, n + 3, *magic]) + payload
    return r + bytes(REPORT_LEN - len(r))


def find(sub):
    return next((e for e in hid.enumerate()
                 if e["vendor_id"] == VID and e["product_id"] == PID
                 and sub in e["path"]), None)


pkt = frame(struct.pack("<H", 0xFF00))
print("sent: " + " ".join(f"{b:02X}" for b in pkt[:14]) + " ...\n")

for col in (b"Col05", b"Col04", b"Col02", b"Col03"):
    e = find(col)
    if e is None:
        print(f"{col.decode()}: absent"); continue
    print(f"{col.decode()}  usage_page=0x{e['usage_page']:04X} usage=0x{e['usage']:02X}")
    d = hid.device()
    try:
        d.open_path(e["path"])
    except Exception as ex:
        print(f"   open failed: {type(ex).__name__}\n"); continue
    try:
        d.set_nonblocking(0)
        try:
            d.write(pkt)
        except Exception as ex:
            print(f"   write failed: {type(ex).__name__}\n"); continue
        seen = 0
        for attempt in range(6):
            try:
                r = bytes(d.read(64, 700))
            except Exception as ex:
                print(f"   read {attempt}: error {type(ex).__name__}")
                break
            if not r:
                print(f"   read {attempt}: (timeout)")
                continue
            seen += 1
            echo = r[:REPORT_LEN] == pkt[:REPORT_LEN]
            tag = "echo of our frame" if echo else ">>> NOT THE ECHO"
            print(f"   read {attempt}: {len(r)}B  "
                  + " ".join(f"{b:02X}" for b in r[:20]) + f"   {tag}")
            if not echo:
                print("        full: " + " ".join(f"{b:02X}" for b in r))
                asc = "".join(chr(b) if 32 <= b < 127 else "." for b in r)
                print(f"        ascii |{asc}|")
        if not seen:
            print("   nothing received")
    finally:
        try: d.close()
        except Exception: pass
    print()
    time.sleep(0.3)
