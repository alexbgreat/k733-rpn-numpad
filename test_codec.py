"""Faithful Python port of swire.c's encoder/decoder, round-tripped against a
simulated slave that runs on its own oscillator.  Validates the cell math, the
10-cell framing, the master-clocked read window and the adaptive threshold."""

CELL, LOW0, LOW1 = 7, 2, 5
CELLS_PER_BYTE = 10
LEAD_CELLS = 2
MASTER_THR = 4


class Wave:
    """units[i] = 1 means the master drives the wire low at unit i."""

    def __init__(self, n=200000):
        self.u = [0] * n

    def put_cell(self, u, one):
        for i in range(LOW1 if one else LOW0):
            self.u[u + i] = 1
        return u + CELL

    def put_byte(self, u, v, cmd):
        u = self.put_cell(u, cmd)
        for i in range(7, -1, -1):
            u = self.put_cell(u, (v >> i) & 1)
        return self.put_cell(u, 0)          # end cell, encoded as a '0'

    def put_header(self, u, addr, rw, addr_bytes):
        u = self.put_byte(u, 0x5A, 1)
        for i in range(addr_bytes - 1, -1, -1):
            u = self.put_byte(u, (addr >> (8 * i)) & 0xFF, 0)
        return self.put_byte(u, rw, 0)


def build_read(addr, n, addr_bytes=3, slack=4, slave_cells=CELLS_PER_BYTE):
    """Returns (wave, total_units, [unit index where each slave byte starts])."""
    w = Wave()
    u = LEAD_CELLS * CELL
    u = w.put_header(u, addr, 0x80, addr_bytes)
    starts = []
    for _ in range(n):
        w.put_cell(u, 0)                   # master clocks cell 0 only
        starts.append(u)
        u += slave_cells * CELL            # slave fills the rest
    u += slack * CELL
    u = w.put_byte(u, 0xFF, 1)
    return w, u, starts


def simulate(w, total, starts, data, s_period, s_low0, s_low1):
    """Line level per unit: high unless master or slave pulls it low.

    The slave re-anchors on the master's cell-0 pulse each byte (that is what
    'the master clocks every response byte' means), then runs free for 9 cells
    at its own rate: 8 data bits MSB-first plus an end cell.
    """
    line = [1 if not w.u[i] else 0 for i in range(total)]
    for b, byte in enumerate(data):
        bits = [(byte >> i) & 1 for i in range(7, -1, -1)] + [0]   # + end cell
        base = starts[b] + CELL            # straight after the master's cell 0
        for k, bit in enumerate(bits):
            lo = s_low1 if bit else s_low0
            for j in range(lo):
                p = base + k * s_period + j
                if p < total:
                    line[p] = 0
    return line


def next_cell(line, end, pos):
    p = pos
    while p < end and line[p]:
        p += 1
    if p >= end:
        return None, None, end
    start, low = p, 0
    while p < end and not line[p]:
        low += 1
        p += 1
    return low, start, p


def decode(line, total, hdr_n, n, slave_cells=CELLS_PER_BYTE):
    pos = 2
    hdr = []
    for _ in range(hdr_n):
        v = 0
        for _ in range(CELLS_PER_BYTE):
            low, _s, pos = next_cell(line, total, pos)
            if low is None:
                return None, None
            v = (v << 1) | (1 if low >= MASTER_THR else 0)
        hdr.append((v >> 1) & 0xFF)

    out = []
    for _ in range(n):
        lows, sts = [], []
        for _ in range(CELLS_PER_BYTE):
            low, s, pos = next_cell(line, total, pos)
            if low is None:
                return hdr, None
            lows.append(low)
            sts.append(s)
        period = min(sts[b] - sts[b - 1] for b in range(2, CELLS_PER_BYTE))
        thr = max(period // 2, 1)
        v = 0
        for low in lows:
            v = (v << 1) | (1 if low >= thr else 0)
        out.append((v >> 1) & 0xFF)
    return hdr, out


ADDR, PAYLOAD = 0x007E, [0x55, 0x62, 0x00, 0xFF, 0xA5, 0x5A, 0x01, 0x80]
HDR3 = [0x5A, 0x00, 0x00, 0x7E, 0x80]

print("master-echo round trip (3-byte address):")
w, total, starts = build_read(ADDR, 1)
line = [1 if not w.u[i] else 0 for i in range(total)]
hdr, _ = decode(line, total, 5, 0)
print(f"  decoded header {[hex(x) for x in hdr]}  expect {[hex(x) for x in HDR3]}"
      f"  -> {'PASS' if hdr == HDR3 else 'FAIL'}")

print("\nmaster-echo round trip (2-byte address, TLSR826x):")
w2, t2, _ = build_read(ADDR, 1, addr_bytes=2)
l2 = [1 if not w2.u[i] else 0 for i in range(t2)]
h2, _ = decode(l2, t2, 4, 0)
exp2 = [0x5A, 0x00, 0x7E, 0x80]
print(f"  decoded header {[hex(x) for x in h2]}  expect {[hex(x) for x in exp2]}"
      f"  -> {'PASS' if h2 == exp2 else 'FAIL'}")

print("\nslave reply, sweeping the slave's cell period (stride = 10 cells):")
for per, lo0, lo1 in [(7, 2, 5), (8, 2, 6), (9, 3, 6), (10, 3, 8), (11, 3, 8)]:
    w, total, starts = build_read(ADDR, len(PAYLOAD))
    line = simulate(w, total, starts, PAYLOAD, per, lo0, lo1)
    hdr, out = decode(line, total, 5, len(PAYLOAD))
    ok = (hdr == HDR3) and (out == PAYLOAD)
    got = "none" if out is None else " ".join(f"{x:02X}" for x in out)
    print(f"  slave period {per:2d} (low0={lo0}, low1={lo1}): "
          f"{'PASS' if ok else 'FAIL'}   got {got}")

print("\nsame, but widening the master's per-byte stride to 12 cells:")
for per, lo0, lo1 in [(8, 2, 6), (9, 3, 6), (10, 3, 8), (11, 3, 8)]:
    w, total, starts = build_read(ADDR, len(PAYLOAD), slave_cells=12)
    line = simulate(w, total, starts, PAYLOAD, per, lo0, lo1)
    hdr, out = decode(line, total, 5, len(PAYLOAD))
    ok = (hdr == HDR3) and (out == PAYLOAD)
    got = "none" if out is None else " ".join(f"{x:02X}" for x in out)
    print(f"  slave period {per:2d}: {'PASS' if ok else 'FAIL'}   got {got}")
