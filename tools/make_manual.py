#!/usr/bin/env python3
"""Build the RP6502 Sonar 5x7 pocket manual: screenshots, sprites, cover art, and PDF.

Usage:
    python3 tools/make_manual.py              # extract sprites, cover art, and print PDF
    python3 tools/make_manual.py --shots      # also capture all screenshots via rp6502-emu
    python3 tools/make_manual.py --no-pdf     # generate images only (skip Chrome PDF print)

Pure Python 3 standard library (no Pillow required). Uses Google Chrome headless for PDF.
"""

from __future__ import annotations

import argparse
import math
import random
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build" / "llvm-mos" / "release" / "RP6502_Sonar"
ROM = BUILD / "RP6502_Sonar.rp6502"
EMU = BUILD / "rp6502-emu"
ART = ROOT / "images"
MAN = ROOT / "docs" / "manual"
IMG = MAN / "img"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


# ---------------------------------------------------------------------------
# Pure-Python PNG reader/writer (supports 8-bit indexed, RGB, RGBA)
# ---------------------------------------------------------------------------

def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def read_png_rgba(path: Path) -> tuple[int, int, bytearray]:
    """Read an 8-bit indexed, RGB, or RGBA PNG into (w, h, rgba_bytes)."""
    raw = Path(path).read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n", f"Not a PNG: {path}"
    pos = 8
    w = h = bpp = ctype = 0
    plte = None
    trns = None
    idat = bytearray()
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        tag = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            w, h, bpp, ctype = struct.unpack(">IIBB", data[:10])
        elif tag == b"PLTE":
            plte = [tuple(data[i:i + 3]) for i in range(0, len(data), 3)]
        elif tag == b"tRNS":
            trns = list(data)
        elif tag == b"IDAT":
            idat.extend(data)
        elif tag == b"IEND":
            break

    assert bpp == 8, f"Unsupported bit depth {bpp} in {path}"
    ch = {2: 3, 3: 1, 6: 4}[ctype]
    stride = w * ch
    dec = zlib.decompress(bytes(idat))
    rows = []
    prev = bytearray(stride)
    idx = 0
    for _ in range(h):
        flt = dec[idx]
        idx += 1
        cur = bytearray(dec[idx:idx + stride])
        idx += stride
        if flt == 1:
            for i in range(ch, stride):
                cur[i] = (cur[i] + cur[i - ch]) & 0xFF
        elif flt == 2:
            for i in range(stride):
                cur[i] = (cur[i] + prev[i]) & 0xFF
        elif flt == 3:
            for i in range(stride):
                a = cur[i - ch] if i >= ch else 0
                cur[i] = (cur[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif flt == 4:
            for i in range(stride):
                a = cur[i - ch] if i >= ch else 0
                b = prev[i]
                c = prev[i - ch] if i >= ch else 0
                cur[i] = (cur[i] + _paeth(a, b, c)) & 0xFF
        rows.append(cur)
        prev = cur

    out = bytearray(w * h * 4)
    o = 0
    if ctype == 3:
        assert plte is not None
        for row in rows:
            for p in row:
                r, g, b = plte[p]
                a = trns[p] if (trns is not None and p < len(trns)) else (0 if p == 0 else 255)
                out[o:o + 4] = bytes((r, g, b, a))
                o += 4
    elif ctype == 2:
        for row in rows:
            for x in range(0, stride, 3):
                out[o:o + 4] = bytes((row[x], row[x + 1], row[x + 2], 255))
                o += 4
    elif ctype == 6:
        for row in rows:
            out[o:o + stride] = row
            o += stride
    return w, h, out


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png_rgba(path: Path, w: int, h: int, rgba: bytearray | bytes) -> None:
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)
        raw.extend(rgba[y * stride:(y + 1) * stride])
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + _chunk(b"IEND", b"")
    Path(path).write_bytes(png)


def crop_rgba(w: int, h: int, rgba: bytearray, x0: int, y0: int, cw: int, ch: int) -> tuple[int, int, bytearray]:
    out = bytearray(cw * ch * 4)
    for y in range(ch):
        src = ((y0 + y) * w + x0) * 4
        dst = y * cw * 4
        out[dst:dst + cw * 4] = rgba[src:src + cw * 4]
    return cw, ch, out


def scale_rgba(w: int, h: int, rgba: bytearray, k: int) -> tuple[int, int, bytearray]:
    nw, nh = w * k, h * k
    out = bytearray(nw * nh * 4)
    for y in range(h):
        row = bytearray(nw * 4)
        for x in range(w):
            px = rgba[(y * w + x) * 4:(y * w + x + 1) * 4]
            for dx in range(k):
                pos = (x * k + dx) * 4
                row[pos:pos + 4] = px
        for dy in range(k):
            dst = (y * k + dy) * nw * 4
            out[dst:dst + nw * 4] = row
    return nw, nh, out


def blit_rgba(dw: int, dh: int, dst: bytearray, sw: int, sh: int, src: bytearray, dx: int, dy: int, hflip: bool = False) -> None:
    for y in range(sh):
        ty = dy + y
        if ty < 0 or ty >= dh:
            continue
        for x in range(sw):
            tx = dx + x
            if tx < 0 or tx >= dw:
                continue
            sx = (sw - 1 - x) if hflip else x
            si = (y * sw + sx) * 4
            if src[si + 3] == 0:
                continue
            di = (ty * dw + tx) * 4
            dst[di:di + 4] = src[si:si + 4]


# ---------------------------------------------------------------------------
# 1. Capture live screenshots from rp6502-emu
# ---------------------------------------------------------------------------

def run_emu(script: str, save_file: Path | None = None, seed: int = 42) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(script)
        spath = Path(f.name)
    cmd = [str(EMU), str(ROM), "--mute", "--memseed", str(seed), "--script", str(spath)]
    if save_file is not None:
        cmd += ["--save-file", str(save_file)]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    finally:
        spath.unlink(missing_ok=True)


def capture_shots() -> None:
    print("Capturing manual screenshots via rp6502-emu...")
    with tempfile.TemporaryDirectory() as td:
        sav = Path(td) / "sonar.sav"

        # 1. Title, Surface, Glow (engine lighting wall), Prize, Quit, Chart, Ending
        run_emu(
            f"""
# Title screen mid-ping (both gem & hunter lit inside sonar ring)
run 48
shot "{IMG}/title.png"

# Select Cave 0427 and dive
press right
run 2
release right
run 6
press z
run 2
release z
run 35

# Surface ping in Sector J0
press z
run 2
release z
run 22
shot "{IMG}/surface.png"

# Swim into left wall without pinging so silent engine glow lights the rock beside the sub
run 140
press left
run 38
shot "{IMG}/glow_full.png"
release left

# Swim into middle of chamber, ping, and display a glinting prize + fully lit phosphor cave!
press right
run 28
release right
press down
run 32
release down
poke (g_son + 874) 216 0
poke (g_son + 882) 104 0
poke (g_son + 890) 90
press z
run 2
release z
run 36
shot "{IMG}/prize.png"

# Open riveted Quit Confirmation modal
press p
run 2
release p
run 8
shot "{IMG}/quit.png"
press n
run 2
release n
run 6

# Mark a realistic explored cave cluster and open the Sonar Sector Chart
poke (g_world + 605 + 8) 1
poke (g_world + 605 + 7) 1
poke (g_world + 605 + 19) 1
poke (g_world + 605 + 18) 1
poke (g_world + 605 + 17) 1
poke (g_world + 605 + 29) 1
poke (g_world + 605 + 28) 1
poke (g_world + 705 + 19) 1
poke (g_world + 705 + 29) 1
poke (g_world + 805 + 7) 1
poke (g_world + 805 + 17) 1
poke (g_world + 905) 8
press tab
run 2
release tab
run 10
shot "{IMG}/chart.png"
press tab
run 2
release tab
run 6

# Finale screen (caught / out of air summary)
poke (g_son + 18) 14
poke (g_son + 27) 1
poke (g_son + 28) 1
run 190
shot "{IMG}/ending.png"
""",
            save_file=sav,
            seed=42,
        )

        # 2. Hunter contact + Decoy cyan wavefront + Off-screen bearing pips
        run_emu(
            f"""
run 20
press right
run 2
release right
run 6
press z
run 2
release z
run 35
press down
run 34
release down
# Place hunter in open water in J0 and ping -> Hunter + lit cavern!
poke (g_hun + 0) (380 & 255)
poke (g_hun + 1) (380 >> 8)
poke (g_hun + 2) 12
poke (g_hun + 3) 255
poke (g_hun + 4) 0
press z
run 2
release z
run 22
shot "{IMG}/hunter.png"

# Drop decoy (X), swim up clear, wait for cyan decoy ring!
press x
run 2
release x
press up
run 32
release up
run 24
shot "{IMG}/decoy.png"

# Let hunter hit decoy & respawn far off, then trigger bearing pips (3 crimson dots)
run 90
# Place bearing pips neatly pointing lower-right from sub
# g_hun.b_t @ +34, b_n @ +35, b_x[4] @ +36..43, b_y[4] @ +44..51 (verify: wx(2)+wy(1)+dir(1)+prog(1)+speed(1)+state(1)+face(1)+scr(1)+lx(1)+ly(1)+x(2)+y(2)+dcx(1)+dcy(1)+onscr(1)+blip_x(2)+blip_y(2)+blip_t(1)+blip_f(1)+seen(1)+pstep(1)+eng_t(1)+ptimer(2)+pings(1)+last_scr(1)+psnd(1)+b_ang(1) = 33 -> b_t @ 33!)
poke (g_hun + 33) 80
poke (g_hun + 34) 3
poke (g_hun + 35) 124 0 132 0 140 0
poke (g_hun + 43) 56 0 64 0 72 0
press z
run 2
release z
run 16
shot "{IMG}/bearing.png"
""",
            save_file=sav,
            seed=42,
        )

        # 3. Air pocket glowing in cyan under cave ceiling (light a pocket in J0 or swim into J1)
        run_emu(
            f"""
run 20
press right
run 2
release right
run 6
press z
run 2
release z
run 35
press down
run 34
release down
# Paint a glowing cyan air pocket (SH_AIR=23 -> 23*4+3 = 95) right under the upper-right rock ceiling in cave_map
poke (cave_map + 12*40 + 21) 95 95 95
poke (g_son + 27) 140
press z
run 2
release z
run 34
shot "{IMG}/pocket.png"
""",
            save_file=sav,
            seed=42,
        )

    # Crop 2x HUD strips (top telemetry bar y=0..24, bottom console y=208..240)
    w, h, rgba = read_png_rgba(IMG / "prize.png")
    cw, ch, htop = crop_rgba(w, h, rgba, 0, 0, w, 24)
    sw, sh, htop2 = scale_rgba(cw, ch, htop, 2)
    write_png_rgba(IMG / "hud_top.png", sw, sh, htop2)

    cw, ch, hbot = crop_rgba(w, h, rgba, 0, h - 32, w, 32)
    sw, sh, hbot2 = scale_rgba(cw, ch, hbot, 2)
    write_png_rgba(IMG / "hud_bot.png", sw, sh, hbot2)

    # Zoomed 2x crop around the submarine pushing into the left wall with engine glow
    w, h, rgba = read_png_rgba(IMG / "glow_full.png")
    cw, ch, gz = crop_rgba(w, h, rgba, 20, 28, 128, 84)
    sw, sh, gz2 = scale_rgba(cw, ch, gz, 2)
    write_png_rgba(IMG / "glow_zoom.png", sw, sh, gz2)
    (IMG / "glow_full.png").unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# 2. Extract crisp 4x sprite cutouts from images/*.png
# ---------------------------------------------------------------------------

def extract_sprites() -> None:
    print("Extracting crisp 4x sprite cutouts...")
    cuts = [
        ("sub.png",    20, 12, 0, "spr_sub.png"),
        ("hunter.png", 20, 12, 0, "spr_hunter.png"),
        ("gem.png",    12, 12, 0, "spr_gem.png"),
        ("decoy.png",  12, 12, 2, "spr_decoy.png"),
        ("boom.png",   24, 24, 1, "spr_boom.png"),
    ]
    for src_name, fw, fh, frame_idx, out_name in cuts:
        w, h, rgba = read_png_rgba(ART / src_name)
        cw, ch, sub = crop_rgba(w, h, rgba, frame_idx * fw, 0, fw, fh)
        sw, sh, big = scale_rgba(cw, ch, sub, 4)
        write_png_rgba(IMG / out_name, sw, sh, big)

    # Crimson hunter bearing pip (frame 2 of fx.png, remapped from green to PAL_PING_RED)
    w, h, rgba = read_png_rgba(ART / "fx.png")
    cw, ch, pip = crop_rgba(w, h, rgba, 2 * 8, 0, 8, 8)
    for i in range(0, len(pip), 4):
        if pip[i + 3] > 0:
            r, g, b = pip[i], pip[i + 1], pip[i + 2]
            pip[i], pip[i + 1], pip[i + 2] = g, min(255, int(r * 0.55)), min(255, int(b * 0.65))
    sw, sh, big = scale_rgba(cw, ch, pip, 5)
    write_png_rgba(IMG / "spr_pip.png", sw, sh, big)

    # Bright electric-cyan air pocket strip (3 tiles wide of tile 95 from tiles_cave.png)
    w, h, rgba = read_png_rgba(ART / "tiles_cave.png")
    tw, th, tile = crop_rgba(w, h, rgba, 95 * 8, 0, 8, 8)
    strip = bytearray(24 * 8 * 4)
    for k in range(3):
        blit_rgba(24, 8, strip, tw, th, tile, k * 8, 0)
    sw, sh, big = scale_rgba(24, 8, strip, 4)
    write_png_rgba(IMG / "spr_air.png", sw, sh, big)


# ---------------------------------------------------------------------------
# 3. Compose dramatic pixel-art Cover Scene (240x128 -> 480x256)
# ---------------------------------------------------------------------------

def make_cover() -> None:
    print("Composing pixel-art cover artwork...")
    W, H = 240, 128
    buf = bytearray(W * H * 4)

    # Deep abyssal ocean gradient + subtle sonar scope rings
    cx, cy = 84, 62
    for y in range(H):
        for x in range(W):
            dx, dy = x - cx, y - cy
            d = math.hypot(dx, dy)
            r = 2
            g = 10 + (y // 16)
            b = 14 + (y // 10)
            # Subtle concentric radar scope rings
            if any(abs(d - rad) < 0.7 for rad in (26, 52, 78, 104)):
                g = min(255, g + 18)
                b = min(255, b + 12)
            # Crosshair hairlines
            if x == cx or y == cy:
                if (x + y) % 3 == 0:
                    g = min(255, g + 14)
            i = (y * W + x) * 4
            buf[i:i + 4] = bytes((r, g, b, 255))

    # Glowing phosphor green jagged cave ceiling & floor silhouettes
    rng = random.Random(427)
    ceil_h = [16] * W
    floor_y = [H - 18] * W
    for x in range(W):
        c_val = 14 + int(7 * math.sin(x * 0.055) + 4 * math.cos(x * 0.14))
        f_val = H - 15 - int(8 * math.sin(x * 0.048 + 1.2) + 4 * math.cos(x * 0.13))
        ceil_h[x] = max(6, c_val)
        floor_y[x] = min(H - 6, f_val)

    for x in range(W):
        ch = ceil_h[x]
        fy = floor_y[x]
        # Ceiling rock (dark interior + glowing phosphor green rim!)
        for y in range(ch):
            dist_edge = ch - 1 - y
            if dist_edge == 0:
                col = (196, 255, 212)
            elif dist_edge == 1:
                col = (56, 224, 112)
            elif dist_edge <= 3:
                col = (18, 118, 60)
            elif dist_edge <= 6 and ((x + y) & 1 == 0):
                col = (8, 52, 30)
            else:
                col = (3, 14, 10)
            buf[(y * W + x) * 4:(y * W + x) * 4 + 4] = bytes((*col, 255))

        # Floor rock (glowing phosphor rim + dark cavern depth)
        for y in range(fy, H):
            dist_edge = y - fy
            if dist_edge == 0:
                col = (196, 255, 212)
            elif dist_edge == 1:
                col = (56, 224, 112)
            elif dist_edge <= 3:
                col = (18, 118, 60)
            elif dist_edge <= 6 and ((x + y) & 1 == 0):
                col = (8, 52, 30)
            else:
                col = (3, 14, 10)
            buf[(y * W + x) * 4:(y * W + x) * 4 + 4] = bytes((*col, 255))

    # Expanding sonar ping ring sparks around explorer sub at (cx, cy)
    for k in range(28):
        ang = k * (2.0 * math.pi / 28.0) + 0.12
        px = int(round(cx + math.cos(ang) * 46))
        py = int(round(cy + math.sin(ang) * 40))
        if ceil_h[max(0, min(W - 1, px))] + 2 < py < floor_y[max(0, min(W - 1, px))] - 2:
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    tx, ty = px + dx, py + dy
                    if 0 <= tx < W and 0 <= ty < H:
                        if dx == 0 and dy == 0:
                            col = (240, 255, 245)
                        elif abs(dx) + abs(dy) == 1:
                            col = (64, 240, 128)
                        else:
                            continue
                        buf[(ty * W + tx) * 4:(ty * W + tx) * 4 + 4] = bytes((*col, 255))

    def load_frame(name: str, fw: int, fh: int, idx: int, k: int = 1):
        w, h, rgba = read_png_rgba(ART / name)
        cw, ch, sub = crop_rgba(w, h, rgba, idx * fw, 0, fw, fh)
        return scale_rgba(cw, ch, sub, k) if k > 1 else (cw, ch, sub)

    # Explorer Submarine (hero, 2x crisp pixel art on left-center)
    sw, sh, s = load_frame("sub.png", 20, 12, 0, 2)
    blit_rgba(W, H, buf, sw, sh, s, cx - sw // 2, cy - sh // 2)

    # Rising wake bubbles behind the explorer sub
    for bx, by, r_bub in [(cx - 28, cy - 2, 1), (cx - 34, cy - 10, 2), (cx - 24, cy - 16, 1)]:
        for dy in range(-r_bub, r_bub + 1):
            for dx in range(-r_bub, r_bub + 1):
                if dx * dx + dy * dy <= r_bub * r_bub:
                    tx, ty = bx + dx, by + dy
                    if 0 <= tx < W and 0 <= ty < H:
                        col = (180, 248, 255) if dx <= 0 and dy <= 0 else (48, 176, 224)
                        buf[(ty * W + tx) * 4:(ty * W + tx) * 4 + 4] = bytes((*col, 255))

    # Sparkling Gold Prize tucked near the cavern floor on the left-bottom
    sw, sh, s = load_frame("gem.png", 12, 12, 0, 1)
    blit_rgba(W, H, buf, sw, sh, s, 26, 78)

    # Pulsing Cyan Decoy beacon mid-right
    sw, sh, s = load_frame("decoy.png", 12, 12, 2, 1)
    blit_rgba(W, H, buf, sw, sh, s, 140, 82)

    # Menacing Crimson Hunter Submarine prowling in the dark on the right (facing left, 2x!)
    sw, sh, s = load_frame("hunter.png", 20, 12, 0, 2)
    blit_rgba(W, H, buf, sw, sh, s, 168, 42, hflip=True)

    # Crimson hunter sonar sparks radiating faintly from the hunter
    hx, hy = 188, 54
    for k in range(16):
        ang = k * (2.0 * math.pi / 16.0)
        px = int(round(hx + math.cos(ang) * 28))
        py = int(round(hy + math.sin(ang) * 22))
        if 4 <= px < W - 4 and 4 <= py < H - 4:
            if ceil_h[px] + 2 < py < floor_y[px] - 2:
                buf[(py * W + px) * 4:(py * W + px) * 4 + 4] = bytes((255, 84, 96, 255))

    bw, bh, big = scale_rgba(W, H, buf, 2)
    write_png_rgba(IMG / "cover.png", bw, bh, big)


# ---------------------------------------------------------------------------
# 4. Print 5x7 PDF via Chrome Headless
# ---------------------------------------------------------------------------

def build_pdf() -> None:
    html = MAN / "manual.html"
    out = MAN / "Sonar_RP6502_Manual_5x7.pdf"
    print(f"Printing {out.relative_to(ROOT)} via headless Chrome...")
    subprocess.run(
        [
            CHROME,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=4000",
            f"--print-to-pdf={out}",
            html.as_uri(),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"Created {out.relative_to(ROOT)} ({out.stat().st_size:,} bytes)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build RP6502 Sonar 5x7 manual assets and PDF.")
    ap.add_argument("--shots", action="store_true", help="capture fresh screenshots via rp6502-emu")
    ap.add_argument("--no-pdf", action="store_true", help="skip Chrome PDF generation")
    args = ap.parse_args()

    IMG.mkdir(parents=True, exist_ok=True)
    if args.shots:
        capture_shots()
    extract_sprites()
    make_cover()
    if not args.no_pdf:
        build_pdf()


if __name__ == "__main__":
    main()
