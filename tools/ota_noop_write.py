#!/usr/bin/env python3
"""Exercise the OTA write pipeline with a chunk that CANNOT clear any flash bit.

The data payload is 16 bytes of 0xFF. Flash page-program only turns 1 bits into
0 bits, so programming 0xFF changes nothing physically, wherever the target is.
This still drives the whole path: arm -> chunk -> per-chunk CRC16 -> program ->
read-back verify -> status. The status byte is then diagnostic:
    0  target read back as 0xFF  -> region was erased (consistent with slot B)
    3  target held real data     -> NOT erased; nothing harmed (no bits cleared)

Commit (0xFF02) is NEVER sent, so the bootloader's active-slot choice is
untouched. Only chunk index 0 is sent (== the next-expected index after arm),
never a higher index, so the out-of-range ERASE path is not reached.
"""
import struct, time, hid

VID, PID, REPORT_ID, REPORT_LEN = 0x320F, 0x509D, 0x05, 33


def crc16_modbus(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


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


def status_of(reply, sent):
    if reply[:REPORT_LEN] == sent[:REPORT_LEN]:
        return "echo"
    # the reply reuses the frame with a status where the command field was
    return f"status byte9={reply[9]} byte10={reply[10]}"


# arm: declare size 0x14 (last index = 1), same framing the device accepted before
arm = frame(struct.pack("<H", 0xFF01) + bytes(8) + struct.pack("<I", 0x14))

# data chunk index 0, 16 x 0xFF, CRC16 over [index(2) + data(16)]
idx = 0
data = b"\xFF" * 16
body = struct.pack("<H", idx) + data
chunk = frame(body + struct.pack("<H", crc16_modbus(body)))

print("arm  : " + " ".join(f"{b:02X}" for b in arm[:24]))
print("chunk: " + " ".join(f"{b:02X}" for b in chunk[:31]))
print(f"       (16x0xFF payload, index 0, crc16={crc16_modbus(body):04X})")
print(f"collections before: {present()}\n")

e = find05()
d = hid.device(); d.open_path(e["path"]); d.set_nonblocking(0)
try:
    d.write(arm)
    r = bytes(d.read(64, 800))
    print("arm reply  : " + (" ".join(f"{b:02X}" for b in r[:20]) if r else "(none)")
          + (f"   [{status_of(r, arm)}]" if r else ""))

    d.write(chunk)
    got = None
    for i in range(6):
        r = bytes(d.read(64, 800))
        if not r:
            print(f"chunk read {i}: (timeout)"); continue
        s = status_of(r, chunk)
        print(f"chunk read {i}: " + " ".join(f"{b:02X}" for b in r[:20]) + f"   [{s}]")
        if s != "echo":
            got = r; break
    print()
    if got is not None:
        st = got[9]
        meaning = {0: "OK -> target read back as 0xFF (region was erased)",
                   3: "VERIFY FAIL -> target held data, nothing cleared (safe)"}.get(
                       st, f"status {st} (see code table)")
        print(f"RESULT: {meaning}")
    else:
        print("RESULT: no status reply distinguishable from echo")
finally:
    d.close()

time.sleep(0.8)
n = present()
print(f"\ncollections after: {n}  "
      + ("(stayed up)" if n == 7 else "*** changed/rebooted"))
print("NOTE: device left armed, not committed. Replug to exit update mode.")
