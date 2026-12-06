#!/usr/bin/env python3
"""Generate looping OPL2 VGM music tracks for Sonar (RP6502).

Uses OPL2 channels 0-5 mapped to match Sonar's dynamic voice-masking bits:
  ch 0 (bit 0x01): Lead synth
  ch 1 (bit 0x02): Bass
  ch 2 (bit 0x04): Harmony / Arp
  ch 3 (bit 0x08): Atmospheric Pad
  ch 4 (bit 0x10): Drums (Kick / Snare)
  ch 5 (bit 0x20): Hats / Sonar tick

Channels 6, 7, 8 remain free for live echoes/clicks/bubbles and FM SFX.

Writes:
  music/Title.vgm  (D minor, 88 BPM, moody underwater synthwave)
  music/Dive.vgm   (A minor, 96 BPM, hypnotic minimal underwater techno)
  music/Hunt.vgm   (E minor, 150 BPM, tense urgent drum-and-bass)
"""

from __future__ import annotations

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VGM_RATE = 44100
OPL_RATE = 49716.0

MOD_OFF = [0x00, 0x01, 0x02, 0x08, 0x09, 0x0A, 0x10, 0x11, 0x12]
CAR_OFF = [0x03, 0x04, 0x05, 0x0B, 0x0C, 0x0D, 0x13, 0x14, 0x15]

NOTE_MAP = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
    "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8,
    "A": 9, "A#": 10, "Bb": 10, "B": 11,
}


def note_hz(name: str):
    if not name or name in ("-", "."):
        return None
    if len(name) >= 3 and name[1] in ("#", "b"):
        pc = NOTE_MAP[name[:2]]
        octv = int(name[2:])
    else:
        pc = NOTE_MAP[name[0]]
        octv = int(name[1:])
    midi = (octv + 1) * 12 + pc
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def fnum_block(hz: float):
    for block in range(8):
        f = round(hz * (2 ** (20 - block)) / OPL_RATE)
        if 0 < f <= 1023:
            return f, block
    return 1023, 7


class VgmBuilder:
    def __init__(self):
        self.data = bytearray()
        self.total_samples = 0
        self.loop_pos = None
        self.loop_samples = 0
        self.w(0x01, 0x20)  # enable OPL2 waveform select

    def w(self, reg: int, val: int):
        self.data += bytes([0x5A, reg & 0xFF, val & 0xFF])

    def mark_loop(self):
        self.loop_pos = len(self.data)
        self.loop_samples = self.total_samples

    def wait_samples(self, n: int):
        self.total_samples += n
        while n > 0:
            if n == 735:
                self.data.append(0x62)
                n = 0
            elif n == 882:
                self.data.append(0x63)
                n = 0
            else:
                step = min(n, 0xFFFF)
                self.data += bytes([0x61]) + struct.pack("<H", step)
                n -= step

    def patch(
        self, ch: int,
        mod_mult=1, mod_tl=20, mod_ar=15, mod_dr=6, mod_sl=4, mod_rr=6, mod_wave=0,
        car_mult=1, car_tl=12, car_ar=15, car_dr=5, car_sl=3, car_rr=6, car_wave=0,
        feedback=2, conn=0, sustain=1,
    ):
        m, c = MOD_OFF[ch], CAR_OFF[ch]
        self.w(0x20 + m, (sustain << 5) | (mod_mult & 0x0F))
        self.w(0x20 + c, (sustain << 5) | (car_mult & 0x0F))
        self.w(0x40 + m, mod_tl & 0x3F)
        self.w(0x40 + c, car_tl & 0x3F)
        self.w(0x60 + m, ((mod_ar & 0xF) << 4) | (mod_dr & 0xF))
        self.w(0x60 + c, ((car_ar & 0xF) << 4) | (car_dr & 0xF))
        self.w(0x80 + m, ((mod_sl & 0xF) << 4) | (mod_rr & 0xF))
        self.w(0x80 + c, ((car_sl & 0xF) << 4) | (car_rr & 0xF))
        self.w(0xE0 + m, mod_wave & 3)
        self.w(0xE0 + c, car_wave & 3)
        self.w(0xC0 + ch, ((feedback & 7) << 1) | (conn & 1))

    def key_on(self, ch: int, hz: float):
        f, b = fnum_block(hz)
        self.w(0xB0 + ch, 0)
        self.w(0xA0 + ch, f & 0xFF)
        self.w(0xB0 + ch, 0x20 | (b << 2) | (f >> 8))

    def key_off(self, ch: int):
        self.w(0xB0 + ch, 0)

    def drum(self, ch: int, kind: str):
        if kind == "K":
            self.patch(
                ch, mod_mult=1, mod_tl=12, mod_ar=15, mod_dr=12, mod_sl=8, mod_rr=10,
                car_mult=1, car_tl=9, car_ar=15, car_dr=10, car_sl=12, car_rr=10,
                feedback=4, sustain=0,
            )
            self.key_on(ch, 64.0)
        elif kind == "S":
            self.patch(
                ch, mod_mult=5, mod_tl=6, mod_ar=15, mod_dr=11, mod_sl=10, mod_rr=10,
                car_mult=3, car_tl=12, car_ar=15, car_dr=11, car_sl=12, car_rr=10,
                feedback=7, mod_wave=1, sustain=0,
            )
            self.key_on(ch, 230.0)

    def hat(self, ch: int, kind: str):
        if kind == "H":
            self.patch(
                ch, mod_mult=7, mod_tl=10, mod_ar=15, mod_dr=14, mod_sl=14, mod_rr=12,
                car_mult=6, car_tl=20, car_ar=15, car_dr=14, car_sl=14, car_rr=12,
                feedback=7, mod_wave=2, sustain=0,
            )
            self.key_on(ch, 940.0)
        elif kind == "O":
            self.patch(
                ch, mod_mult=7, mod_tl=10, mod_ar=15, mod_dr=10, mod_sl=11, mod_rr=9,
                car_mult=6, car_tl=20, car_ar=15, car_dr=9, car_sl=10, car_rr=8,
                feedback=7, mod_wave=2, sustain=0,
            )
            self.key_on(ch, 880.0)

    def build_vgm(self) -> bytes:
        self.data.append(0x66)
        hdr = bytearray(0x80)
        hdr[0:4] = b"Vgm "
        struct.pack_into("<I", hdr, 0x04, 0x80 + len(self.data) - 4)
        struct.pack_into("<I", hdr, 0x08, 0x00000151)
        struct.pack_into("<I", hdr, 0x18, self.total_samples)
        if self.loop_pos is not None:
            struct.pack_into("<I", hdr, 0x1C, 0x80 + self.loop_pos - 0x1C)
            struct.pack_into("<I", hdr, 0x20, self.total_samples - self.loop_samples)
        struct.pack_into("<I", hdr, 0x24, 60)
        struct.pack_into("<I", hdr, 0x34, 0x80 - 0x34)
        struct.pack_into("<I", hdr, 0x50, 3579545)  # YM3812 clock
        return bytes(hdr) + bytes(self.data)


def s16(text: str) -> list[str]:
    toks = text.split()
    assert len(toks) == 16, f"Expected 16 steps, got {len(toks)}: {text}"
    return toks


def render_song(bpm: float, patches: dict[int, dict], patterns: list[dict]) -> bytes:
    v = VgmBuilder()
    for ch, p in patches.items():
        v.patch(ch, **p)
    v.mark_loop()
    step_samples = round(VGM_RATE * 60.0 / bpm / 4.0)
    for pat in patterns:
        for i in range(16):
            for ch, key in ((0, "lead"), (1, "bass"), (2, "harm"), (3, "pad")):
                if key in pat:
                    n = pat[key][i]
                    if n == ".":
                        v.key_off(ch)
                    elif n != "-":
                        hz = note_hz(n)
                        if hz:
                            v.key_on(ch, hz)
            if "drums" in pat:
                d = pat["drums"][i]
                if d in ("K", "S"):
                    v.drum(4, d)
            if "hats" in pat:
                h = pat["hats"][i]
                if h in ("H", "O"):
                    v.hat(5, h)
            v.wait_samples(step_samples)
    return v.build_vgm()


def build_title() -> bytes:
    """D minor atmospheric deep-sea synthwave (88 BPM)."""
    patches = {
        0: dict(mod_mult=2, mod_tl=22, mod_ar=11, mod_dr=5, mod_sl=3, mod_rr=5,
                car_mult=1, car_tl=12, car_ar=11, car_dr=4, car_sl=3, car_rr=5, feedback=2),
        1: dict(mod_mult=1, mod_tl=18, mod_ar=15, mod_dr=7, mod_sl=5, mod_rr=6,
                car_mult=1, car_tl=10, car_ar=15, car_dr=6, car_sl=4, car_rr=6, feedback=2, car_wave=1),
        2: dict(mod_mult=3, mod_tl=26, mod_ar=14, mod_dr=8, mod_sl=6, mod_rr=7,
                car_mult=1, car_tl=18, car_ar=14, car_dr=8, car_sl=6, car_rr=7, feedback=1, sustain=0),
        3: dict(mod_mult=1, mod_tl=32, mod_ar=7, mod_dr=3, mod_sl=2, mod_rr=3,
                car_mult=1, car_tl=20, car_ar=7, car_dr=3, car_sl=2, car_rr=3, feedback=0),
    }
    bars = [
        dict(
            lead=s16("D5 - - - - - F5 - A5 - - - G5 - F5 ."),
            bass=s16("D2 - - - D2 - A1 - D2 - - - D2 - C2 -"),
            harm=s16("D4 A4 F4 A4 D4 A4 F4 A4 D4 A4 F4 A4 C4 A4 F4 A4"),
            pad =s16("D3 - - - - - - - - - - - - - - -"),
            drums=s16("K - - - - - - - S - - - - - K -"),
            hats=s16("- - H - - - H - - - H - - - O -"),
        ),
        dict(
            lead=s16("E5 - - - - - C5 - A4 - - - - - - ."),
            bass=s16("Bb1 - - - Bb1 - F2 - C2 - - - C2 - G2 -"),
            harm=s16("Bb3 F4 D4 F4 Bb3 F4 D4 F4 C4 G4 E4 G4 C4 G4 E4 G4"),
            pad =s16("Bb2 - - - - - - - C3 - - - - - - -"),
            drums=s16("K - - - - - - - S - - - K - - -"),
            hats=s16("- - H - - - H - - - H - - - H -"),
        ),
        dict(
            lead=s16("F5 - - - E5 - D5 - A5 - - - G5 - E5 ."),
            bass=s16("D2 - - - D2 - A1 - G1 - - - G1 - D2 -"),
            harm=s16("D4 A4 F4 A4 D4 A4 F4 A4 G3 D4 Bb3 D4 G3 D4 Bb3 D4"),
            pad =s16("D3 - - - - - - - G2 - - - - - - -"),
            drums=s16("K - - - - - - - S - - - - - K -"),
            hats=s16("- - H - - - H - - - H - - - O -"),
        ),
        dict(
            lead=s16("D5 - - - C5 - Bb4 - A4 - - - - - - ."),
            bass=s16("A1 - - - E2 - - - A1 - - - G1 - E1 -"),
            harm=s16("A3 E4 C#4 E4 A3 E4 C#4 E4 A3 E4 C#4 E4 G3 E4 C#4 A3"),
            pad =s16("A2 - - - - - - - A2 - - - - - - -"),
            drums=s16("K - - - - - - - S - - - - - S -"),
            hats=s16("- - H - - - H - - - H - H - H -"),
        ),
    ]
    return render_song(88.0, patches, bars)


def build_dive() -> bytes:
    """A minor hypnotic underwater minimal techno (96 BPM).
    Designed for dynamic voice masking:
      Shallows (0x22): ch 1 (bass) + ch 5 (hats)
      Mid      (0x3A): + ch 3 (pad) + ch 4 (drums)
      Abyss    (0x3F): + ch 0 (lead) + ch 2 (harm)
    """
    patches = {
        0: dict(mod_mult=2, mod_tl=24, mod_ar=12, mod_dr=7, mod_sl=5, mod_rr=6,
                car_mult=1, car_tl=14, car_ar=12, car_dr=6, car_sl=4, car_rr=6, feedback=1, sustain=0),
        1: dict(mod_mult=1, mod_tl=16, mod_ar=15, mod_dr=9, mod_sl=7, mod_rr=8,
                car_mult=1, car_tl=10, car_ar=15, car_dr=8, car_sl=6, car_rr=8, feedback=2, sustain=0),
        2: dict(mod_mult=4, mod_tl=28, mod_ar=15, mod_dr=10, mod_sl=8, mod_rr=8,
                car_mult=2, car_tl=20, car_ar=15, car_dr=9, car_sl=7, car_rr=8, feedback=0, sustain=0),
        3: dict(mod_mult=1, mod_tl=34, mod_ar=6, mod_dr=2, mod_sl=2, mod_rr=3,
                car_mult=1, car_tl=21, car_ar=6, car_dr=2, car_sl=2, car_rr=3, feedback=0),
    }
    bars = [
        dict(
            lead=s16("E5 - - - - - C5 - B4 - - - - - A4 ."),
            bass=s16("A1 - - A1 - - A2 - A1 - - A1 - G1 - -"),
            harm=s16("A3 - E4 - C4 - E4 - A3 - E4 - C4 - G4 -"),
            pad =s16("A2 - - - - - - - - - - - - - - -"),
            drums=s16("K - - - - - - - K - - - S - - -"),
            hats=s16("- - H - - - H - - - H - - - H -"),
        ),
        dict(
            lead=s16("- - - - G4 - A4 - C5 - - - B4 - - ."),
            bass=s16("A1 - - A1 - - E2 - F1 - - F1 - - C2 -"),
            harm=s16("A3 - E4 - C4 - E4 - F3 - C4 - A3 - C4 -"),
            pad =s16("A2 - - - - - - - F2 - - - - - - -"),
            drums=s16("K - - - - - - - K - - - S - - -"),
            hats=s16("- - H - - - H - - - H - - - O -"),
        ),
        dict(
            lead=s16("D5 - - - C5 - - - B4 - - - G4 - - ."),
            bass=s16("D2 - - D2 - - A1 - E2 - - E2 - - B1 -"),
            harm=s16("D4 - A4 - F4 - A4 - E4 - B4 - G4 - B4 -"),
            pad =s16("D3 - - - - - - - E3 - - - - - - -"),
            drums=s16("K - - - - - - - K - - - S - - -"),
            hats=s16("- - H - - - H - - - H - - - H -"),
        ),
        dict(
            lead=s16("A4 - - - - - B4 - C5 - - - E5 - - ."),
            bass=s16("F1 - - F1 - - G1 - A1 - - A1 - E1 - -"),
            harm=s16("F3 - C4 - G3 - D4 - A3 - E4 - C4 - B3 -"),
            pad =s16("F2 - - - G2 - - - A2 - - - - - - -"),
            drums=s16("K - - - - - - K - - - - S - K -"),
            hats=s16("- - H - - - H - - - H - H - H -"),
        ),
    ]
    return render_song(96.0, patches, bars)


def build_hunt() -> bytes:
    """E minor urgent drum-and-bass chase (150 BPM).
    Designed for dynamic voice masking:
      Far   (0x32): ch 1 (bass) + ch 4 (drums) + ch 5 (hats)
      Mid   (0x36): + ch 2 (harm)
      Close (0x3F): + ch 0 (lead) + ch 3 (pad)
    """
    patches = {
        0: dict(mod_mult=3, mod_tl=12, mod_ar=15, mod_dr=8, mod_sl=3, mod_rr=8,
                car_mult=1, car_tl=9, car_ar=15, car_dr=6, car_sl=2, car_rr=8, feedback=5, car_wave=1),
        1: dict(mod_mult=1, mod_tl=10, mod_ar=15, mod_dr=10, mod_sl=6, mod_rr=9,
                car_mult=1, car_tl=7, car_ar=15, car_dr=8, car_sl=5, car_rr=9, feedback=4, car_wave=1),
        2: dict(mod_mult=2, mod_tl=18, mod_ar=15, mod_dr=10, mod_sl=7, mod_rr=9,
                car_mult=1, car_tl=14, car_ar=15, car_dr=9, car_sl=7, car_rr=9, feedback=3, sustain=0),
        3: dict(mod_mult=1, mod_tl=24, mod_ar=13, mod_dr=4, mod_sl=3, mod_rr=5,
                car_mult=1, car_tl=18, car_ar=13, car_dr=4, car_sl=3, car_rr=5, feedback=2),
    }
    bars = [
        dict(
            lead=s16("E5 - G5 - F#5 - E5 - B4 - E5 - G5 - F#5 -"),
            bass=s16("E2 E2 - E2 E1 - E2 - E2 E2 - E2 G2 - F#2 -"),
            harm=s16("E4 B4 G4 B4 E4 B4 F#4 B4 E4 B4 G4 B4 D4 A4 F#4 A4"),
            pad =s16("E3 - - - - - - - - - - - - - - -"),
            drums=s16("K - - - S - - - - - K - S - - -"),
            hats=s16("H - H H - H H - H - H H - H O -"),
        ),
        dict(
            lead=s16("G5 - - F#5 E5 - D5 - C5 - D5 - E5 - B4 -"),
            bass=s16("C2 C2 - C2 C2 - B1 - D2 D2 - D2 B1 - E2 -"),
            harm=s16("C4 G4 E4 G4 C4 G4 E4 G4 D4 A4 F#4 A4 B3 F#4 D4 F#4"),
            pad =s16("C3 - - - - - - - D3 - - - B2 - - -"),
            drums=s16("K - - - S - - K - - K - S - S -"),
            hats=s16("H - H H - H H - H - H H - H H H"),
        ),
        dict(
            lead=s16("E5 - F5 - E5 - B4 - C5 - B4 - A4 - G4 -"),
            bass=s16("E2 E2 - F2 E2 - E1 - C2 C2 - B1 A1 - G1 -"),
            harm=s16("E4 B4 F4 B4 E4 B4 G4 B4 C4 G4 E4 G4 A3 E4 C4 E4"),
            pad =s16("E3 - - - F3 - - - C3 - - - A2 - - -"),
            drums=s16("K - - - S - - - - - K - S - - K"),
            hats=s16("H - H H - H H - H - H H - H O -"),
        ),
        dict(
            lead=s16("B4 - - - E5 - F#5 - G5 - F#5 - D#5 - B4 -"),
            bass=s16("B1 B1 - B1 B1 - A1 - B1 B1 - B1 D#2 - B1 -"),
            harm=s16("B3 F#4 D#4 F#4 B3 F#4 D#4 F#4 B3 F#4 D#4 F#4 B4 F#4 D#4 B3"),
            pad =s16("B2 - - - - - - - B2 - - - - - - -"),
            drums=s16("K - - - S - - K - K K - S S - S"),
            hats=s16("H H H - H H H - H H H - H H O -"),
        ),
    ]
    return render_song(150.0, patches, bars)


def main():
    out = ROOT / "music"
    out.mkdir(exist_ok=True)
    tracks = {
        "Title.vgm": build_title(),
        "Dive.vgm": build_dive(),
        "Hunt.vgm": build_hunt(),
    }
    for name, data in tracks.items():
        (out / name).write_bytes(data)
        print(f"gen_music: music/{name} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
