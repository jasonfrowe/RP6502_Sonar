#!/usr/bin/env python3
"""Generate OPL2 FM sound effects for Sonar (RP6502).

Uses OPL2 channel 7 (sub / prizes / decoys / UI) and channel 8 (hunter / impacts).
Channel 6 is reserved for live distance-pitched cave echoes, chase clicks, bubbles,
and low-air pips driven directly from sfx.c.

Writes:
  music/sfx.bin      packed SFX stream blob loaded into XRAM_SFX_DATA
  src/gen/sfx_ids.h  SFX IDs and byte offsets
"""

from __future__ import annotations

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VGM_RATE = 44100
OPL_RATE = 49716.0
MOD = {7: 0x11, 8: 0x12}
CAR = {7: 0x14, 8: 0x15}


def fnum_block(hz: float):
    for block in range(8):
        f = round(hz * (2 ** (20 - block)) / OPL_RATE)
        if 0 < f <= 1023:
            return f, block
    return 1023, 7


class Sfx:
    def __init__(self, ch: int):
        self.ch = ch
        self.ev = []

    def w(self, reg: int, val: int):
        self.ev.append((reg, val & 0xFF, 0))

    def patch(
        self,
        mod_mult=1, mod_tl=0, mod_ar=15, mod_dr=8, mod_sl=0, mod_rr=8, mod_wave=0,
        car_mult=1, car_tl=0, car_ar=15, car_dr=8, car_sl=0, car_rr=8, car_wave=0,
        feedback=0, connection=0, sustain=1,
    ):
        m, c = MOD[self.ch], CAR[self.ch]
        self.w(0x20 + m, (sustain << 5) | mod_mult)
        self.w(0x20 + c, (sustain << 5) | car_mult)
        self.w(0x40 + m, mod_tl)
        self.w(0x40 + c, car_tl)
        self.w(0x60 + m, (mod_ar << 4) | mod_dr)
        self.w(0x60 + c, (car_ar << 4) | car_dr)
        self.w(0x80 + m, (mod_sl << 4) | mod_rr)
        self.w(0x80 + c, (car_sl << 4) | car_rr)
        self.w(0xE0 + m, mod_wave)
        self.w(0xE0 + c, car_wave)
        self.w(0xC0 + self.ch, (feedback << 1) | connection)
        return self

    def on(self, hz: float):
        f, b = fnum_block(hz)
        self.w(0xA0 + self.ch, f & 0xFF)
        self.w(0xB0 + self.ch, 0x20 | (b << 2) | (f >> 8))
        return self

    def off(self):
        self.w(0xB0 + self.ch, 0)
        return self

    def wait(self, ms: float):
        n = round(ms * VGM_RATE / 1000.0)
        if n > 0 and self.ev:
            r, v, w = self.ev[-1]
            self.ev[-1] = (r, v, w + n)
        return self

    def sweep(self, a: float, b: float, ms: float, steps: int = 8):
        for i in range(steps + 1):
            self.on(a + (b - a) * i / steps)
            if i < steps:
                self.wait(ms / steps)
        return self

    def boom(self, a: float, b: float, ms: float, steps: int, tl0: int, tl1: int):
        for i in range(steps + 1):
            t = i / steps
            self.w(0x40 + MOD[self.ch], round(tl0 + (tl1 - tl0) * t))
            self.on(a + (b - a) * t)
            if i < steps:
                self.wait(ms / steps)
        return self

    def stream(self) -> bytes:
        out = bytearray()
        for r, v, w in self.ev:
            out += bytes([0x5A, r, v])
            while w > 0:
                n = min(w, 0xFFFF)
                out += bytes([0x61]) + struct.pack("<H", n)
                w -= n
        out.append(0x66)
        return bytes(out)


def build_effects():
    fx = {}

    # --- Channel 7: Player submarine, decoys, prizes, UI ---

    # 0. Submarine sonar ping: pure crystalline underwater bell-ping with gentle resonant tail
    s = Sfx(7).patch(
        mod_mult=2, mod_tl=30, mod_ar=15, mod_dr=7, mod_sl=8, mod_rr=5,
        car_mult=1, car_tl=4, car_ar=15, car_dr=5, car_sl=7, car_rr=4,
        feedback=0, sustain=0,
    )
    s.on(1320).wait(260).off()
    fx["SFX_PING"] = s

    # 1. Decoy dropped: mechanical clunk + arming chirp
    s = Sfx(7).patch(
        mod_mult=2, mod_tl=20, mod_ar=15, mod_dr=10, mod_sl=8, mod_rr=8,
        car_mult=1, car_tl=8, car_ar=15, car_dr=9, car_sl=8, car_rr=8,
        feedback=2, sustain=0,
    )
    s.on(360).wait(45).on(780).wait(70).off()
    fx["SFX_DECOY_DROP"] = s

    # 2. Decoy sonar ping: brighter higher-pitched electric cyan pulse
    s = Sfx(7).patch(
        mod_mult=3, mod_tl=26, mod_ar=15, mod_dr=8, mod_sl=8, mod_rr=6,
        car_mult=1, car_tl=8, car_ar=15, car_dr=6, car_sl=7, car_rr=5,
        feedback=0, sustain=0,
    )
    s.on(1760).wait(170).off()
    fx["SFX_DECOY_PING"] = s

    # 3. Prize glint (ring hits gem): delicate shimmering ting
    s = Sfx(7).patch(
        mod_mult=4, mod_tl=28, mod_ar=15, mod_dr=11, mod_sl=10, mod_rr=8,
        car_mult=2, car_tl=10, car_ar=15, car_dr=9, car_sl=9, car_rr=7,
        feedback=0, sustain=0,
    )
    s.on(1568).wait(95).off()
    fx["SFX_PRIZE_GLINT"] = s

    # 4. Prize collected: warm rising golden arpeggio
    s = Sfx(7).patch(
        mod_mult=2, mod_tl=26, mod_ar=15, mod_dr=8, mod_sl=6, mod_rr=7,
        car_mult=1, car_tl=6, car_ar=15, car_dr=7, car_sl=5, car_rr=7,
        feedback=1, sustain=0,
    )
    s.on(587).wait(48).on(740).wait(48).on(880).wait(48).on(1175).wait(130).off()
    fx["SFX_PRIZE_GET"] = s

    # 5. Prizes banked at surface: bright buoyant chord chime
    s = Sfx(7).patch(
        mod_mult=2, mod_tl=24, mod_ar=15, mod_dr=6, mod_sl=4, mod_rr=6,
        car_mult=1, car_tl=5, car_ar=15, car_dr=5, car_sl=4, car_rr=6,
        feedback=1, sustain=0,
    )
    s.on(523).wait(55).on(659).wait(55).on(784).wait(55).on(1046).wait(70).on(1318).wait(180).off()
    fx["SFX_PRIZE_HOME"] = s

    # 6. Victory fanfare (all 40 prizes home)
    s = Sfx(7).patch(
        mod_mult=2, mod_tl=22, mod_ar=15, mod_dr=5, mod_sl=3, mod_rr=5,
        car_mult=1, car_tl=4, car_ar=15, car_dr=5, car_sl=3, car_rr=5,
        feedback=2, sustain=1,
    )
    s.on(587).wait(90).on(740).wait(90).on(880).wait(90).on(1175).wait(140).on(1480).wait(320).off()
    fx["SFX_VICTORY"] = s

    # 7. UI / cave digit tick
    s = Sfx(7).patch(
        mod_mult=1, mod_tl=34, mod_ar=15, mod_dr=13, mod_sl=12, mod_rr=12,
        car_mult=1, car_tl=12, car_ar=15, car_dr=12, car_sl=12, car_rr=12,
        sustain=0,
    )
    s.on(920).wait(25).off()
    fx["SFX_MENU_TICK"] = s

    # --- Channel 8: Hunter, impacts, alarms ---

    # 8. Hunter ping from another screen: faint haunting low "bwoooong"
    s = Sfx(8).patch(
        mod_mult=1, mod_tl=26, mod_ar=12, mod_dr=5, mod_sl=6, mod_rr=4,
        car_mult=1, car_tl=15, car_ar=12, car_dr=4, car_sl=5, car_rr=4,
        feedback=1, sustain=0,
    )
    s.sweep(235, 185, 360, 8).off()
    fx["SFX_HPING_FAR"] = s

    # 9. Hunter ping in sub's screen: loud menacing resonant "BWOOOONG!"
    s = Sfx(8).patch(
        mod_mult=1, mod_tl=16, mod_ar=14, mod_dr=5, mod_sl=5, mod_rr=4,
        car_mult=1, car_tl=4, car_ar=14, car_dr=4, car_sl=4, car_rr=4,
        feedback=3, sustain=0,
    )
    s.sweep(270, 195, 420, 10).off()
    fx["SFX_HPING_NEAR"] = s

    # 10. Hunter discovery sting (found you / first contact!)
    s = Sfx(8).patch(
        mod_mult=3, mod_tl=10, mod_ar=15, mod_dr=6, mod_sl=4, mod_rr=6,
        car_mult=1, car_tl=4, car_ar=15, car_dr=5, car_sl=4, car_rr=6,
        feedback=5, sustain=0,
    )
    s.sweep(720, 190, 260, 10).off()
    fx["SFX_STING"] = s

    # 11. Dread rumble (hunter entered your screen)
    s = Sfx(8).patch(
        mod_mult=1, mod_tl=8, mod_ar=8, mod_dr=4, mod_sl=5, mod_rr=4,
        car_mult=1, car_tl=8, car_ar=8, car_dr=4, car_sl=5, car_rr=4,
        feedback=6, sustain=0,
    )
    s.sweep(95, 58, 420, 8).off()
    fx["SFX_DREAD"] = s

    # 12. Decoy destroys hunter: deep underwater concussion boom
    s = Sfx(8).patch(
        mod_mult=2, mod_tl=4, mod_ar=15, mod_dr=5, mod_sl=5, mod_rr=5,
        car_mult=1, car_tl=3, car_ar=15, car_dr=5, car_sl=5, car_rr=5,
        feedback=7, sustain=0,
    )
    s.boom(240, 42, 340, 12, 4, 34).off()
    fx["SFX_BOOM"] = s

    # 13. Caught / Out of air dive over
    s = Sfx(8).patch(
        mod_mult=3, mod_tl=6, mod_ar=15, mod_dr=5, mod_sl=4, mod_rr=5,
        car_mult=1, car_tl=3, car_ar=15, car_dr=4, car_sl=4, car_rr=5,
        feedback=6, sustain=0,
    )
    s.boom(420, 52, 460, 14, 6, 32).off()
    fx["SFX_CAUGHT"] = s

    # 14. Hull bump against rock (soft muffled thud)
    s = Sfx(8).patch(
        mod_mult=1, mod_tl=18, mod_ar=15, mod_dr=12, mod_sl=12, mod_rr=12,
        car_mult=1, car_tl=14, car_ar=15, car_dr=12, car_sl=12, car_rr=12,
        feedback=3, sustain=0,
    )
    s.sweep(130, 62, 55, 4).off()
    fx["SFX_BUMP"] = s

    return fx


def main():
    fx = build_effects()
    blob = bytearray()
    offsets = []
    for name, s in fx.items():
        offsets.append((name, len(blob)))
        blob += s.stream()

    (ROOT / "music").mkdir(exist_ok=True)
    (ROOT / "src" / "gen").mkdir(parents=True, exist_ok=True)
    (ROOT / "music" / "sfx.bin").write_bytes(blob)

    lines = [
        "/* Generated by tools/gen_sfx.py — do not edit by hand. */",
        "#ifndef SFX_IDS_H",
        "#define SFX_IDS_H",
        "",
        f"#define SFX_BLOB_SIZE {len(blob)}u",
        "",
    ]
    for i, (name, _) in enumerate(offsets):
        lines.append(f"#define {name:<18s} {i}u")
    lines += [
        f"#define {'SFX_COUNT':<18s} {len(offsets)}u",
        "",
        "#ifdef SFX_OFFSETS",
        "static const uint16_t sfx_offsets[SFX_COUNT] = {",
    ]
    for name, off in offsets:
        lines.append(f"    {off:4d}u, /* {name} */")
    lines += [
        "};",
        "#endif",
        "",
        "#endif /* SFX_IDS_H */",
        "",
    ]
    (ROOT / "src" / "gen" / "sfx_ids.h").write_text("\n".join(lines))
    print(f"gen_sfx: music/sfx.bin ({len(blob)} bytes, {len(offsets)} effects)")


if __name__ == "__main__":
    main()
