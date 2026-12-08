#!/usr/bin/env python3
"""Flash a K733 firmware image over the stock USB HID OTA protocol.

  python tools/ota_reflash.py <image.bin>        (default: k733_flash.bin)

The image may be a full 512 KiB dump or just the firmware; only
image[0:firmware_size] is sent. Before anything is sent to the device, the image is
checked: KNLT marker, firmware_size rules ((size & 0xF) == 4, <= 0x40000) and the
JAMCRC trailer.

Arm (0xFF01), then every 16-byte chunk in order, following the device's
next-index acks. If any chunk is not acknowledged the upload ABORTS before the
commit, so a corrupt upload is never installed (replug to get the calculator
back). The device itself also checks each chunk's CRC16, reads each chunk back,
and checks the whole-image CRC32 before it will accept the final chunk. Only
then is commit (0xFF02) sent: the device switches to the new image and reboots.

Requires the hidapi package (pip install hidapi).
"""
import struct, sys, time, hid

VID, PID, REPORT_ID, REPORT_LEN = 0x320F, 0x509D, 0x05, 33
CMD_START, CMD_END = 0xFF01, 0xFF02
import sys as _s
IMG = open(_s.argv[1] if len(_s.argv) > 1 else "k733_flash.bin", "rb").read()
SIZE = struct.unpack_from("<I", IMG, 0x18)[0]      # 0x1EB14 stock


def check_image():
    """Refuse anything the device would reject, before the device is touched."""
    import zlib
    if IMG[8:12] != b"KNLT":
        return "no KNLT marker at 0x8: not a K733 firmware image"
    if SIZE & 0xF != 4 or SIZE > 0x40000:
        return f"firmware_size 0x{SIZE:X} fails (size & 0xF) == 4 and <= 0x40000"
    if SIZE > len(IMG):
        return f"firmware_size 0x{SIZE:X} is past the end of the file"
    stored = struct.unpack_from("<I", IMG, SIZE - 4)[0]
    calc = (~zlib.crc32(IMG[:SIZE - 4])) & 0xFFFFFFFF
    if stored != calc:
        return f"trailer CRC 0x{stored:08X} != computed 0x{calc:08X}"
    return None
LAST = SIZE // 16                                   # 7857
NCHUNK = LAST + 1


def crc16_modbus(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def frame(payload):
    n = len(payload)
    r = bytes([REPORT_ID, n + 9, 0x01, n + 7, n + 3, 0x04, 0x52, 0x28, 0x00]) + payload
    return r + bytes(REPORT_LEN - len(r))


def next_index(reply):
    """device acks by returning the next expected chunk index, LE16 at bytes 9-10"""
    if not reply or len(reply) < 11:
        return None
    return reply[9] | (reply[10] << 8)


def present():
    return len([e for e in hid.enumerate()
                if e["vendor_id"] == VID and e["product_id"] == PID])


def main():
    bad = check_image()
    if bad:
        return f"image rejected, nothing sent: {bad}"
    print(f"image {SIZE} bytes, {NCHUNK} chunks (0..{LAST}), image-crc "
          + " ".join(f"{b:02X}" for b in IMG[SIZE-4:SIZE]))
    print(f"collections before: {present()}")

    e = next((x for x in hid.enumerate()
              if x["vendor_id"] == VID and x["product_id"] == PID
              and x["usage_page"] == 0x0001 and x["usage"] == 0x00), None)
    if e is None:
        return "Col05 not found -- replug"
    d = hid.device(); d.open_path(e["path"]); d.set_nonblocking(0)

    try:
        # ARM (the size at bytes 19-22 is ignored by the firmware; it reads chunk 1)
        arm = frame(struct.pack("<H", CMD_START) + bytes(8) + struct.pack("<I", SIZE))
        d.write(arm)
        r = bytes(d.read(64, 1000))
        nx = next_index(r)
        print(f"arm: next_index={nx} (want 0)")
        if nx != 0:
            return f"arm did not ack index 0 (got {nx}); aborting, nothing committed"

        # STREAM
        t0 = time.time()
        i = 0
        while i < NCHUNK:
            seg = IMG[i*16:(i+1)*16]
            seg = seg + b"\xFF" * (16 - len(seg))
            body = struct.pack("<H", i) + seg
            d.write(frame(body + struct.pack("<H", crc16_modbus(body))))
            r = bytes(d.read(64, 1000))
            nx = next_index(r)
            if nx == i + 1:
                i += 1
                if i % 1024 == 0 or i == NCHUNK:
                    print(f"  {i}/{NCHUNK} ({time.time()-t0:.0f}s)")
                continue
            if nx == i:
                # NAK: device wants this index again -> one retry, then abort
                r2 = bytes(d.read(64, 400))
                if next_index(r2) == i + 1:
                    i += 1; continue
                return (f"chunk {i} not acked (device still wants {nx}); "
                        f"ABORTED before commit -- nothing was committed")
            return (f"chunk {i}: unexpected next_index={nx}; "
                    f"ABORTED before commit -- nothing was committed")

        print(f"all {NCHUNK} chunks acked in {time.time()-t0:.0f}s")
        # The final chunk carries the image trailer; the device only acks it if the
        # whole-image CRC32 it accumulated matches (analysis/OTA.md 8.2). Each chunk
        # was also read back from flash after programming.
        print("image CRC32 verified on device (final chunk acked)")

        # COMMIT -- the point of no return
        commit = frame(struct.pack("<H", CMD_END) + struct.pack("<HH", LAST, LAST ^ 0xFFFF))
        print("committing: " + " ".join(f"{b:02X}" for b in commit[:16]))
        d.write(commit)
        try:
            r = bytes(d.read(64, 1500))
            print("commit reply: " + (" ".join(f"{b:02X}" for b in r[:16]) if r else "(none)"))
        except Exception as ex:
            print(f"commit reply: read error ({type(ex).__name__}) -- device may be rebooting")
        return "COMMIT SENT"
    finally:
        try: d.close()
        except Exception: pass


res = main()
time.sleep(2.0)
print(f"\n{res}")
print(f"collections after: {present()}  (replug and check the calculator)")
