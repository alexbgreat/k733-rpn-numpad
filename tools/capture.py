#!/usr/bin/env python3
"""Capture a chunk-confirmed flash dump from the Pico SWire probe and verify it.

The probe confirms every 128-byte chunk by requiring two byte-identical reads
before sending it. This script still checks the result independently: the
firmware must match the CRC stored in its own trailer, and the space between the
firmware and 0x40000 must be erased (all 0xFF). Flash from 0x40000 up holds
per-unit data (settings, keymap, MAC, pairing keys), so it is not judged here.
Run tools/check_dump.py afterwards for the full check.

Usage:  python capture.py [out.bin] [COMnn]
"""
import sys, time, serial, serial.tools.list_ports

OUT  = sys.argv[1] if len(sys.argv) > 1 else "k733_flash.bin"
PORT = sys.argv[2] if len(sys.argv) > 2 else None
C    = 128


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
    """Independent checks on the dump. Only regions that are the same on every K733 are judged:
    the firmware (CRC) and the blank space after it. 0x40000 and up holds per-unit data
    (settings, keymap, MAC, pairing keys), so it is never expected to be blank."""
    import struct, zlib
    print()
    print("=== verification ===")
    print(f"size                 : {len(d)}")
    ok = True

    size = struct.unpack_from("<I", d, 0x18)[0] if len(d) >= 0x1C else 0
    if d[8:12] == b"KNLT" and (size & 0xF) == 4 and size <= len(d):
        stored = struct.unpack_from("<I", d, size - 4)[0]
        calc = (~zlib.crc32(d[:size - 4])) & 0xFFFFFFFF
        good = stored == calc
        print(f"firmware CRC         : 0x{calc:08X} over 0x{size:X} bytes  "
              + ("OK" if good else f"BAD (image says 0x{stored:08X})"))
        ok &= good
    else:
        print("firmware header      : BAD (no KNLT marker or invalid size)")
        ok = False
        size = 0

    # From the end of the firmware up to 0x40000 must be erased (0xFF).
    lo = (max(size, 0x1EB14) + C - 1) // C * C
    tot = clean = 0
    for off in range(lo, min(0x40000, len(d)), C):
        tot += 1
        clean += (d[off:off + C] == bytes([0xFF]) * C)
    rate = 100 * (tot - clean) / tot if tot else 0
    print(f"blank-region chunks  : {clean}/{tot} perfectly 0xFF (0x{lo:X}-0x3FFFF)")
    ok &= rate == 0
    print("=> " + ("GOOD: firmware intact. Run tools/check_dump.py for the full check."
                   if ok else "CORRUPT: check ground and the SWS connection, then dump again."))
    return 0 if ok else 100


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
