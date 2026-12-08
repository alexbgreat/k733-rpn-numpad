#!/usr/bin/env python3
"""Capture N confirmed passes in one session and compare every pass byte for byte.

Each pass is independently chunk-confirmed by the firmware, but confirmation
only proves two reads agreed -- it cannot rule out a fault that reproduces.
Comparing whole passes does: a byte that is identical across five passes taken
minutes apart, plus a sixth from a SEPARATE session (different activation,
different power-up), is as well established as this setup can make it.

Reference pass (prior session) is read from k733_flash.bin if present.
Usage:  python capture5.py [COMnn]
"""
import sys, os, time, serial, serial.tools.list_ports

PORT = sys.argv[1] if len(sys.argv) > 1 else None
C    = 128
REF  = "k733_flash.bin"          # from the earlier, separate session


def open_port(timeout=240):
    deadline = time.time() + timeout
    while time.time() < deadline:
        dev = PORT or next((p.device for p in serial.tools.list_ports.comports()
                            if p.vid == 0x2E8A), None)
        if dev:
            try:
                s = serial.Serial(dev, 115200, timeout=5)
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


def main():
    s = open_port()
    s.write(b"\n")
    print("[capture] waiting for the target -- replug the numpad's USB now", flush=True)

    passes, want = [], 5
    while len(passes) < want:
        line = read_line(s)
        if line is None:
            continue
        if line:
            print("   " + line, flush=True)
        if line.startswith("DUMP BEGIN"):
            total = int(line.split()[2])
            data, t0 = bytearray(), time.time()
            while len(data) < total:
                ch = s.read(min(8192, total - len(data)))
                if not ch:
                    print(f"[capture] TIMEOUT at {len(data)}/{total}", flush=True)
                    data += b"\xEE" * (total - len(data))
                    break
                data += ch
            passes.append(bytes(data))
            fn = f"dump{len(passes)}.bin"
            open(fn, "wb").write(passes[-1])
            print(f"[capture] pass {len(passes)}/{want} -> {fn} "
                  f"({time.time()-t0:.0f}s)", flush=True)

    names = [f"dump{i+1}.bin" for i in range(len(passes))]
    if os.path.exists(REF):
        passes.append(open(REF, "rb").read())
        names.append(REF + " (prior session)")

    n = min(len(p) for p in passes)
    print(f"\n=== comparing {len(passes)} images, {n} bytes each ===")

    base = passes[0]
    allsame = True
    for i in range(1, len(passes)):
        d = [k for k in range(n) if passes[i][k] != base[k]]
        tag = "IDENTICAL" if not d else f"{len(d)} bytes differ"
        print(f"  {names[0]:<28} vs {names[i]:<28} {tag}")
        if d:
            allsame = False
            chunks = sorted({k // C for k in d})
            print(f"      {len(chunks)} chunk(s): "
                  + ", ".join(f"0x{c*C:05X}" for c in chunks[:12]))

    # Per-byte unanimity across every image.
    disagree = [k for k in range(n)
                if any(p[k] != base[k] for p in passes[1:])]
    print(f"\n  bytes NOT unanimous across all {len(passes)} images: {len(disagree)}")
    if disagree:
        chunks = sorted({k // C for k in disagree})
        print("  affected chunks: " + ", ".join(f"0x{c*C:05X}" for c in chunks[:20]))
        # Majority vote to produce the best image we can.
        import collections
        out = bytearray(base[:n])
        for k in disagree:
            out[k] = collections.Counter(p[k] for p in passes).most_common(1)[0][0]
        open("k733_flash_voted.bin", "wb").write(out)
        print("  wrote k733_flash_voted.bin (per-byte majority)")
    else:
        print("  => every byte agrees across all images, including the prior")
        print("     session. The dump is byte-for-byte reproducible.")
    return 0 if allsame else 1


sys.exit(main())
