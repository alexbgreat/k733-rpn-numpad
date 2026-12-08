#!/usr/bin/env python3
"""Send 0xFF01 (arm/start, labelled flash-read-only by the disassembly) and
watch for a status reply. NO data chunks and NO commit (0xFF02) follow, so
nothing is written: an arm that is never fed and never committed is cleared by
the next reboot. Pure read sweep afterwards.
"""
import struct, time, hid

VID, PID, REPORT_ID, REPORT_LEN = 0x320F, 0x509D, 0x05, 33


def frame(payload, magic=(0x04, 0x52, 0x28, 0x00)):
    n = len(payload)
    r = bytes([REPORT_ID, n + 9, 0x01, n + 7, n + 3, *magic]) + payload
    return r + bytes(REPORT_LEN - len(r))


def find05():
    return next((e for e in hid.enumerate()
                 if e["vendor_id"] == VID and e["product_id"] == PID
                 and e["usage_page"] == 0x0001 and e["usage"] == 0x00), None)


def present():
    return len([e for e in hid.enumerate()
                if e["vendor_id"] == VID and e["product_id"] == PID])


# Header: the FF01 start reportedly carries a LE32 size at report bytes 19-22,
# required (size & 0xF) == 4 and <= 0x40000. Declare a tiny, well-formed size so
# the start is accepted; this commits nothing on its own.
payload = struct.pack("<H", 0xFF01) + bytes(8) + struct.pack("<I", 0x14)
pkt = frame(payload)
print("arm frame: " + " ".join(f"{b:02X}" for b in pkt[:24]))
print(f"device collections before: {present()}\n")

e = find05()
if e is None:
    raise SystemExit("Col05 not found")
d = hid.device(); d.open_path(e["path"]); d.set_nonblocking(0)
try:
    d.write(pkt)
    for i in range(8):
        try:
            r = bytes(d.read(64, 600))
        except Exception as ex:
            print(f"  read {i}: error {type(ex).__name__}"); break
        if not r:
            print(f"  read {i}: (timeout)"); continue
        echo = r[:REPORT_LEN] == pkt[:REPORT_LEN]
        print(f"  read {i}: " + " ".join(f"{b:02X}" for b in r[:20])
              + ("   echo" if echo else "   >>> REPLY (not echo)"))
finally:
    d.close()

time.sleep(0.8)
n = present()
print(f"\ndevice collections after: {n}" + ("   (unchanged, stayed up)" if n == 7
      else "   *** state changed / rebooted"))
