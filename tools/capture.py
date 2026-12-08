#!/usr/bin/env python3
"""Capture a chunk-confirmed flash dump from the Pico SWire probe and verify it.

The firmware confirms every 128-byte chunk by requiring two byte-identical
reads before emitting it, so the stream should be trustworthy. This script
still checks it independently, because the strongest available evidence is
external: the flash above the firmware is erased, so every chunk there MUST be
128 x 0xFF. Any deviation is a read error, which gives a direct error-rate
measurement that does not depend on the firmware's own self-assessment.

Usage:  python capture.py [out.bin] [COMnn]
"""
import sys, time, serial, serial.tools.list_ports

OUT  = sys.argv[1] if len(sys.argv) > 1 else "k733_flash.bin"
PORT = sys.argv[2] if len(sys.argv) > 2 else None
C    = 128
CODE = 0x20000      # firmware occupies roughly below this; above should be erased


def open_port(timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        dev = PORT or next((p.device for p in serial.tools.list_ports.comports()
                            if p.vid == 0x2E8A), None)
        if dev:
            try:
                s = serial.Serial(dev, 115200, timeout=3)
                print(f"[capture] opened {dev}", flush=True)
                return s
            except serial.SerialException:
                pass
        time.sleep(0.5)
    sys.exit("[capture] no probe found (USB VID 2E8A)")


def read_line(s):
    buf = bytearray()
    while True:
        b = s.read(1)
        if not b:
            return None
        if b == b"\n":
            return bytes(buf).decode("ascii", "replace").rstrip()
        if b != b"\r":
            buf += b


def verify(d):
    print(f"\n=== verification ===")
    print(f"size                 : {len(d)}")
    ee = d.count(0xEE)
    print(f"0xEE (unconfirmed)   : {ee}  ({100*ee/len(d):.3f}%)")

    FF = b"\xFF" * C
    tot = clean = 0
    for off in range(CODE, len(d), C):
        blk = d[off:off+C]
        if len(blk) < C: break
        tot += 1
        clean += (blk == FF)
    rate = 100 * (tot - clean) / tot if tot else 0
    print(f"erased-region chunks : {clean}/{tot} perfectly 0xFF")
    print(f"=> CHUNK ERROR RATE  : {rate:.3f}%   "
          + ("GOOD" if rate < 0.05 else "STILL CORRUPT"))

    LM = [("KNLT @0x08",         0x08,    b"KNLT"),
          ("7seg font @0x1C78C", 0x1C78C, bytes([0x3F,0x06,0x5B,0x4F,0x66,
                                                 0x6D,0x7D,0x07,0x7F,0x6F])),
          ("HID desc @0x1D204",  0x1D204, bytes([0x05,0x01,0x09,0x06,0xA1,0x01])),
          ("VID 320F @0x1E8C1",  0x1E8C1, bytes([0x0F,0x32]))]
    for lbl, o, p in LM:
        print(f"  {lbl:<22} {'OK' if d[o:o+len(p)] == p else 'BAD'}")
    return rate


def main():
    s = open_port()
    s.write(b"\n")
    print("[capture] waiting for the target -- replug the numpad's USB now", flush=True)

    while True:
        line = read_line(s)
        if line is None:
            continue
        if line:
            print("   " + line, flush=True)
        if line.startswith("DUMP BEGIN"):
            total = int(line.split()[2])
            data, t0, last = bytearray(), time.time(), 0
            while len(data) < total:
                ch = s.read(min(8192, total - len(data)))
                if not ch:
                    print(f"[capture] TIMEOUT at {len(data)}/{total}", flush=True)
                    data += b"\xEE" * (total - len(data))
                    break
                data += ch
                if len(data) - last >= 131072:
                    last = len(data)
                    print(f"    {len(data)}/{total} ({time.time()-t0:.0f}s)", flush=True)
            print(f"[capture] payload in {time.time()-t0:.0f}s", flush=True)
            tail = read_line(s)
            while tail == "":
                tail = read_line(s)
            if tail:
                print("   " + tail, flush=True)
            data = bytes(data)
            open(OUT, "wb").write(data)
            verify(data)
            print(f"\n[capture] wrote {OUT}")
            return


main()
