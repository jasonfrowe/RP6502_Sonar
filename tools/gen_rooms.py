#!/usr/bin/env python3
"""Build RP6502 room binary assets and navigation tables from caves/rooms.txt.

Outputs:
  data/rooms.bin        202 rooms x 460 bytes (tile codes at level 0) for ROM:rooms.bin
  data/room_solid.bin   202 rooms x 58 bytes (1-bit solidity bitmask) for XRAM_ROOM_SOLID
  src/gen/world_data.h  world dimensions, constants, extern table declarations
  src/gen/world_data.c  room lookup, prize/pocket places, packed hunter nav waypoints
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
ROOMS_TXT = ROOT / "caves" / "rooms.txt"
DATA_DIR = ROOT / "data"
GEN_DIR = ROOT / "src" / "gen"

RW, RH = 20, 23
RC, RR = 20, 10
SW, SH = 40, 23
N, E, S, W = 1, 2, 4, 8
NPRIZES = 40
BLOCK_C, BLOCK_R = 4, 2
NBLOCKS = (RC // BLOCK_C) * (RR // BLOCK_R)
LOOP_P = 64
DEAD_P = 230
WARMUP = 32

PRIZE, SURFACE, SOLID, POCKET = 80, 87, 88, 92
T_, R_, B_, L_ = 1, 2, 4, 8
MOUTH = {N: (9, 0), E: (RW - 1, 11), S: (9, RH - 1), W: (0, 11)}
LOOKOUTS = 3
COVER = 1.0


def load_rooms(path: Path):
    out = []
    lines = [l for l in path.read_text().splitlines() if not l.startswith(";")]
    i = 0
    while i < len(lines):
        toks = lines[i].split(";")[0].split()
        if toks and toks[0] == "room":
            rows = lines[i + 1:i + 1 + RH]
            if len(rows) != RH or any(len(r) != RW for r in rows):
                sys.exit(f"rooms.txt: room {len(out)} is not {RW}x{RH}")
            out.append((int(toks[1]), len(toks) > 2 and toks[2] == "entrance", rows))
            i += 1 + RH
        else:
            i += 1
    return out


def places(rows):
    p = a = s = None
    for y, r in enumerate(rows):
        for x, c in enumerate(r):
            if c == "p":
                p = (x, y)
            elif c == "a" and a is None:
                a = (x + 1, y)
            elif c == "S":
                s = (x, y)
    return p, a, s


def build_tables(lib):
    first, count, ent = [0] * 16, [0] * 16, [0] * 8
    for i, (mask, entrance, _) in enumerate(lib):
        if entrance:
            if not ent[mask >> 1]:
                ent[mask >> 1] = i
        else:
            if not count[mask]:
                first[mask] = i
            count[mask] += 1
    return first, count, ent


def room_codes(rows):
    def wet(x, y):
        return rows[min(max(y, 0), RH - 1)][min(max(x, 0), RW - 1)] in ".~PSApa"

    out = []
    for y, r in enumerate(rows):
        o = []
        for x, c in enumerate(r):
            if c == "P":
                o.append(PRIZE)
            elif c == "~":
                o.append(SURFACE)
            elif c == "A":
                o.append(POCKET)
            elif c == " ":
                o.append(SOLID)
            elif c == "#":
                sides = (
                    (T_ if wet(x, y - 1) else 0)
                    | (R_ if wet(x + 1, y) else 0)
                    | (B_ if wet(x, y + 1) else 0)
                    | (L_ if wet(x - 1, y) else 0)
                )
                if sides:
                    o.append(sides * 4)
                else:
                    corner = next(
                        (
                            sh
                            for sh, (dx, dy) in zip((16, 17, 18, 19), ((1, -1), (1, 1), (-1, 1), (-1, -1)))
                            if wet(x + dx, y + dy)
                        ),
                        None,
                    )
                    o.append(corner * 4 if corner else SOLID)
            else:
                o.append(0)
        out.append(o)
    return out


def walkable(rows, x, y):
    return 0 <= x < RW and 0 <= y < RH and rows[y][x] in ".~paS"


def nav_step(free, p, t):
    (px, py), (tx, ty) = p, t
    dx, dy = tx - px, ty - py
    sx = (dx > 0) - (dx < 0)
    sy = (dy > 0) - (dy < 0)
    if abs(dx) >= abs(dy):
        first, second = (px + sx, py), ((px, py + sy) if dy else None)
    else:
        first, second = (px, py + sy), ((px + sx, py) if dx else None)
    if free(*first):
        return first
    if second and free(*second):
        return second
    return None


def reaches(free, a, b, limit=200):
    p = a
    for _ in range(limit):
        if p == b:
            return True
        p = nav_step(free, p, b)
        if p is None:
            return False
    return p == b


def nav_bfs(rows, src):
    d, prev, q = {src: 0}, {src: None}, deque([src])
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nb = (x + dx, y + dy)
            if nb not in d and walkable(rows, *nb):
                d[nb] = d[(x, y)] + 1
                prev[nb] = (x, y)
                q.append(nb)
    return d, prev


def pull(free, cells):
    pts, i = [], 0
    while i < len(cells) - 1:
        j = len(cells) - 1
        while j > i + 1 and not (reaches(free, cells[i], cells[j]) and reaches(free, cells[j], cells[i])):
            j -= 1
        pts.append(cells[j])
        i = j
    return pts


def leg_cells(free, seq):
    out = set(seq)
    for a, c in zip(seq, seq[1:]):
        for s_, t in ((a, c), (c, a)):
            p = s_
            while p != t:
                p = nav_step(free, p, t)
                out.add(p)
    return out


def seen_from(free, cells, water, reach=40):
    out = set()
    for c in water:
        for n in cells:
            if abs(c[0] - n[0]) + abs(c[1] - n[1]) <= reach and reaches(free, n, c, reach + 2):
                out.add(c)
                break
    return out


def compute_nav(rows, mask):
    free = lambda x, y: walkable(rows, x, y)
    d0, _ = nav_bfs(rows, MOUTH[next(b for b in (N, E, S, W) if mask & b)])
    water = sorted(d0)
    ecc = {}
    for c in water:
        d, _ = nav_bfs(rows, c)
        ecc[c] = max(d.values())
    hub = min(water, key=lambda c: (ecc[c], c))
    _, prev = nav_bfs(rows, hub)

    def cells_to_hub(c):
        out = []
        while c is not None:
            out.append(c)
            c = prev[c]
        return out

    paths = {}
    net = {hub}
    for b in (N, E, S, W):
        if mask & b:
            cells = cells_to_hub(MOUTH[b])
            paths[b] = pull(free, cells)
            net |= leg_cells(free, [MOUTH[b]] + paths[b])
    seen = seen_from(free, net, water)
    looks = []
    while len(looks) < LOOKOUTS and len(seen) < COVER * len(water):
        best = None
        for c in water:
            if c in seen:
                continue
            pts = [c] + pull(free, cells_to_hub(c))
            gain = seen_from(free, leg_cells(free, pts), [w for w in water if w not in seen])
            if best is None or len(gain) > len(best[1]):
                best = (pts, gain)
        if not best or not best[1]:
            break
        looks.append(best[0])
        seen |= best[1]
    return hub, paths, looks, len(seen) / len(water)


def format_u8_array(name, vals, cols=16):
    lines = [f"const uint8_t {name}[{len(vals)}] = {{"]
    for i in range(0, len(vals), cols):
        chunk = ", ".join(f"{v:3d}" for v in vals[i:i + cols])
        lines.append(f"    {chunk},")
    lines.append("};")
    return "\n".join(lines)


def format_u16_array(name, vals, cols=12):
    lines = [f"const uint16_t {name}[{len(vals)}] = {{"]
    for i in range(0, len(vals), cols):
        chunk = ", ".join(f"{v:5d}" for v in vals[i:i + cols])
        lines.append(f"    {chunk},")
    lines.append("};")
    return "\n".join(lines)


def main():
    lib = load_rooms(ROOMS_TXT)
    assert len(lib) <= 255
    first, count, ent = build_tables(lib)
    for m in range(1, 16):
        assert count[m] > 0, f"missing room for mask {m}"
    for m in range(1, 8):
        assert any(e and (mask >> 1) == m for mask, e, _ in lib), f"missing entrance {m << 1}"

    starts = set()
    rooms_bin = bytearray()
    solid_bin = bytearray()
    prize_x, prize_y, air_x, air_y = [], [], [], []
    nav_off = []
    nav_blob = []
    cover = []

    solid_bytes = (RW * RH + 7) // 8  # 58 bytes per room

    for i, (mask, entrance, rows) in enumerate(lib):
        p, a, s = places(rows)
        assert p and a, f"room {i} missing p or a"
        if entrance:
            assert s, f"entrance {i} missing S"
            starts.add(s)

        code = room_codes(rows)
        flat = [c for row in code for c in row]
        assert len(flat) == RW * RH
        rooms_bin.extend(flat)

        bits = bytearray(solid_bytes)
        for idx, c in enumerate(flat):
            if c != 0 and c != SURFACE:
                bits[idx >> 3] |= 1 << (idx & 7)
        solid_bin.extend(bits)

        prize_x.append(p[0])
        prize_y.append(p[1])
        air_x.append(a[0])
        air_y.append(a[1])

        hub, paths, looks, seen_ratio = compute_nav(rows, mask)
        cover.append(seen_ratio)
        nav_off.append(len(nav_blob))
        nav_blob.extend([hub[0], hub[1]])
        for d in (N, E, S, W):
            if mask & d:
                nav_blob.append(len(paths[d]))
                for pt in paths[d]:
                    nav_blob.extend([pt[0], pt[1]])
        nav_blob.append(len(looks))
        for lk in looks:
            nav_blob.append(len(lk))
            for pt in lk:
                nav_blob.extend([pt[0], pt[1]])

    assert len(starts) == 1
    (ex, ey), = starts

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    GEN_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "rooms.bin").write_bytes(rooms_bin)
    (DATA_DIR / "room_solid.bin").write_bytes(solid_bin)

    cols = RC * RW // SW
    nrows = RR * RH // SH
    w_cells = RC * RW
    h_cells = RR * RH

    hdr = f"""/* Generated by tools/gen_rooms.py from caves/rooms.txt — do not edit. */
#ifndef WORLD_DATA_H
#define WORLD_DATA_H

#include <stdint.h>

#define WORLD_COLS       {cols}u
#define WORLD_ROWS       {nrows}u
#define NSCREENS         {cols * nrows}u
#define ROOM_W           {RW}u
#define ROOM_H           {RH}u
#define ROOM_CELLS       {RW * RH}u
#define ROOM_SOLID_BYTES {solid_bytes}u
#define ROOM_SOLID_TOTAL {len(solid_bin)}u
#define ROOM_COLS        {RC}u
#define ROOM_ROWS        {RR}u
#define NROOMS           {len(lib)}u
#define WORLD_W          {w_cells}u
#define WORLD_H          {h_cells}u
#define ENT_X            {ex}u
#define ENT_Y            {ey}u
#define NPRIZES          {NPRIZES}u
#define NPOCKETS         {NBLOCKS}u
#define LOOP_P           {LOOP_P}u
#define DEAD_P           {DEAD_P}u
#define GEN_WARMUP       {WARMUP}u

extern const uint8_t rf_first[16];
extern const uint8_t rf_count[16];
extern const uint8_t re_room[8];
extern const uint8_t rm_prize_x[NROOMS];
extern const uint8_t rm_prize_y[NROOMS];
extern const uint8_t rm_air_x[NROOMS];
extern const uint8_t rm_air_y[NROOMS];
extern const uint16_t rm_nav_off[NROOMS];
extern const uint8_t rm_nav_blob[{len(nav_blob)}];

#endif /* WORLD_DATA_H */
"""
    (GEN_DIR / "world_data.h").write_text(hdr)

    src = "\n\n".join([
        '/* Generated by tools/gen_rooms.py from caves/rooms.txt — do not edit. */',
        '#include "gen/world_data.h"',
        format_u8_array("rf_first", first, 16),
        format_u8_array("rf_count", count, 16),
        format_u8_array("re_room", ent, 8),
        format_u8_array("rm_prize_x", prize_x, 20),
        format_u8_array("rm_prize_y", prize_y, 20),
        format_u8_array("rm_air_x", air_x, 20),
        format_u8_array("rm_air_y", air_y, 20),
        format_u16_array("rm_nav_off", nav_off, 12),
        format_u8_array("rm_nav_blob", nav_blob, 20),
    ]) + "\n"
    (GEN_DIR / "world_data.c").write_text(src)

    print(
        f"gen_rooms: {len(lib)} rooms -> rooms.bin ({len(rooms_bin)}B), "
        f"room_solid.bin ({len(solid_bin)}B), nav_blob ({len(nav_blob)}B), "
        f"cover {min(cover)*100:.0f}-{max(cover)*100:.0f}% (avg {sum(cover)/len(cover)*100:.1f}%)"
    )


if __name__ == "__main__":
    main()
