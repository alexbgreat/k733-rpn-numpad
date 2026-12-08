#!/usr/bin/env python3
"""Which frame makes the numpad reboot? Re-runs the SAME five frames as before
(no new or riskier opcodes), one at a time, re-enumerating between each so a
reset is detected and attributed to the frame that caused it.

A reboot is itself harmless -- the device is designed to be power-cycled -- and
is strong evidence the firmware PARSES these frames, since Telink's OTA reboots
on completion or error. The Windows echo told us nothing either way.

Still never sends START (0xFF01), END (0xFF02), CONFIRM (0xFF03) or
UNLOCK (0xFF05).
"""
import struct, time, hid

VID, PID, REPORT_ID, REPORT_LEN = 0x320F, 0x509D, 0x05, 33


def frame(payload, magic=(0x04, 0x52, 0x28, 0x00)):
    n = len(payload)
    r = bytes([REPORT_ID, n + 9, 0x01, n + 7, n + 3, *magic]) + payload
    return r + bytes(REPORT_LEN - len(r))


CASES = [
    ("1 valid CMD_VERSION 0xFF00", frame(struct.pack("<H", 0xFF00))),
    ("2 bad magic, same opcode",   frame(struct.pack("<H", 0xFF00),
                                         magic=(0xAA, 0xBB, 0xCC, 0xDD))),
    ("3 valid magic, opcode 0x1234", frame(struct.pack("<H", 0x1234))),
    ("4 marker payload DEAD",      frame(bytes([0xDE, 0xAD]))),
    ("5 all zeros but report id",  bytes([REPORT_ID]) + bytes(REPORT_LEN - 1)),
]


def collections():
    return [e for e in hid.enumerate()
            if e["vendor_id"] == VID and e["product_id"] == PID]


def col05(ents):
    return next((e for e in ents if b"Col05" in e["path"]), None)


def wait_back(timeout=12.0):
    """A reset drops the device off the bus; wait for it to come back."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        ents = collections()
        if len(ents) >= 7 and col05(ents):
            return time.time() - t0, ents
        time.sleep(0.25)
    return None, collections()


base = collections()
print(f"baseline: {len(base)} collections present\n")

for name, pkt in CASES:
    ents = collections()
    e = col05(ents)
    if e is None:
        took, ents = wait_back()
        e = col05(ents)
        if e is None:
            print(f"  {name:<30} SKIPPED: Col05 absent ({len(ents)} collections)")
            continue
    d = hid.device()
    try:
        d.open_path(e["path"])
    except Exception as ex:
        print(f"  {name:<30} open failed {type(ex).__name__}: {ex}")
        continue
    reply = "-"
    try:
        d.set_nonblocking(0)
        d.write(pkt)
        try:
            r = bytes(d.read(64, 1200))
            reply = (" ".join(f"{b:02X}" for b in r[:12])
                     + ("  (echo)" if r[:REPORT_LEN] == pkt[:REPORT_LEN] else "  DIFFERS"))
        except Exception as ex:
            reply = f"read error ({type(ex).__name__})"
    except Exception as ex:
        reply = f"write error ({type(ex).__name__})"
    finally:
        try: d.close()
        except Exception: pass

    time.sleep(0.6)
    after = collections()
    gone = len(after) < 7 or col05(after) is None
    if gone:
        took, after = wait_back()
        verdict = (f"*** DEVICE RESET, returned after {took:.1f}s"
                   if took is not None else "*** DEVICE RESET, DID NOT RETURN")
    else:
        verdict = "device stayed up"
    print(f"  {name:<30} {reply}")
    print(f"  {'':<30} -> {verdict}  ({len(after)} collections)\n")

print(f"final: {len(collections())} collections present")
