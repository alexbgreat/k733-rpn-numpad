#!/usr/bin/env python3
"""Hunt for the CMD_VERSION reply. Read-only: only opcode 0xFF00 is ever sent
(proven not to reset the device), plus GET_REPORT reads which never write.

For every collection we GET_FEATURE and GET_INPUT across report IDs 1..8 at a
few lengths, both BEFORE and AFTER sending 0xFF00 to the report-5 channel, and
print anything whose payload is non-zero or that CHANGES between before/after.
"""
import struct, time, hid

VID, PID, REPORT_ID, REPORT_LEN = 0x320F, 0x509D, 0x05, 33


def frame(payload, magic=(0x04, 0x52, 0x28, 0x00)):
    n = len(payload)
    r = bytes([REPORT_ID, n + 9, 0x01, n + 7, n + 3, *magic]) + payload
    return r + bytes(REPORT_LEN - len(r))


CMD = frame(struct.pack("<H", 0xFF00))


def col(e):
    return e["path"].split(b"Col")[-1][:2].decode(errors="replace") if b"Col" in e["path"] else "00"


def snapshot(d):
    """Map (kind,rid,len)->bytes for anything that returns non-empty."""
    out = {}
    for rid in range(1, 9):
        for ln in (5, 9, 33, 64):
            for kind, fn in (("feat", d.get_feature_report),
                             ("inp", getattr(d, "get_input_report", None))):
                if fn is None:
                    continue
                try:
                    r = bytes(fn(rid, ln))
                except Exception:
                    continue
                if r and any(r[1:]):
                    out[(kind, rid, ln)] = r
    return out


ents = [e for e in hid.enumerate()
        if e["vendor_id"] == VID and e["product_id"] == PID]

for e in sorted(ents, key=col):
    c = col(e)
    d = hid.device()
    try:
        d.open_path(e["path"])
    except Exception as ex:
        print(f"Col{c}: open failed ({type(ex).__name__})")
        continue
    try:
        before = snapshot(d)
        sent = False
        # send the version command only on the report-5 output channel (Col05)
        if e["usage_page"] == 0x0001 and e["usage"] == 0x00:
            try:
                d.write(CMD); sent = True; time.sleep(0.2)
            except Exception as ex:
                print(f"Col{c}: write failed ({type(ex).__name__})")
        after = snapshot(d)

        keys = set(before) | set(after)
        if not keys and not sent:
            continue
        print(f"Col{c} up=0x{e['usage_page']:04X} u=0x{e['usage']:02X}"
              + ("  [sent 0xFF00 here]" if sent else ""))
        if not keys:
            print("   nothing readable")
        for k in sorted(keys):
            b, a = before.get(k), after.get(k)
            tag = "changed" if b != a else "static"
            show = a or b
            print(f"   {k[0]} rid={k[1]} len={k[2]} ({tag}): "
                  + " ".join(f"{x:02X}" for x in show[:16]))
    finally:
        try: d.close()
        except Exception: pass
