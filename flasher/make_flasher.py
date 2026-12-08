#!/usr/bin/env python
"""Package firmware images into a single self-contained WebHID flasher page.

  python flasher/make_flasher.py [out.html]
  python flasher/make_flasher.py --split DIR
  python flasher/make_flasher.py --public DIR

Packages the current RPN image and the stock golden image (for restore), trimmed to
firmware_size. By default they are embedded as base64 in one page (flasher/k733-flasher.html).
With --split, DIR gets index.html plus the trimmed images as .bin files, which the page
fetches by relative path (for hosting on any static web server).
With --public, DIR gets index.html and the changelog but NO firmware: the page only flashes a
file the user picks (an image built from their own dump). This is what docs/flasher/ is, as
served by GitHub Pages.
flasher/CHANGELOG.txt is embedded too, or copied into DIR with --split / --public.
"""
import base64
import datetime
import json
import os
import struct
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

IMAGES = [
    ("rpn", "k733_rpn.bin", "RPN Numpad (latest)",
     "Stock firmware + RPN calculator mode, knob menu, 200-level stack."),
    ("stock", "k733_flash.bin", "Stock (restore)",
     "The original factory image, dumped over SWire. Use to undo all patches."),
]


def trimmed(path):
    raw = open(os.path.join(ROOT, path), "rb").read()
    assert raw[8:12] == b"KNLT", f"{path}: no KNLT marker"
    size = struct.unpack_from("<I", raw, 0x18)[0]
    assert size & 0xF == 4 and size <= 0x40000, f"{path}: bad firmware_size {size:#x}"
    crc = struct.unpack_from("<I", raw, size - 4)[0]
    assert crc == (~zlib.crc32(raw[:size - 4])) & 0xFFFFFFFF, f"{path}: trailer CRC mismatch"
    return raw[:size]


def main():
    args = sys.argv[1:]
    split = None
    public = False
    if args[:1] == ["--public"]:
        # No firmware bundled: the page only flashes a file the user picks.
        if len(args) != 2:
            sys.exit("usage: make_flasher.py --public DIR")
        public = True
        args = ["--split", args[1]]
    if args[:1] == ["--split"]:
        if len(args) != 2:
            sys.exit("usage: make_flasher.py --split DIR")
        split = args[1]
        os.makedirs(split, exist_ok=True)
        out = os.path.join(split, "index.html")
    else:
        out = args[0] if args else os.path.join(HERE, "k733-flasher.html")
    try:
        rev = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                                      text=True).strip()
    except Exception:
        rev = "unknown"
    built = f"{datetime.date.today().isoformat()} from {rev}"

    images = []
    for ident, path, name, desc in ([] if public else IMAGES):
        img = trimmed(path)
        entry = {"id": ident, "name": name, "desc": f"{desc} ({path})"}
        if split:
            fname = f"k733_{ident}.bin"
            with open(os.path.join(split, fname), "wb") as f:
                f.write(img)
            entry["url"] = fname
        else:
            entry["b64"] = base64.b64encode(img).decode()
        images.append(entry)
        print(f"{path}: {len(img)} bytes")

    log = open(os.path.join(HERE, "CHANGELOG.txt"), encoding="utf-8").read()
    if split:
        with open(os.path.join(split, "CHANGELOG.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(log)
        changelog = {"url": "CHANGELOG.txt"}
    else:
        changelog = {"text": log}

    def js(v):  # JSON that is safe inside <script>
        return json.dumps(v).replace("</", "<\\/")

    html = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
    html = (html.replace("__BUILT__", built).replace("__IMAGES__", js(images))
                .replace("__CHANGELOG__", js(changelog)))
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print(f"wrote {out} ({len(html) // 1024} KiB)")


main()
