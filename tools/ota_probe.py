#!/usr/bin/env python3
"""READ-ONLY probe: does the K733's stock firmware speak Telink's HID OTA?

Sends only CMD_VERSION (0xFF00), a firmware-version query. Nothing is erased,
written or confirmed. The destructive opcodes (START 0xFF01, END 0xFF02,
CONFIRM 0xFF03, UNLOCK 0xFF05) are deliberately NOT implemented here.

Frame layout is Telink's, as documented by goyamamoto/zmk-tc32's telink_ota.py:
    [report id 5][n+9][0x01][n+7][n+3][0x04 0x52 0x28 0x00][payload...]
padded to 33 bytes. Payload for a command is the little-endian opcode.
"""
import sys, struct, hid

VID, PID    = 0x320F, 0x509D
REPORT_ID   = 0x05
REPORT_LEN  = 33
CMD_VERSION = 0xFF00
STATUS = {0:"ok",1:"chunk index",2:"chunk CRC-16",3:"flash verify",4:"end command"}


def frame(payload):
    n = len(payload)
    r = bytes([REPORT_ID, n + 9, 0x01, n + 7, n + 3, 0x04, 0x52, 0x28, 0x00]) + payload
    return r + bytes(REPORT_LEN - len(r))


def probe(entry):
    path = entry["path"]
    d = hid.device()
    try:
        d.open_path(path)
    except Exception as e:
        return f"open failed: {type(e).__name__}: {e}"
    try:
        d.set_nonblocking(0)
        pkt = frame(struct.pack("<H", CMD_VERSION))
        try:
            wrote = d.write(pkt)
        except Exception as e:
            return f"write failed: {type(e).__name__}: {e}"
        try:
            rep = d.read(64, 1500)
        except Exception as e:
            return (f"wrote {wrote} bytes, read error "
                    f"({type(e).__name__}: {e}) -- OS likely owns this collection")
        if not rep:
            return f"wrote {wrote} bytes, NO RESPONSE (1.5s)"
        hexs = " ".join(f"{b:02X}" for b in rep[:24])
        note = ""
        if rep[0] == REPORT_ID:
            note = "  <<< report 5 reply"
            if len(rep) > 29:
                note += f", byte29={rep[29]} ({STATUS.get(rep[29],'?')})"
        return f"wrote {wrote}, reply {len(rep)}B: {hexs}{note}"
    finally:
        d.close()


def main():
    all_hid = hid.enumerate()
    mine = [e for e in all_hid if e["vendor_id"] == VID and e["product_id"] == PID]
    if not mine:
        others = sorted({(e["vendor_id"], e["product_id"]) for e in all_hid
                         if e["vendor_id"] == VID})
        print(f"No {VID:04x}:{PID:04x} device present.")
        if others:
            print("  other 0x320F devices seen: "
                  + ", ".join(f"{v:04x}:{p:04x}" for v, p in others))
        print(f"  ({len(all_hid)} HID devices visible in total)")
        return 1

    print(f"Found {len(mine)} HID interface(s) for {VID:04x}:{PID:04x}\n")
    for e in mine:
        print(f"  usage_page=0x{e['usage_page']:04X} usage=0x{e['usage']:02X} "
              f"iface={e['interface_number']} "
              f"product={e.get('product_string')!r}")
        print(f"    path={e['path'].decode(errors='replace')[:78]}")
        print(f"    -> {probe(e)}\n")
    return 0


sys.exit(main())
