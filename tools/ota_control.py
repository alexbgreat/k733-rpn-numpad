#!/usr/bin/env python3
"""Control experiment: is Col05's reply a real protocol response, or an echo?

A reply that always mirrors the request proves nothing. So send a valid
CMD_VERSION frame alongside deliberately INVALID ones (wrong magic, unused
opcode, all zeros, a distinctive marker). If every reply equals its own
request, the channel is echoing and the firmware is not parsing. If the valid
frame yields something different, it is really being processed.

Still read-only: no START (0xFF01), END (0xFF02), CONFIRM (0xFF03) or
UNLOCK (0xFF05) opcode is ever sent.
"""
import struct, hid

VID, PID, REPORT_ID, REPORT_LEN = 0x320F, 0x509D, 0x05, 33
PATH_MATCH = b"Col05"


def frame(payload, magic=(0x04, 0x52, 0x28, 0x00)):
    n = len(payload)
    r = bytes([REPORT_ID, n + 9, 0x01, n + 7, n + 3, *magic]) + payload
    return r + bytes(REPORT_LEN - len(r))


CASES = [
    ("valid CMD_VERSION 0xFF00", frame(struct.pack("<H", 0xFF00))),
    ("bad magic, same opcode",   frame(struct.pack("<H", 0xFF00),
                                       magic=(0xAA, 0xBB, 0xCC, 0xDD))),
    ("valid magic, junk opcode", frame(struct.pack("<H", 0x1234))),
    ("marker payload DEAD",      frame(bytes([0xDE, 0xAD]))),
    ("all zeros but report id",  bytes([REPORT_ID]) + bytes(REPORT_LEN - 1)),
]

ent = next((e for e in hid.enumerate()
            if e["vendor_id"] == VID and e["product_id"] == PID
            and PATH_MATCH in e["path"]), None)
if ent is None:
    raise SystemExit("Col05 interface not found -- is the numpad plugged in?")

d = hid.device(); d.open_path(ent["path"]); d.set_nonblocking(0)
print(f"probing {ent['path'].decode(errors='replace')[:70]}\n")
echoes = 0
try:
    for name, pkt in CASES:
        try:
            d.write(pkt)
            rep = bytes(d.read(64, 1500))
        except Exception as e:
            print(f"  {name:<26} error {type(e).__name__}: {e}")
            continue
        if not rep:
            print(f"  {name:<26} NO RESPONSE")
            continue
        same = rep[:REPORT_LEN] == pkt[:REPORT_LEN]
        if same: echoes += 1
        print(f"  {name:<26} {len(rep)}B  "
              + " ".join(f"{b:02X}" for b in rep[:14])
              + ("   == REQUEST (echo)" if same else "   != request  <<< REAL REPLY"))
finally:
    d.close()

print()
if echoes == len([c for c in CASES]):
    print("VERDICT: every reply mirrored its request. This is an echo channel;")
    print("         there is no evidence the firmware parses these frames.")
elif echoes:
    print(f"VERDICT: {echoes} echoed, the rest differed -- inspect the differing ones.")
else:
    print("VERDICT: no reply matched its request; the device is answering for real.")
