#!/usr/bin/env python
"""Build a patched K733 firmware image.

  python patches/build.py [patch] [base.bin] [out.bin]

patch selects the click handler: census (default), ramtest, stacktest, rpn. Output defaults
to k733_<patch>.bin. base defaults to k733_rpnname.bin if it exists, else k733_flash.bin.

base may be your raw stock dump (k733_flash.bin, 512 KiB from tools/capture.py). Its
firmware must be the known stock build (trailer CRC 0x8BFAD43F), or the build stops. The
USB product string is then renamed "USB Numpad" -> "RPN Numpad" first, which gives exactly
k733_rpnname.bin (CRC 0xCBC81E8C), the image proven on hardware. A base that already has
the rename is used as is.

Compiles patches/*.c + stub.S as Thumb-1 (ARMv4T; TC32 is Thumb-1 with the top
5 bits of each halfword permuted), links into free flash at 0x1EB20, converts
code halfwords (and only those -- ELF $t mapping ranges) to TC32, installs the
hooks, grows firmware_size, recomputes the JAMCRC trailer, then verifies the
image diff touches only the intended ranges.
"""
import os
import struct
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "analysis"))
from tc32dis import to_tc32, to_thumb  # noqa: E402

TC = os.path.expanduser("~/.platformio/packages/toolchain-rp2040-earlephilhower/bin/arm-none-eabi-")
OUT = os.path.join(HERE, "build")

STOCK_SIZE = 0x1EB14
CODE_BASE = 0x1EB20

# Known images: trailer CRC (JAMCRC over [0, STOCK_SIZE-4)) of the stock firmware, and of
# the stock firmware with the product string renamed. Both are proven on hardware.
STOCK_CRC = 0x8BFAD43F
RPNNAME_CRC = 0xCBC81E8C
# The two UTF-16 copies of the product string "USB Numpad"; "USB" becomes "RPN".
PRODUCT_STRINGS = (0x1EA32, 0x1EA66)
CODE_LIMIT = 0x1FF00
SIZE_FIELD = 0x18

# Jump-table hooks: (table address, expected stock value, symbol to install)
HOOKS = [
    (0x1DB04 + 4 * (0x4A - 0x42), 0x0000FD66, "stub_knob_click"),  # knob click
]

# Extra jump-table hooks, only for patches that list them.
NUMLOCK_HOOK = [(0x1DB04 + 4 * (0x49 - 0x42), 0x0000FDAA, "stub_numlock")]  # no Num Lock in CAL mode

# Call hooks: (address, expected stock 4 bytes, symbol). The 4 bytes are replaced
# with a TC32 `bl symbol`. Only installed for patches that list them.
TURN_HOOKS = [
    (0xC41C, bytes.fromhex("310a104f"), "stub_turn_cw"),   # ldr r2,=0x845DE8; ldrb r0,[r2,#0x1C] (Vol+)
    (0xC464, bytes.fromhex("1f0a104f"), "stub_turn_ccw"),  # same pair, Vol- direction
]

# display_refresh's final `bl 0x90CC` (send wire buffer) -> overlay-aware send.
DISP_HOOK = [(0x9754, bytes.fromhex("ff97ba9c"), "rpn_disp_send")]

# Main loop's three `bl 0xE11C` (calc_task) -> RPN engine (falls back to stock),
# and display_refresh's `bl 0x9680` pre-pass -> blink tick + stock pre-pass.
RPN_HOOKS = [
    (0x196E, bytes.fromhex("0c90d59b"), "rpn_calc_task"),
    (0x197C, bytes.fromhex("0c90ce9b"), "rpn_calc_task"),
    (0x1982, bytes.fromhex("0c90cb9b"), "rpn_calc_task"),
    (0x96E6, bytes.fromhex("ff97cb9f"), "rpn_refresh_pre"),
    # The "00" key's two `bl 0xF658` (calc_on_key(0x62)) -> swap X/Y in RPN mode.
    (0x10404, bytes.fromhex("ff972899"), "rpn_key00_first"),
    (0x1040A, bytes.fromhex("ff972599"), "rpn_key00_second"),
]


# Byte patches: (address, expected stock bytes, new bytes). Only for patches that list them.
# PC mode "00" key -> a single comma. Its special-key handler 0xFDB4 arms a press/release counter
# at 0x8467C8 that the main loop (0x1207A) runs down, sending usage 0x62 (KP 0) on each step.
COMMA_00 = [
    (0xFDBE, bytes.fromhex("04a2"), bytes.fromhex("02a2")),   # movs r2,#4 -> #2: one press + release
    (0x12092, bytes.fromhex("62a1"), bytes.fromhex("36a1")),  # movs r1,#0x62 (KP 0) -> #0x36 (",")
]


def tc32_bl(src, dst):
    """TC32 encoding of `bl dst` placed at src (Thumb BL pair, halfwords permuted)."""
    off = dst - (src + 4)
    assert -(1 << 22) <= off < (1 << 22) and off % 2 == 0
    hi = 0xF000 | ((off >> 12) & 0x7FF)
    lo = 0xF800 | ((off >> 1) & 0x7FF)
    return struct.pack("<HH", to_tc32(hi), to_tc32(lo))

CFLAGS = ["-march=armv4t", "-mthumb", "-mno-thumb-interwork", "-Os",
          "-ffreestanding", "-fno-builtin", "-fno-pic", "-fno-common",
          "-fno-tree-loop-distribute-patterns", "-fno-jump-tables",
          "-ffunction-sections", "-Wall", "-Wextra", "-Werror"]


def run(args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode:
        sys.exit("FAILED: %s\n%s%s" % (" ".join(args), r.stdout, r.stderr))
    return r.stdout


# name: (sources, call hooks[, extra jump-table hooks[, byte patches]])
PATCHES = {
    "census": (["stub.S", "census.c"], []),
    "ramtest": (["stub.S", "disp.c", "ramtest.c"], []),  # crashed: 0x845500.. is the I-cache
    "stacktest": (["stub.S", "disp.c", "stacktest.c"], []),
    # "menu" (step 3) grew into "rpn"; k733_menu.bin is the last menu-only image.
    "rpn": (["stub.S", "turn.S", "keys.S", "calc.S", "overlay.c", "rpn.c", "menu.c", "nv.c"],
            TURN_HOOKS + DISP_HOOK + RPN_HOOKS, NUMLOCK_HOOK, COMMA_00),
}


def build_elf(sources):
    os.makedirs(OUT, exist_ok=True)
    objs = []
    for f in sources:
        o = os.path.join(OUT, f + ".o")
        run([TC + "gcc"] + CFLAGS + ["-c", os.path.join(HERE, f), "-o", o])
        objs.append(o)
    elf = os.path.join(OUT, "patch.elf")
    run([TC + "gcc"] + CFLAGS + ["-nostdlib", "-T", os.path.join(HERE, "link.ld"),
                                 "-Wl,-Map=" + os.path.join(OUT, "patch.map"), "-o", elf] + objs)  # no -lgcc: a stray libcall must fail the link
    return elf


def section(elf, name):
    """(addr, size) of a section."""
    for line in run([TC + "objdump", "-h", elf]).splitlines():
        p = line.split()
        if len(p) > 3 and p[1] == name:
            return int(p[3], 16), int(p[2], 16)
    return None, 0


def symbols(elf):
    syms, maps = {}, []
    for line in run([TC + "nm", "-n", "--special-syms", elf]).splitlines():
        p = line.split()
        if len(p) != 3:
            continue
        addr, name = int(p[0], 16), p[2]
        if name in ("$t", "$d", "$a") or name.startswith(("$t.", "$d.", "$a.")):
            maps.append((addr, name[:2]))
        else:
            syms[name] = addr
    return syms, maps


def stock_crc(img):
    """Trailer CRC of the stock-sized firmware, after checking it is valid."""
    stored = struct.unpack_from("<I", img, STOCK_SIZE - 4)[0]
    calc = (~zlib.crc32(bytes(img[:STOCK_SIZE - 4]))) & 0xFFFFFFFF
    assert stored == calc, "base image trailer CRC is wrong (0x%08X stored, 0x%08X computed)" % (stored, calc)
    return calc


def rpnname_base(img, path):
    """Return the base as k733_rpnname.bin: stock firmware with the product string renamed.

    Accepts a raw stock dump (renames it) or an already renamed image (unchanged). Anything
    else is refused: the hook addresses are only known for this exact firmware build."""
    assert len(img) >= STOCK_SIZE and img[8:12] == b"KNLT", "%s is not a K733 flash image" % path
    assert struct.unpack_from("<I", img, SIZE_FIELD)[0] == STOCK_SIZE,         "%s: firmware_size is not the stock 0x%X (already patched?)" % (path, STOCK_SIZE)
    crc = stock_crc(img)
    if crc == RPNNAME_CRC:
        print("base: %s (already renamed to RPN Numpad)" % path)
        return img
    assert crc == STOCK_CRC, ("%s: firmware CRC 0x%08X is not the known stock build 0x%08X; "
                              "the patch addresses would not match" % (path, crc, STOCK_CRC))
    for off in PRODUCT_STRINGS:
        assert bytes(img[off:off + 6]) == "USB".encode("utf-16-le"), "product string not at 0x%X" % off
        img[off:off + 6] = "RPN".encode("utf-16-le")
    struct.pack_into("<I", img, STOCK_SIZE - 4, (~zlib.crc32(bytes(img[:STOCK_SIZE - 4]))) & 0xFFFFFFFF)
    assert stock_crc(img) == RPNNAME_CRC
    print("base: %s (stock; renamed USB Numpad -> RPN Numpad, CRC 0x%08X)" % (path, RPNNAME_CRC))
    return img


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "census"
    if name not in PATCHES:
        sys.exit("unknown patch %r; choose from %s" % (name, ", ".join(PATCHES)))
    if len(sys.argv) > 2:
        base = sys.argv[2]
    else:
        base = os.path.join(ROOT, "k733_rpnname.bin")
        if not os.path.exists(base):
            base = os.path.join(ROOT, "k733_flash.bin")
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(ROOT, "k733_%s.bin" % name)
    img = rpnname_base(bytearray(open(base, "rb").read()), base)
    golden = bytes(img)
    assert struct.unpack_from("<I", img, SIZE_FIELD)[0] == STOCK_SIZE, "base image size field changed"

    sources, calls, *extra = PATCHES[name]
    tables = HOOKS + (extra[0] if extra else [])
    bytepatches = extra[1] if len(extra) > 1 else []
    elf = build_elf(sources)
    for s in (".data", ".bss"):
        assert section(elf, s)[1] == 0, "%s is non-empty: patches may not own RAM" % s
    taddr, tsize = section(elf, ".text")
    assert taddr == CODE_BASE and CODE_BASE + tsize <= CODE_LIMIT
    binf = os.path.join(OUT, "patch.bin")
    run([TC + "objcopy", "-O", "binary", "-j", ".text", elf, binf])
    thumb = open(binf, "rb").read()
    assert len(thumb) == tsize

    syms, maps = symbols(elf)
    assert all(m != "$a" for _, m in maps), "ARM-mode code present"
    # Mark code halfwords from the $t/$d mapping ranges.
    maps = sorted((a, m) for a, m in maps if CODE_BASE <= a < CODE_BASE + tsize)
    is_code = bytearray(tsize)
    for i, (a, m) in enumerate(maps):
        end = maps[i + 1][0] if i + 1 < len(maps) else CODE_BASE + tsize
        if m == "$t":
            for k in range(a - CODE_BASE, end - CODE_BASE):
                is_code[k] = 1

    tc = bytearray(thumb)
    ncode = 0
    for off in range(0, tsize - 1, 2):
        if is_code[off]:
            hw = struct.unpack_from("<H", thumb, off)[0]
            t = to_tc32(hw)
            assert to_thumb(t) == hw
            struct.pack_into("<H", tc, off, t)
            ncode += 1

    # Free space must be erased before we claim it.
    end = CODE_BASE + tsize
    new_size = ((end + 15) & ~15) + 4
    assert all(b == 0xFF for b in golden[STOCK_SIZE:new_size]), "target flash not free"
    img[STOCK_SIZE:new_size] = b"\xFF" * (new_size - STOCK_SIZE)
    img[CODE_BASE:end] = tc

    for addr, stock, sym in tables:
        cur = struct.unpack_from("<I", img, addr)[0]
        assert cur == stock, "hook slot 0x%X holds 0x%X, expected 0x%X" % (addr, cur, stock)
        target = syms[sym] & ~1
        assert target & 1 == 0 and CODE_BASE <= target < end
        struct.pack_into("<I", img, addr, target)

    for addr, stock, sym in calls:
        assert bytes(img[addr:addr + 4]) == stock, "call hook 0x%X: unexpected bytes %s" % (addr, img[addr:addr + 4].hex())
        assert tc32_bl(0xC33A, 0x1A850) == bytes.fromhex("0e90899a")  # encoder self-check vs a stock BL
        target = syms[sym] & ~1
        assert CODE_BASE <= target < end
        img[addr:addr + 4] = tc32_bl(addr, target)

    for addr, stock, new in bytepatches:
        assert bytes(img[addr:addr + len(stock)]) == stock, "byte patch 0x%X: unexpected bytes %s" % (addr, img[addr:addr + len(stock)].hex())
        assert len(new) == len(stock)
        img[addr:addr + len(new)] = new

    struct.pack_into("<I", img, SIZE_FIELD, new_size)
    crc = (~zlib.crc32(bytes(img[:new_size - 4]))) & 0xFFFFFFFF
    struct.pack_into("<I", img, new_size - 4, crc)
    assert (new_size & 0xF) == 4 and new_size <= 0x40000

    # Verify: every changed byte is in an allowed range.
    allowed = [(SIZE_FIELD, SIZE_FIELD + 4), (STOCK_SIZE - 4, new_size)]
    allowed += [(a, a + 4) for a, _, _ in tables]
    allowed += [(a, a + 4) for a, _, _ in calls]
    allowed += [(a, a + len(n)) for a, _, n in bytepatches]
    for i in range(len(img)):
        if img[i] != golden[i]:
            assert any(lo <= i < hi for lo, hi in allowed), "unexpected change at 0x%X" % i
    # Verify: decoding the installed code gives back exactly what the linker produced.
    back = bytearray(img[CODE_BASE:end])
    for off in range(0, tsize - 1, 2):
        if is_code[off]:
            struct.pack_into("<H", back, off, to_thumb(struct.unpack_from("<H", back, off)[0]))
    assert bytes(back) == thumb

    open(out, "wb").write(img)
    with open(os.path.join(OUT, "patch.lst"), "w") as f:
        f.write(run([TC + "objdump", "-d", "--no-show-raw-insn", elf]))
    print("code 0x%X..0x%X (%d B, %d code halfwords); size 0x%X -> 0x%X; crc %08X"
          % (CODE_BASE, end, tsize, ncode, STOCK_SIZE, new_size, crc))
    for addr, _, sym in tables + calls:
        print("hook 0x%X -> %s @ 0x%X" % (addr, sym, syms[sym] & ~1))
    print("wrote", out)


if __name__ == "__main__":
    main()
