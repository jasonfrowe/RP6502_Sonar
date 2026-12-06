#!/usr/bin/env python3
"""Generate 4bpp indexed PNG tiles, custom font, sprites, palettes, and src/gen/assets.h
for Sonar (RP6502).

Standard library only (no Pillow required).
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "images"
GEN = ROOT / "src" / "gen"

T, R, B, L = 1, 2, 4, 8
N, E, S, W = 1, 2, 4, 8
NSHAPES = 24


def rgb555_a(r: int, g: int, b: int, opaque: bool = True) -> int:
    """RP6502 16-bit color: BBBBB GGGGG A RRRRR."""
    c = (((b >> 3) & 31) << 11) | (((g >> 3) & 31) << 6) | ((r >> 3) & 31)
    if opaque:
        c |= 1 << 5
    return c


def write_indexed_png(path: Path, rows: list[list[int]], palette_rgb: list[tuple[int, int, int]]):
    h = len(rows)
    w = len(rows[0])
    pal = list(palette_rgb) + [(0, 0, 0)] * (16 - len(palette_rgb))
    plte = b"".join(bytes(c) for c in pal[:16])

    raw = bytearray()
    for row in rows:
        raw.append(0)
        raw.extend(row)

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"PLTE", plte)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


HEX_MAP = {c: i for i, c in enumerate(".123456789ABCDEF")}


def parse_frame(text: str, w: int, h: int) -> list[list[int]]:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    assert len(lines) == h, f"Expected {h} rows, got {len(lines)}"
    out = []
    for y, ln in enumerate(lines):
        assert len(ln) == w, f"Row {y}: expected width {w}, got {len(ln)}: {ln!r}"
        out.append([HEX_MAP[ch] for ch in ln])
    return out


def hstack_frames(frames: list[list[list[int]]]) -> list[list[int]]:
    h = len(frames[0])
    out = [[] for _ in range(h)]
    for f in frames:
        for y in range(h):
            out[y].extend(f[y])
    return out


def make_text_palette(c1, c2, c3):
    """Build a 16-color UI/font palette sharing HUD accents with custom font ramp (1,2,3)."""
    return [
        (0, 0, 0),       # 0 transparent
        c1,              # 1 font top highlight
        c2,              # 2 font mid body
        c3,              # 3 font lower bevel
        (255, 244, 148), # 4 gold bright
        (232, 168, 32),  # 5 gold mid
        (148, 252, 255), # 6 cyan bright
        (32, 176, 224),  # 7 cyan mid
        (96, 255, 144),  # 8 sonar green bright
        (24, 156, 76),   # 9 sonar green mid
        (255, 92, 88),   # 10 crimson bright
        (180, 28, 36),   # 11 crimson dark
        (10, 18, 30),    # 12 console recessed well
        (24, 38, 58),    # 13 console steel panel
        (54, 82, 110),   # 14 console bevel highlight
        (4, 8, 14),      # 15 crisp dark shadow/outline
    ]


PALETTES = {
    "PAL_CAVE_SHALLOW": [
        (0, 0, 0),       # 0 pitch black water (opaque on plane 0)
        (8, 44, 30),     # 1 faint phosphor trace
        (16, 92, 56),    # 2 dim phosphor edge
        (32, 176, 96),   # 3 mid phosphor emerald
        (68, 248, 136),  # 4 bright emerald sonar
        (216, 255, 232), # 5 hot white-mint ping leading edge
        (12, 62, 40),    # 6 inner rock contour
        (10, 58, 96),    # 7 surface underwater ray
        (24, 138, 208),  # 8 aqua mid
        (64, 226, 255),  # 9 electric cyan
        (220, 252, 255), # 10 sunlit foam / bubble highlight
        (14, 86, 128),   # 11 dim air pocket cyan
        (4, 24, 18),     # 12 scope grid faint
        (10, 48, 34),    # 13 scope grid mid
        (18, 84, 56),    # 14 scope grid tick
        (32, 128, 84),   # 15 scope accent
    ],
    "PAL_CAVE_MID": [
        (0, 0, 0),
        (6, 40, 22),
        (14, 84, 44),
        (26, 168, 76),
        (56, 240, 108),
        (208, 255, 220),
        (10, 56, 30),
        (10, 58, 96),
        (24, 138, 208),
        (64, 226, 255),
        (220, 252, 255),
        (14, 86, 128),
        (4, 22, 14),
        (10, 44, 28),
        (18, 76, 48),
        (32, 120, 74),
    ],
    "PAL_CAVE_DEEP": [
        (0, 0, 0),
        (6, 38, 34),
        (12, 80, 68),
        (24, 164, 124),
        (44, 236, 164),
        (196, 255, 244),
        (8, 52, 46),
        (10, 58, 96),
        (24, 138, 208),
        (64, 226, 255),
        (220, 252, 255),
        (14, 86, 128),
        (4, 20, 22),
        (10, 42, 40),
        (18, 76, 68),
        (32, 124, 104),
    ],
    "PAL_HUD":       make_text_palette((244, 252, 255), (168, 216, 236), (68, 112, 142)),
    "PAL_LOGO":      make_text_palette((224, 255, 232), (80, 244, 128), (22, 136, 68)),
    "PAL_TXT_WHITE": make_text_palette((255, 255, 255), (192, 226, 244), (76, 116, 148)),
    "PAL_TXT_CYAN":  make_text_palette((216, 254, 255), (72, 224, 252), (24, 112, 168)),
    "PAL_TXT_GOLD":  make_text_palette((255, 250, 184), (248, 196, 52), (168, 96, 18)),
    "PAL_TXT_RED":   make_text_palette((255, 196, 192), (248, 76, 84), (144, 24, 36)),
    "PAL_TXT_GREEN": make_text_palette((216, 255, 224), (76, 236, 124), (24, 124, 62)),
    "PAL_SUB": [
        (0, 0, 0),       # 0 transparent
        (72, 48, 16),    # 1 dark hull outline/shadow
        (172, 124, 28),  # 2 deep gold-yellow hull underside
        (240, 196, 48),  # 3 main yellow research sub hull
        (255, 244, 148), # 4 bright sunlit yellow top highlight
        (40, 56, 76),    # 5 dark titanium fin/trim
        (116, 142, 168), # 6 mid steel trim
        (204, 224, 240), # 7 bright steel specular
        (24, 128, 176),  # 8 viewport deep aqua
        (80, 232, 255),  # 9 viewport bright cyan glow
        (228, 254, 255), # 10 viewport glass glint / headlight
        (224, 136, 40),  # 11 brass propeller mid
        (255, 212, 96),  # 12 brass propeller bright
        (248, 84, 72),   # 13 navigation beacon red
        (96, 255, 148),  # 14 navigation beacon green
        (255, 255, 255), # 15 pure white
    ],
    "PAL_HUNTER": [
        (0, 0, 0),       # 0 transparent
        (48, 10, 18),    # 1 abyssal crimson-black outline
        (128, 20, 34),   # 2 dark predator crimson
        (208, 38, 54),   # 3 mid crimson armor
        (255, 96, 104),  # 4 bright crimson edge highlight
        (36, 40, 52),    # 5 dark gunmetal
        (84, 92, 112),   # 6 mid gunmetal
        (152, 162, 184), # 7 bright gunmetal specular
        (255, 64, 48),   # 8 scanner eye glow
        (255, 196, 88),  # 9 scanner eye hot core
        (255, 248, 220), # 10 scanner eye glint
        (156, 44, 32),   # 11 prop blade dark
        (232, 104, 56),  # 12 prop blade bright
        (180, 24, 48),   # 13 fin shadow
        (255, 144, 128), # 14 hot highlight
        (255, 255, 255), # 15 pure white
    ],
    "PAL_GEM": [
        (0, 0, 0),       # 0 transparent
        (104, 56, 8),    # 1 deep bronze outline
        (188, 116, 16),  # 2 dark amber facet
        (244, 184, 32),  # 3 rich gold body
        (255, 232, 96),  # 4 bright gold facet
        (255, 252, 204), # 5 hot cream specular
        (255, 255, 255), # 6 pure sparkle white
        (255, 144, 36),  # 7 warm orange fire
        (128, 72, 16),   # 8 shadow
        (216, 152, 24),  # 9 mid gold
        (255, 212, 64),  # 10 light gold
        (255, 244, 152), # 11 pale gold
        (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    ],
    "PAL_DECOY": [
        (0, 0, 0),       # 0 transparent
        (24, 40, 56),    # 1 dark steel outline
        (68, 96, 124),   # 2 mid titanium body
        (136, 172, 204), # 3 bright steel rim
        (204, 228, 244), # 4 steel specular
        (16, 104, 144),  # 5 dark cyan glow
        (40, 196, 244),  # 6 bright cyan core
        (148, 248, 255), # 7 hot aqua core
        (244, 255, 255), # 8 pure flash white-cyan
        (248, 176, 48),  # 9 warning stripe gold
        (255, 84, 76),   # 10 arming dot red
        (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    ],
    "PAL_PING_GREEN": [
        (0, 0, 0),       # 0 transparent
        (12, 72, 40),    # 1 outer dim green
        (28, 168, 88),   # 2 mid emerald
        (76, 252, 144),  # 3 bright phosphor green
        (220, 255, 236), # 4 white-mint hot center
        (255, 255, 255), # 5 pure white
        (24, 136, 196),  # 6 bubble deep aqua
        (96, 232, 255),  # 7 bubble bright cyan
        (224, 254, 255), # 8 bubble glint
        (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    ],
    "PAL_PING_RED": [
        (0, 0, 0),       # 0 transparent
        (96, 16, 24),    # 1 outer dark crimson
        (192, 32, 48),   # 2 mid crimson
        (255, 84, 88),   # 3 bright crimson
        (255, 204, 188), # 4 hot coral core
        (255, 255, 255), # 5 pure white
        (255, 160, 48),  # 6 amber accent
        (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    ],
    "PAL_PING_CYAN": [
        (0, 0, 0),       # 0 transparent
        (16, 72, 112),   # 1 deep aqua halo
        (36, 168, 224),  # 2 mid cyan
        (96, 236, 255),  # 3 bright electric cyan
        (220, 254, 255), # 4 white-cyan core
        (255, 255, 255), # 5 pure white
        (255, 224, 96),  # 6 blast gold
        (255, 128, 40),  # 7 blast orange
        (224, 52, 44),   # 8 blast crimson
        (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    ],
}

OPAQUE_ZERO_PALS = {"PAL_CAVE_SHALLOW", "PAL_CAVE_MID", "PAL_CAVE_DEEP"}


# ---------------------------------------------------------------------------
# Cave Tiles (8x8, 4bpp, 96 cave tiles + 8 scope background tiles = 104 tiles)
# ---------------------------------------------------------------------------

def rock_mask(shape: int):
    m = [[1] * 8 for _ in range(8)]
    if 1 <= shape <= 15:
        water = shape
        r = 5.5
        for s1, s2, cx, cy in ((T, L, r, r), (T, R, 7 - r, r), (B, R, 7 - r, 7 - r), (B, L, r, 7 - r)):
            if water & s1 and water & s2:
                for y in range(8):
                    for x in range(8):
                        inx = x < cx if cx == r else x > cx
                        iny = y < cy if cy == r else y > cy
                        if inx and iny and (x - cx) ** 2 + (y - cy) ** 2 > r * r:
                            m[y][x] = 0
    else:
        water = 0
        cx, cy = {16: (7.5, -0.5), 17: (7.5, 7.5), 18: (-0.5, 7.5), 19: (-0.5, -0.5)}[shape]
        for y in range(8):
            for x in range(8):
                if (x - cx) ** 2 + (y - cy) ** 2 < 2.6 ** 2:
                    m[y][x] = 0
    return m, water


def rock_layers(shape: int):
    m, water = rock_mask(shape)

    def wet(x, y):
        if 0 <= x < 8 and 0 <= y < 8:
            return not m[y][x]
        return bool(
            (y < 0 and water & T)
            or (x > 7 and water & R)
            or (y > 7 and water & B)
            or (x < 0 and water & L)
        )

    l1 = {
        (x, y)
        for y in range(8)
        for x in range(8)
        if m[y][x] and any(wet(x + dx, y + dy) for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)))
    }
    l2 = {
        (x + dx, y + dy)
        for (x, y) in l1
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0))
        if 0 <= x + dx < 8 and 0 <= y + dy < 8 and m[y + dy][x + dx] and (x + dx, y + dy) not in l1
    }
    l3 = {
        (x + dx, y + dy)
        for (x, y) in l2
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0))
        if 0 <= x + dx < 8 and 0 <= y + dy < 8 and m[y + dy][x + dx]
        and (x + dx, y + dy) not in l1 and (x + dx, y + dy) not in l2
    }
    return m, l1, l2, l3


def cave_glyph(shape: int, level: int) -> list[list[int]]:
    g = [[0] * 8 for _ in range(8)]
    if shape in (0, 20, 22) or (level == 0 and shape != 21):
        return g
    if shape == 21:
        # Sunlit water surface wave (always lit, shimmering aqua & foam!)
        wave_y = [2, 2, 1, 1, 1, 2, 2, 3]
        for x in range(8):
            wy = wave_y[x]
            g[wy][x] = 10 if x in (2, 3, 4) else 9
            if wy + 1 < 8:
                g[wy + 1][x] = 9 if x in (1, 2, 3, 4, 5) else 8
            if wy + 2 < 8:
                g[wy + 2][x] = 8 if (x % 2 == 0) else 7
            if wy + 3 < 8 and x in (2, 3, 6):
                g[wy + 3][x] = 7
        return g
    if shape == 23:
        # Air pocket: glowing electric cyan ceiling pocket & rising bubbles
        line = [(x, 5 + (1 if x % 4 == 1 else (-1 if x % 4 == 3 else 0))) for x in range(8)]
        bubbles = [(1, 1), (5, 2), (3, 3), (6, 1)]
        if level == 3:
            for x, y in line:
                g[y][x] = 10 if (x % 2 == 0) else 9
                if y + 1 < 8:
                    g[y + 1][x] = 8
                if y - 1 >= 0:
                    g[y - 1][x] = 11
            for bx, by in bubbles:
                g[by][bx] = 10 if by <= 2 else 9
        elif level == 2:
            for x, y in line:
                g[y][x] = 9 if (x % 2 == 0) else 8
                if y + 1 < 8 and (x % 2 == 0):
                    g[y + 1][x] = 11
            for bx, by in bubbles[:3]:
                g[by][bx] = 9 if by == 1 else 8
        else:
            for x, y in line:
                if x % 2 == 0:
                    g[y][x] = 8 if (x % 4 == 0) else 11
            g[2][5] = 11
        return g

    # Rock outlines (shapes 1..19) with multi-tone 4bpp phosphor depth
    m, l1, l2, l3 = rock_layers(shape)
    if level == 3:
        # Bright fresh sonar hit: hot white-mint leading edge + emerald + teal contour
        for x, y in l1:
            g[y][x] = 5 if ((x + y) % 2 == 0) else 4
        for x, y in l2:
            g[y][x] = 4 if ((x + y) % 3 != 0) else 3
        for x, y in l3:
            g[y][x] = 3 if ((x + y) % 2 == 0) else 6
        for y in range(8):
            for x in range(8):
                if m[y][x] and g[y][x] == 0 and ((x * 3 + y * 5) & 3) == 0:
                    g[y][x] = 1
    elif level == 2:
        # Fading phosphor: glowing emerald outline + dim inner glow
        for x, y in l1:
            g[y][x] = 4 if ((x + y) % 2 == 0) else 3
        for x, y in l2:
            if (x + y) % 2 == 0:
                g[y][x] = 2
        for x, y in l3:
            if (x + 2 * y) % 4 == 0:
                g[y][x] = 1
    else:
        # Faint afterglow trace: sparse dim phosphor speckles
        for x, y in l1:
            if (x + y) % 2 == 0:
                g[y][x] = 2 if ((x + 2 * y) % 4 == 0) else 1
        if all(g[y][x] == 0 for y in range(8) for x in range(8)):
            for x, y in sorted(l1)[::2]:
                g[y][x] = 1
    return g


def make_cave_tiles():
    tiles = [cave_glyph(s, lv) for s in range(NSHAPES) for lv in range(4)]

    # Bonus scope background tiles (96..103) for title screen sonar graticule
    t_empty = [[0] * 8 for _ in range(8)]
    t_h = [[0] * 8 for _ in range(8)]
    for x in range(8):
        t_h[4][x] = 12 if (x % 2 == 0) else 0
    t_v = [[0] * 8 for _ in range(8)]
    for y in range(8):
        t_v[y][4] = 12 if (y % 2 == 0) else 0
    t_cross = [[0] * 8 for _ in range(8)]
    for i in range(8):
        if i % 2 == 0:
            t_cross[4][i] = 12
            t_cross[i][4] = 12
    t_cross[4][4] = 14
    t_ring = [[0] * 8 for _ in range(8)]
    t_ring[3][3] = 13
    t_ring[4][4] = 12
    t_tick_h = [[0] * 8 for _ in range(8)]
    for x in range(8):
        t_tick_h[4][x] = 13 if (x % 2 == 0) else 0
    t_tick_h[2][4] = t_tick_h[3][4] = t_tick_h[5][4] = t_tick_h[6][4] = 14
    t_tick_v = [[0] * 8 for _ in range(8)]
    for y in range(8):
        t_tick_v[y][4] = 13 if (y % 2 == 0) else 0
    t_tick_v[4][2] = t_tick_v[4][3] = t_tick_v[4][5] = t_tick_v[4][6] = 14
    t_dot = [[0] * 8 for _ in range(8)]
    t_dot[4][4] = 12

    tiles += [t_empty, t_h, t_v, t_cross, t_ring, t_tick_h, t_tick_v, t_dot]
    return tiles


# ---------------------------------------------------------------------------
# Custom 4bpp Bevelled Arcade Font (ASCII 32..95 -> tiles 0..63)
# ---------------------------------------------------------------------------

# Bold 7x7 pixel font bitmaps (rendered with 3-shade 4bpp bevel + drop shadow!)
FONT_1BIT = {
    " ": [".......", ".......", ".......", ".......", ".......", ".......", "......."],
    "!": ["..###..", "..###..", "..###..", "..###..", "..###..", ".......", "..###.."],
    '"': [".##.##.", ".##.##.", ".##.##.", ".......", ".......", ".......", "......."],
    "#": [".##.##.", "#######", ".##.##.", ".##.##.", "#######", ".##.##.", "......."],
    "$": ["..###..", ".#####.", "##.....", ".#####.", ".....##", ".#####.", "..###.."],
    "%": ["##...##", "##..##.", "...##..", "..##...", ".##..##", "##...##", "......."],
    "&": [".####..", "##..##.", ".####..", "##.###.", "##..##.", ".###.##", "......."],
    "'": ["..###..", "..###..", "..##...", ".......", ".......", ".......", "......."],
    "(": ["...##..", "..##...", ".##....", ".##....", ".##....", "..##...", "...##.."],
    ")": ["..##...", "...##..", "....##.", "....##.", "....##.", "...##..", "..##..."],
    "*": [".......", "##.#.##", ".#####.", "..###..", ".#####.", "##.#.##", "......."],
    "+": [".......", "...#...", "...#...", ".#####.", "...#...", "...#...", "......."],
    ",": [".......", ".......", ".......", ".......", "..###..", "..###..", ".##...."],
    "-": [".......", ".......", ".......", ".#####.", ".......", ".......", "......."],
    ".": [".......", ".......", ".......", ".......", ".......", "..###..", "..###.."],
    "/": [".....##", "....##.", "...##..", "..##...", ".##....", "##.....", "......."],
    "0": [".#####.", "##..###", "##.###.", "####.##", "###..##", "##...##", ".#####."],
    "1": ["..###..", ".####..", "...##..", "...##..", "...##..", "...##..", ".######"],
    "2": [".#####.", "##...##", ".....##", "..####.", ".##....", "##.....", "#######"],
    "3": [".#####.", "##...##", ".....##", "..####.", ".....##", "##...##", ".#####."],
    "4": ["...###.", "..####.", ".##.##.", "##..##.", "#######", "....##.", "....##."],
    "5": ["#######", "##.....", "######.", ".....##", ".....##", "##...##", ".#####."],
    "6": [".#####.", "##.....", "######.", "##...##", "##...##", "##...##", ".#####."],
    "7": ["#######", "##...##", "....##.", "...##..", "..##...", "..##...", "..##..."],
    "8": [".#####.", "##...##", "##...##", ".#####.", "##...##", "##...##", ".#####."],
    "9": [".#####.", "##...##", "##...##", ".######", ".....##", "....##.", ".####.."],
    ":": [".......", "..###..", "..###..", ".......", "..###..", "..###..", "......."],
    ";": [".......", "..###..", "..###..", ".......", "..###..", "..###..", ".##...."],
    "<": ["....##.", "...##..", "..##...", ".##....", "..##...", "...##..", "....##."],
    "=": [".......", ".......", ".#####.", ".......", ".#####.", ".......", "......."],
    ">": [".##....", "..##...", "...##..", "....##.", "...##..", "..##...", ".##...."],
    "?": [".#####.", "##...##", "....##.", "..###..", "..##...", ".......", "..##..."],
    "@": [".#####.", "##...##", "##.###.", "##.#.##", "##.####", "##.....", ".#####."],
    "A": [".#####.", "##...##", "##...##", "#######", "##...##", "##...##", "##...##"],
    "B": ["######.", "##...##", "##...##", "######.", "##...##", "##...##", "######."],
    "C": [".#####.", "##...##", "##.....", "##.....", "##.....", "##...##", ".#####."],
    "D": ["#####..", "##..##.", "##...##", "##...##", "##...##", "##..##.", "#####.."],
    "E": ["#######", "##.....", "##.....", "#####..", "##.....", "##.....", "#######"],
    "F": ["#######", "##.....", "##.....", "#####..", "##.....", "##.....", "##....."],
    "G": [".#####.", "##...##", "##.....", "##..###", "##...##", "##...##", ".#####."],
    "H": ["##...##", "##...##", "##...##", "#######", "##...##", "##...##", "##...##"],
    "I": [".#####.", "...##..", "...##..", "...##..", "...##..", "...##..", ".#####."],
    "J": ["..#####", "....##.", "....##.", "....##.", "##..##.", "##..##.", ".####.."],
    "K": ["##...##", "##..##.", "##.##..", "####...", "##.##..", "##..##.", "##...##"],
    "L": ["##.....", "##.....", "##.....", "##.....", "##.....", "##.....", "#######"],
    "M": ["##...##", "###.###", "#######", "##.#.##", "##...##", "##...##", "##...##"],
    "N": ["##...##", "###..##", "####.##", "##.####", "##..###", "##...##", "##...##"],
    "O": [".#####.", "##...##", "##...##", "##...##", "##...##", "##...##", ".#####."],
    "P": ["######.", "##...##", "##...##", "######.", "##.....", "##.....", "##....."],
    "Q": [".#####.", "##...##", "##...##", "##...##", "##.#.##", "##..##.", ".####.#"],
    "R": ["######.", "##...##", "##...##", "######.", "##.##..", "##..##.", "##...##"],
    "S": [".#####.", "##...##", "##.....", ".#####.", ".....##", "##...##", ".#####."],
    "T": ["######.", "..##...", "..##...", "..##...", "..##...", "..##...", "..##..."],
    "U": ["##...##", "##...##", "##...##", "##...##", "##...##", "##...##", ".#####."],
    "V": ["##...##", "##...##", "##...##", "##...##", ".##.##.", "..###..", "...#..."],
    "W": ["##...##", "##...##", "##...##", "##.#.##", "#######", "###.###", "##...##"],
    "X": ["##...##", ".##.##.", "..###..", "..###..", ".##.##.", "##...##", "##...##"],
    "Y": ["##...##", "##...##", ".##.##.", "..###..", "...##..", "...##..", "...##.."],
    "Z": ["#######", "....##.", "...##..", "..##...", ".##....", "##.....", "#######"],
    "[": [".####..", ".##....", ".##....", ".##....", ".##....", ".##....", ".####.."],
    "\\": ["##.....", ".##....", "..##...", "...##..", "....##.", ".....##", "......."],
    "]": ["..####.", "....##.", "....##.", "....##.", "....##.", "....##.", "..####."],
    "^": ["...#...", "..###..", ".##.##.", ".......", ".......", ".......", "......."],
    "_": [".......", ".......", ".......", ".......", ".......", ".......", "#######"],
}


def shade_font_glyph(rows7: list[str], bg: int = 0) -> list[list[int]]:
    """Convert 7x7 1-bit glyph into crisp 8x8 4bpp bevelled arcade tile."""
    g = [[bg] * 8 for _ in range(8)]
    # Drop shadow at (+1, +1)
    for y in range(7):
        for x in range(7):
            if rows7[y][x] == "#":
                g[y + 1][x + 1] = 15
    # Shaded foreground: rows 0-1 highlight (1), rows 2-4 body (2), rows 5-6 lower bevel (3)
    for y in range(7):
        col = 1 if y <= 1 else (2 if y <= 4 else 3)
        for x in range(7):
            if rows7[y][x] == "#":
                g[y][x] = col
    return g


# ---------------------------------------------------------------------------
# Giant 4bpp Scanline SONAR Logo (256 x 40 = 32 x 5 tiles, deduplicated!)
# ---------------------------------------------------------------------------

LOGO_LETTERS = {
    "S": [
        "..#######..", ".#########.", "###.....##.", "###........", ".########..",
        "..########.", "........###", ".##.....###", ".#########.", "..#######..",
    ],
    "O": [
        "..#######..", ".#########.", "###.....###", "###.....###", "###.....###",
        "###.....###", "###.....###", "###.....###", ".#########.", "..#######..",
    ],
    "N": [
        "###.....###", "####....###", "#####...###", "######..###", "###.###.###",
        "###..######", "###...#####", "###....####", "###.....###", "###.....###",
    ],
    "A": [
        "...#####...", "..#######..", ".###...###.", "###.....###", "###.....###",
        "###########", "###########", "###.....###", "###.....###", "###.....###",
    ],
    "R": [
        "#########..", "##########.", "###.....###", "###.....###", "##########.",
        "#########..", "###...###..", "###....###.", "###.....###", "###.....###",
    ],
}


def make_logo_tiles(base_id: int):
    """Build 256x40 4bpp shaded scanline SONAR logo, deduplicated into 8x8 tiles."""
    img = [[0] * 256 for _ in range(40)]
    x0 = (256 - (5 * 44 + 4 * 8)) // 2
    for k, ch in enumerate("SONAR"):
        for r, row in enumerate(LOGO_LETTERS[ch]):
            for c, v in enumerate(row):
                if v == "#":
                    for dy in range(4):
                        for dx in range(4):
                            y = r * 4 + dy
                            x = x0 + k * 52 + c * 4 + dx
                            if dy == 3:
                                img[y][x] = 0  # sonar CRT scanline gap
                            elif y < 12:
                                img[y][x] = 1  # bright mint-white top
                            elif y < 28:
                                img[y][x] = 2  # vivid phosphor green mid
                            else:
                                img[y][x] = 3  # deep glowing teal base
                            # Subtle vertical top-edge highlight inside each scanline band
                            if dy == 0 and y >= 12 and img[y][x] == 2:
                                img[y][x] = 1 if (y < 18) else 2
    # Add 1px dark phosphor drop shadow right-down where empty (except scanlines)
    for y in range(39, 0, -1):
        if y % 4 == 3:
            continue
        for x in range(255, 0, -1):
            if img[y][x] == 0 and img[y - 1][x - 1] in (1, 2, 3):
                img[y][x] = 15

    unique: list[list[list[int]]] = []
    seen: dict[tuple[int, ...], int] = {}
    tile_map = [[0] * 32 for _ in range(5)]

    for tr in range(5):
        for tc in range(32):
            tile = [img[tr * 8 + y][tc * 8:tc * 8 + 8] for y in range(8)]
            key = tuple(p for row in tile for p in row)
            if all(p == 0 for p in key):
                tile_map[tr][tc] = 0  # space / transparent
            elif key in seen:
                tile_map[tr][tc] = seen[key]
            else:
                tid = base_id + len(unique)
                seen[key] = tid
                unique.append(tile)
                tile_map[tr][tc] = tid
    return unique, tile_map


# ---------------------------------------------------------------------------
# HUD Console Chrome, Icons, Air Gauge & Chart Tiles (tiles 64..127)
# ---------------------------------------------------------------------------

def make_ui_tiles():
    tiles: list[list[list[int]]] = []
    # 0..63: Custom 4bpp bevelled arcade font (ASCII 32..95)
    for code in range(32, 96):
        ch = chr(code)
        tiles.append(shade_font_glyph(FONT_1BIT[ch], bg=0))
    assert len(tiles) == 64

    # 64..: HUD Chrome & Icons
    def add(art: str | list[list[int]]) -> int:
        idx = len(tiles)
        if isinstance(art, str):
            tiles.append(parse_frame(art, 8, 8))
        else:
            tiles.append(art)
        return idx

    ids = {}
    ids["UI_TRANS"] = add([[0] * 8 for _ in range(8)])
    ids["UI_PANEL"] = add([[13] * 8 for _ in range(8)])
    ids["UI_WELL"] = add([[12] * 8 for _ in range(8)])
    ids["UI_TOP_RIM"] = add("""
        FFFFFFFF
        EEEEEEEE
        DDDDDDDD
        DDDDDDDD
        DDDDDDDD
        DDEDDDDD
        DDDDDDDD
        CCCCCCCC
    """)
    ids["UI_BOT_RIM"] = add("""
        EEEEEEEE
        DDDDDDDD
        DDDDDDDD
        DDEDDDDD
        DDDDDDDD
        DDDDDDDD
        FFFFFFFF
        FFFFFFFF
    """)
    ids["UI_DIV"] = add("""
        DDDFEDDD
        DDDFEDDD
        DDDFEDDD
        DDDFEDDD
        DDDFEDDD
        DDDFEDDD
        DDDFEDDD
        DDDFEDDD
    """)
    ids["UI_CORNER_TL"] = add("""
        FFFFFFFF
        FEEEEEEE
        FEDDDDDD
        FEDFDDDD
        FEDDDDDD
        FEDDDDDD
        FEDDDDDD
        FEDCCCCC
    """)
    ids["UI_CORNER_TR"] = add("""
        FFFFFFFF
        EEEEEEEF
        DDDDDDEF
        DDDDFDEF
        DDDDDDEF
        DDDDDDEF
        DDDDDDEF
        CCCCCDEF
    """)
    ids["UI_CORNER_BL"] = add("""
        FEDCCCCC
        FEDDDDDD
        FEDDDDDD
        FEDFDDDD
        FEDDDDDD
        FEDDDDDD
        FEEEEEEE
        FFFFFFFF
    """)
    ids["UI_CORNER_BR"] = add("""
        CCCCCDEF
        DDDDDDEF
        DDDDDDEF
        DDDDFDEF
        DDDDDDEF
        DDDDDDEF
        EEEEEEEF
        FFFFFFFF
    """)
    ids["UI_WELL_L"] = add("""
        DDDFCCCC
        DDDFCCCC
        DDDFCCCC
        DDDFCCCC
        DDDFCCCC
        DDDFCCCC
        DDDFCCCC
        DDDFCCCC
    """)
    ids["UI_WELL_R"] = add("""
        CCCCEDDD
        CCCCEDDD
        CCCCEDDD
        CCCCEDDD
        CCCCEDDD
        CCCCEDDD
        CCCCEDDD
        CCCCEDDD
    """)
    ids["UI_ICO_GEM"] = add("""
        CCC44CCC
        CC4445CC
        C414455C
        44445555
        C455555C
        CC5555CC
        CCC55CCC
        CCCCCCCC
    """)
    ids["UI_ICO_HOME"] = add("""
        CCC8CCCC
        CC888CCC
        C88188CC
        CCC89CCC
        CCC99CCC
        CCCCCCCC
        C6CCC6CC
        676C676C
    """)
    ids["UI_ICO_DECOY"] = add("""
        CCCCCCCC
        CC6666CC
        C67CC76C
        C6C66C6C
        C6C67C6C
        C67CC76C
        CC7777CC
        CCCCCCCC
    """)
    ids["UI_ICO_SECTOR"] = add("""
        CCC8CCCC
        CCC8CCCC
        CC898CCC
        8891988C
        CC898CCC
        CCC9CCCC
        CCC9CCCC
        CCCCCCCC
    """)
    ids["UI_ICO_AIR"] = add("""
        CCCCCC6C
        CCCCC616
        CCCCCC7C
        CC66CCCC
        C61C7CCC
        C7CC7CCC
        CC77CCCC
        CCCCCCCC
    """)

    # Air gauge bar cells (empty + 4 fill levels in cyan, gold, red)
    ids["UI_BAR_EMPTY"] = add("""
        FFFFFFFF
        FCCCCCCF
        FCDDDDCF
        FCDDDDCF
        FCDDDDCF
        FCDDDDCF
        FCCCCCCF
        FFFFFFFF
    """)
    for prefix, hi, mid in (("UI_BAR_CYAN", 6, 7), ("UI_BAR_GOLD", 4, 5), ("UI_BAR_RED", 10, 11)):
        for lv in range(1, 5):
            g = [[12] * 8 for _ in range(8)]
            for i in range(8):
                g[0][i] = g[7][i] = 15
            for y in range(1, 7):
                g[y][0] = g[y][7] = 15
            w_fill = [0, 2, 3, 5, 6][lv]
            for y in range(2, 6):
                for x in range(1, 1 + w_fill):
                    g[y][x] = hi if y == 2 else mid
            ids[f"{prefix}_{lv}"] = add(g)

    # Status LEDs
    for name, c_hi, c_mid in (
        ("UI_LED_OFF", 14, 12),
        ("UI_LED_GREEN", 8, 9),
        ("UI_LED_CYAN", 6, 7),
        ("UI_LED_GOLD", 4, 5),
        ("UI_LED_RED", 10, 11),
    ):
        g = [[13] * 8 for _ in range(8)]
        for y in range(1, 7):
            for x in range(1, 7):
                g[y][x] = 15
        for y in range(2, 6):
            for x in range(2, 6):
                g[y][x] = c_mid
        g[2][2] = g[2][3] = g[3][2] = c_hi
        ids[name] = add(g)

    # Sector Chart tiles (16 visited opening bitmasks + unvisited + markers)
    ids["UI_CH_BASE"] = len(tiles)
    for mask in range(16):
        g = [[12] * 8 for _ in range(8)]
        # Outer green sonar wall border except where passages exist (N=1, E=2, S=4, W=8)
        for i in range(8):
            g[0][i] = 9
            g[7][i] = 9
            g[i][0] = 9
            g[i][7] = 9
        if mask & N:
            g[0][3] = g[0][4] = 12
        if mask & E:
            g[3][7] = g[4][7] = 12
        if mask & S:
            g[7][3] = g[7][4] = 12
        if mask & W:
            g[3][0] = g[4][0] = 12
        # Subtle lit interior dot
        g[3][3] = g[4][4] = 13
        add(g)

    ids["UI_CH_UNVISITED"] = add("""
        DDDDDDDD
        DCCCCCCF
        DCCCCCCF
        DCCDDCCF
        DCCDDCCF
        DCCCCCCF
        DCCCCCCF
        FFFFFFFF
    """)
    ids["UI_CH_CUR"] = add("""
        88888888
        81111118
        81888818
        81811818
        81811818
        81888818
        81111118
        88888888
    """)
    ids["UI_CH_SURF"] = add("""
        66666666
        67777776
        67666676
        67788776
        67888876
        67777776
        67777776
        66666666
    """)
    ids["UI_CH_AIR"] = add("""
        999CC999
        9CCCCCC9
        9CC66CC9
        CC6166CC
        CC6776CC
        9CC77CC9
        9CCCCCC9
        999CC999
    """)
    ids["UI_CH_PRIZE"] = add("""
        999CC999
        9CCCCCC9
        9CC44CC9
        CC4145CC
        CC4555CC
        9CC55CC9
        9CCCCCC9
        999CC999
    """)
    ids["UI_RIVET_H"] = add("""
        FFFFFFFF
        EEEEEEEE
        DDDDDDDD
        DDEDDDDD
        DDDDDDDD
        DDDDDDDD
        FFFFFFFF
        FFFFFFFF
    """)
    ids["UI_SCAN_LINE"] = add("""
        ........
        ........
        ........
        99888899
        ........
        ........
        ........
        ........
    """)
    # Solid dark-well background font digits/chars? No, font uses bg=0 (transparent) on Plane 2 over Plane 0,
    # OR for HUD we can bake solid-panel font background OR place HUD chrome on Plane 0 and font on Plane 2!
    # WAIT: Putting HUD console panel tiles on Plane 0 and HUD font/icons on Plane 2 (with transparent bg)
    # means EVERY character & icon sits cleanly on top of the riveted submarine console bezel!

    logo_base = len(tiles)
    logo_tiles, logo_map = make_logo_tiles(logo_base)
    tiles.extend(logo_tiles)
    assert len(tiles) <= 256, f"tiles_ui overflow: {len(tiles)} > 256"
    ids["UI_LOGO_BASE"] = logo_base
    return tiles, ids, logo_map


# ---------------------------------------------------------------------------
# Detailed 4bpp Sprites (Mode 5 Custom Sprites)
# ---------------------------------------------------------------------------

def make_sub_frames():
    """20x12 4bpp player submarine (facing right; HFLIP for left), 2 prop frames."""
    f0 = parse_frame("""
        .........567........
        ........56776.......
        ........56E75.......
        .B.....5444445......
        .CB..54444444445....
        .BC5333333339AA94...
        .CB5333333389AAA93..
        .BC522222222899822..
        .CB..522222222225...
        .B.....51111115.....
        ........566665......
        ....................
    """, 20, 12)
    f1 = parse_frame("""
        .........567........
        ........56776.......
        ........56D75.......
        .......5444445......
        .CB..54444444445....
        ..C5333333339AA94...
        .BC5333333389AAA93..
        ..B522222222899822..
        .BC..522222222225...
        .......51111115.....
        ........566665......
        ....................
    """, 20, 12)
    return [f0, f1]


def make_hunter_frames():
    """20x12 4bpp hunter submarine (menacing crimson/gunmetal predator, 2 frames)."""
    f0 = parse_frame("""
        ........5675........
        .......564465.......
        .......563365.......
        .C....55444455......
        .BC..54433333445....
        .CB533333333389A44..
        .BC522222222289AA43.
        .CB522222222228822..
        .BC..511111111115...
        .C....511111115.....
        .......5555555......
        ....................
    """, 20, 12)
    f1 = parse_frame("""
        ........5675........
        .......564465.......
        .......563365.......
        ......55444455......
        .CB..54433333445....
        ..B533333333389A44..
        .CB522222222289AA43.
        ..C522222222228822..
        .BC..511111111115...
        ......511111115.....
        .......5555555......
        ....................
    """, 20, 12)
    return [f0, f1]


def make_gem_frames():
    """12x12 4bpp sparkling faceted golden treasure gem (4 frames)."""
    f0 = parse_frame("""
        .....11.....
        ....1451....
        ...145641...
        ..14565431..
        .1455443321.
        144433332221
        133333222211
        .1332222211.
        ..12222211..
        ...122211...
        ....1211....
        .....11.....
    """, 12, 12)
    f1 = parse_frame("""
        .....11..6..
        ....1451666.
        ...1456416..
        ..14555431..
        .1454443321.
        144333332221
        133333222211
        .1332222211.
        ..12222211..
        ...122211...
        ....1211....
        .....11.....
    """, 12, 12)
    f2 = parse_frame("""
        .....11.....
        ....1561....
        ...156651...
        ..15665431..
        .1455443321.
        144433332221
        133333222211
        .1332222211.
        .612222211..
        666122211...
        .6..1211....
        .....11.....
    """, 12, 12)
    f3 = parse_frame("""
        .....11.....
        ....1441....
        ...144541...
        ..14454331..
        .1344333221.
        133333222221
        122222221111
        .1222221111.
        ..12221111..
        ...121111...
        ....1111....
        .....11.....
    """, 12, 12)
    return [f0, f1, f2, f3]


def make_decoy_frames():
    """12x12 4bpp pulsing cyan sonar decoy beacon (3 frames: dim, active, ping flash)."""
    f0 = parse_frame("""
        ....1231....
        ...123421...
        ..12555521..
        .1255665521.
        125566665521
        135667766531
        135667766531
        125566665521
        .1255665521.
        ..12555521..
        ...129921...
        ....1221....
    """, 12, 12)
    f1 = parse_frame("""
        ....1231....
        ...124421...
        ..12666621..
        .1266776621.
        126678876621
        136788887631
        136788887631
        126678876621
        .1266776621.
        ..12666621..
        ...12AA21...
        ....1221....
    """, 12, 12)
    f2 = parse_frame("""
        ....6786....
        ...678876...
        ..67888876..
        .6788888876.
        678888888876
        788888888887
        788888888887
        678888888876
        .6788888876.
        ..67888876..
        ...678876...
        ....6786....
    """, 12, 12)
    return [f0, f1, f2]


def make_fx_frames():
    """8x8 4bpp FX sprites:
    0: bright sonar ping wavefront dot
    1: dim sonar ping wavefront dot
    2: hunter bearing large pip (near)
    3: hunter bearing small pip (far)
    4: tiny engine wake bubble
    5: medium rising air bubble
    """
    f0 = parse_frame("""
        ........
        ...22...
        ..2342..
        ..2452..
        ..2342..
        ...22...
        ........
        ........
    """, 8, 8)
    f1 = parse_frame("""
        ........
        ........
        ...12...
        ..1231..
        ...12...
        ........
        ........
        ........
    """, 8, 8)
    f2 = parse_frame("""
        ...11...
        ..1231..
        .123431.
        .134531.
        .123431.
        ..1231..
        ...11...
        ........
    """, 8, 8)
    f3 = parse_frame("""
        ........
        ........
        ...22...
        ..2342..
        ..2342..
        ...22...
        ........
        ........
    """, 8, 8)
    f4 = parse_frame("""
        ........
        ........
        ...77...
        ..7876..
        ...66...
        ........
        ........
        ........
    """, 8, 8)
    f5 = parse_frame("""
        ........
        ..6776..
        .678876.
        .677666.
        .666666.
        ..6666..
        ........
        ........
    """, 8, 8)
    return [f0, f1, f2, f3, f4, f5]


def make_boom_frames():
    """24x24 4bpp underwater decoy detonation shockwave (4 frames)."""
    frames = []
    for fi in range(4):
        g = [[0] * 24 for _ in range(24)]
        cx, cy = 11.5, 11.5
        r_outer = [5.0, 8.0, 10.5, 11.5][fi]
        r_inner = [0.0, 3.0, 6.5, 9.0][fi]
        for y in range(24):
            for x in range(24):
                d = math.hypot(x - cx, y - cy)
                if r_inner <= d <= r_outer:
                    t = (d - r_inner) / max(0.5, r_outer - r_inner)
                    if fi == 0:
                        g[y][x] = 5 if d < 2.2 else (6 if d < 3.6 else 3)
                    elif fi == 1:
                        g[y][x] = 5 if t > 0.72 else (4 if t > 0.45 else (6 if t > 0.2 else 7))
                    elif fi == 2:
                        if ((x + y) & 1) == 0 or t > 0.55:
                            g[y][x] = 4 if t > 0.75 else (3 if t > 0.4 else 2)
                    else:
                        if ((x * 3 + y * 5) & 3) == 0:
                            g[y][x] = 3 if t > 0.5 else 1
        frames.append(g)
    return frames


def main():
    IMG.mkdir(parents=True, exist_ok=True)
    GEN.mkdir(parents=True, exist_ok=True)

    # 1. Palettes binary
    pal_names = list(PALETTES.keys())
    pal_bin = bytearray()
    for name in pal_names:
        cols = PALETTES[name]
        assert len(cols) == 16, f"{name} must have 16 colors"
        for idx, (r, g, b) in enumerate(cols):
            opaque = (idx != 0) or (name in OPAQUE_ZERO_PALS)
            pal_bin += struct.pack("<H", rgb555_a(r, g, b, opaque=opaque))
    (IMG / "palettes.bin").write_bytes(pal_bin)

    # 2. Cave tileset
    cave_tiles = make_cave_tiles()
    write_indexed_png(IMG / "tiles_cave.png", hstack_frames(cave_tiles), PALETTES["PAL_CAVE_SHALLOW"])

    # 3. UI/Font/HUD/Logo tileset
    ui_tiles, ui_ids, logo_map = make_ui_tiles()
    write_indexed_png(IMG / "tiles_ui.png", hstack_frames(ui_tiles), PALETTES["PAL_HUD"])

    # 4. Sprite sheets
    sheets = [
        ("sub",    20, 12, make_sub_frames(),    "PAL_SUB"),
        ("hunter", 20, 12, make_hunter_frames(), "PAL_HUNTER"),
        ("gem",    12, 12, make_gem_frames(),    "PAL_GEM"),
        ("decoy",  12, 12, make_decoy_frames(),  "PAL_DECOY"),
        ("fx",      8,  8, make_fx_frames(),     "PAL_PING_GREEN"),
        ("boom",   24, 24, make_boom_frames(),   "PAL_PING_CYAN"),
    ]
    for name, w, h, frames, pal_name in sheets:
        write_indexed_png(IMG / f"{name}.png", hstack_frames(frames), PALETTES[pal_name])

    # 5. Emit src/gen/assets.h
    lines = [
        "/* Generated by tools/gen_art.py — do not edit by hand. */",
        "#ifndef ASSETS_H",
        "#define ASSETS_H",
        "",
        "#include <stdint.h>",
        "",
        "/* Palette indices */",
    ]
    for i, name in enumerate(pal_names):
        lines.append(f"#define {name:<18s} {i}u")
    lines.append(f"#define {'PAL_COUNT':<18s} {len(pal_names)}u")
    lines.append("")

    lines.append("/* Cave tileset (8x8 4bpp) */")
    lines.append(f"#define TILES_CAVE_COUNT       {len(cave_tiles)}u")
    lines.append(f"#define TILES_CAVE_TOTAL_BYTES {len(cave_tiles) * 32}u")
    lines.append("#define CAVE_SCOPE_BASE        96u")
    lines.append("")

    lines.append("/* UI, Custom 4bpp Font, HUD, Chart & Logo tileset (8x8 4bpp) */")
    lines.append(f"#define TILES_UI_COUNT         {len(ui_tiles)}u")
    lines.append(f"#define TILES_UI_TOTAL_BYTES   {len(ui_tiles) * 32}u")
    for k, v in ui_ids.items():
        lines.append(f"#define {k:<18s} {v}u")
    lines.append("")

    lines.append("/* Sprite sheets (4bpp) */")
    for name, w, h, frames, _ in sheets:
        up = name.upper()
        fbytes = (w * h) // 2
        tbytes = fbytes * len(frames)
        lines.append(f"#define {up}_W           {w}u")
        lines.append(f"#define {up}_H           {h}u")
        lines.append(f"#define {up}_FRAMES      {len(frames)}u")
        lines.append(f"#define {up}_FRAME_BYTES {fbytes}u")
        lines.append(f"#define {up}_TOTAL_BYTES {tbytes}u")
    lines.append("")

    lines.append("/* Giant 4bpp scanline SONAR logo tilemap (32x5 tiles, centered at col 4) */")
    lines.append("#define LOGO_COLS 32u")
    lines.append("#define LOGO_ROWS 5u")
    lines.append("#ifdef ASSETS_DEFINE_LOGO")
    lines.append("static const uint8_t sonar_logo_map[LOGO_ROWS][LOGO_COLS] = {")
    for row in logo_map:
        lines.append("    {" + ",".join(f"{t:3d}" for t in row) + "},")
    lines.append("};")
    lines.append("#endif")
    lines.append("")
    lines.append("#endif /* ASSETS_H */")
    lines.append("")

    (GEN / "assets.h").write_text("\n".join(lines))
    print(
        f"gen_art: {len(pal_names)} palettes ({len(pal_bin)}B), "
        f"{len(cave_tiles)} cave tiles ({len(cave_tiles)*32}B), "
        f"{len(ui_tiles)} UI/font/logo tiles ({len(ui_tiles)*32}B), "
        f"{len(sheets)} sprite sheets"
    )


if __name__ == "__main__":
    main()
