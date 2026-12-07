#!/usr/bin/env python3
"""Generate rich 7-channel OPL2 music for RP6502 Sonar using `musicgen` + Furnace.

Uses RPTracker's 256-patch OPL2 `gm_bank` and the procedural `musicgen`
composer to author Furnace (`.fur`) modules on OPL2 channels 0..6
(leaving channels 7..8 strictly untouched for in-game SFX), then exports
looping VGM files via headless Furnace CLI:

  music/Title.vgm  (style 9: silvergun — brooding deep-sea orchestral theme)
  music/Dive.vgm   (style 6: techno    — hypnotic pulse, depth-masked)
  music/Hunt.vgm   (style 8: dnb       — urgent breakbeat, proximity-masked)

Usage:
  python3 tools/gen_music.py                                  # rebuild all 3 tracks
  python3 tools/gen_music.py --track title --style 9 --seed 4270
  python3 tools/gen_music.py --list
"""

from __future__ import annotations

import argparse
import dataclasses
import re
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
FUR_DIR = ROOT / "music" / "fur"
VGM_DIR = ROOT / "music"
FURNACE_BIN = "/Applications/Furnace.app/Contents/MacOS/furnace"

if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from musicgen import compose, tracks
from musicgen.furwriter import write_fur
from musicgen.instruments import load_bank

ROLE_ORDER = ["lead", "arp", "bass", "pad", "kick", "snare", "hat"]


def _trim_skip_intro(song) -> None:
    """Keep only full-band order entries (all parts or all-but-one active) so
    the game's dynamic OPL2 voice mask controls layering from bar 0."""
    empty = max(p for (_, p) in song.patterns)
    roles = list(compose.ROLE_TO_CHANNEL.values())
    n_ord = len(song.orders[0])
    active = [
        sum(
            1
            for c in roles
            if song.orders[c][k] != empty and bool(song.patterns[(c, song.orders[c][k])])
        )
        for k in range(n_ord)
    ]
    peak = max(active)
    full = [k for k, a in enumerate(active) if a == peak]
    if not full:
        full = [k for k, a in enumerate(active) if a >= peak - 1]
    if full:
        a, b = full[0], full[-1] + 1
        song.orders = [o[a:b] for o in song.orders]


def _validate_fur(fur_path: Path) -> None:
    result = subprocess.run(
        [FURNACE_BIN, "-loglevel", "error", "-info", str(fur_path)],
        capture_output=True, text=True, timeout=30,
    )
    text = result.stdout + result.stderr
    real_errors = [
        line for line in text.splitlines()
        if "ERROR" in line and "could not bind text domain" not in line
    ]
    if real_errors or "SONG INFORMATION" not in text:
        raise RuntimeError(f"Furnace validation failed for {fur_path.name}:\n{text}")


def _export_vgm(fur_path: Path, vgm_path: Path) -> None:
    if not Path(FURNACE_BIN).exists():
        raise FileNotFoundError(f"Furnace binary not found at {FURNACE_BIN}")
    vgm_path.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [FURNACE_BIN, "-loglevel", "error", "-subsong", "0", "-loops", "1",
         "-vgmout", str(vgm_path), str(fur_path)],
        capture_output=True, text=True, timeout=60,
    )
    text = result.stdout + result.stderr
    real_errors = [
        line for line in text.splitlines()
        if "ERROR" in line and "could not bind text domain" not in line
    ]
    if real_errors or not vgm_path.exists() or vgm_path.stat().st_size == 0:
        raise RuntimeError(f"Furnace VGM export failed for {fur_path.name}:\n{text}")


def _audit_vgm(vgm_path: Path) -> dict:
    """Verify VGM header, loop tag, OPL2 channel hygiene (ch 0..6 only), and duration."""
    data = vgm_path.read_bytes()
    if len(data) < 0x40 or data[:4] != b"Vgm ":
        raise ValueError(f"{vgm_path}: invalid VGM header")

    total_samples = struct.unpack_from("<I", data, 0x18)[0]
    loop_rel = struct.unpack_from("<I", data, 0x1C)[0]
    loop_samples = struct.unpack_from("<I", data, 0x20)[0]
    data_rel = struct.unpack_from("<I", data, 0x34)[0]
    pos = 0x40 if data_rel == 0 else (0x34 + data_rel)

    ch_keyons = [0] * 9
    opl_writes = 0
    unknown_cmds = set()

    while pos < len(data):
        cmd = data[pos]
        pos += 1
        if 0x70 <= cmd <= 0x7F:
            continue
        elif cmd == 0x5A:
            reg, val = data[pos], data[pos + 1]
            pos += 2
            opl_writes += 1
            if 0xB0 <= reg <= 0xB8 and (val & 0x20):
                ch_keyons[reg - 0xB0] += 1
        elif cmd == 0x61:
            pos += 2
        elif cmd in (0x62, 0x63):
            pass
        elif cmd == 0x66:
            break
        elif cmd == 0x67:
            sz = struct.unpack_from("<I", data, pos + 2)[0]
            pos += 6 + sz
        elif cmd in (0x4F, 0x50):
            pos += 1
        elif cmd in (0x51, 0x52, 0x53, 0x54, 0x55, 0x58, 0x59):
            pos += 2
        elif cmd == 0xE0:
            pos += 4
        else:
            unknown_cmds.add(cmd)

    if ch_keyons[7] or ch_keyons[8]:
        raise RuntimeError(f"{vgm_path}: music keyed on SFX channels 7/8: {ch_keyons}")
    if unknown_cmds:
        raise RuntimeError(f"{vgm_path}: unsupported VGM opcodes: {sorted(hex(c) for c in unknown_cmds)}")
    if sum(ch_keyons[:7]) == 0:
        raise RuntimeError(f"{vgm_path}: no OPL2 key-on events found!")

    return {
        "bytes": len(data),
        "seconds": total_samples / 44100.0,
        "loop_seconds": loop_samples / 44100.0 if loop_rel else 0.0,
        "has_loop": loop_rel != 0,
        "opl_writes": opl_writes,
        "ch_keyons": ch_keyons[:7],
    }


def generate_track(spec: tracks.TrackSpec, bank, *,
                   seed: int | None = None,
                   style: int | None = None,
                   bpm: float | None = None,
                   prog: tuple | None = None,
                   vol_overrides: dict | None = None,
                   patch_overrides: dict | None = None) -> None:
    use_seed = spec.default_seed if seed is None else seed
    use_style = spec.default_style if style is None else style
    use_prog = spec.default_prog if prog is None else prog
    use_vol = dict(spec.default_vol or {})
    if vol_overrides:
        use_vol.update(vol_overrides)
    use_patch = dict(spec.default_patch or {})
    if patch_overrides:
        use_patch.update(patch_overrides)
    mood = dataclasses.replace(spec.mood, bpm=bpm) if bpm else spec.mood

    song, ins = compose.generate_track(
        name=f"Sonar - {spec.resource} ({spec.description})",
        mood=mood,
        seed=use_seed,
        bank=bank,
        vol_overrides=use_vol or None,
        patch_overrides=use_patch or None,
        style=use_style,
        prog_override=use_prog,
    )
    if spec.skip_intro:
        _trim_skip_intro(song)
    compose.check_patches(song)

    FUR_DIR.mkdir(parents=True, exist_ok=True)
    fur_path = FUR_DIR / f"{spec.resource}.fur"
    vgm_path = VGM_DIR / f"{spec.resource}.vgm"
    write_fur(str(fur_path), song)
    _validate_fur(fur_path)
    _export_vgm(fur_path, vgm_path)
    info = _audit_vgm(vgm_path)

    patches = ",".join(f"{ins[r]:02X}" for r in ROLE_ORDER)
    print(
        f"  {spec.resource:5s}  style={use_style:2d} ({compose.STYLE_NAMES[use_style]:9s})  "
        f"seed={use_seed:5d}  patches=[{patches}]  "
        f"{info['bytes']:6d} B  {info['seconds']:5.1f}s  loop={info['has_loop']}  "
        f"keyons={info['ch_keyons']}"
    )


def _parse_vol(s: str) -> dict:
    parts = [int(x) for x in s.split(",")]
    if len(parts) != len(ROLE_ORDER):
        raise ValueError(f"--vol needs {len(ROLE_ORDER)} comma-separated ints")
    return dict(zip(ROLE_ORDER, parts))


def _parse_patch(s: str) -> dict:
    parts = [int(x, 16) for x in s.split(",")]
    if len(parts) != len(ROLE_ORDER):
        raise ValueError(f"--patch needs {len(ROLE_ORDER)} comma-separated hex bytes")
    return dict(zip(ROLE_ORDER, parts))


def _fuse_negative_values(argv: list[str]) -> list[str]:
    fused = []
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok in ("--vol", "--patch") and i + 1 < len(argv) and re.match(r"^-\d", argv[i + 1]):
            fused.append(f"{tok}={argv[i + 1]}")
            i += 2
            continue
        fused.append(tok)
        i += 1
    return fused


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--track", default="all", help="title, dive, hunt, or all (default: all)")
    parser.add_argument("--seed", type=int, help="RNG seed override (single track)")
    parser.add_argument("--style", type=int, help="style index override (0..14)")
    parser.add_argument("--bpm", type=float, help="tempo override")
    parser.add_argument("--prog", help="A,B progression indices (styles 9+)")
    parser.add_argument("--vol", help="7 comma-separated volume offsets (lead,arp,bass,pad,kick,snare,hat)")
    parser.add_argument("--patch", help="7 comma-separated hex patch IDs")
    parser.add_argument("--export-fur", metavar="PATH",
                        help="export an existing .fur file (e.g. music/fur/Title.fur) to music/<stem>.vgm without regenerating it")
    parser.add_argument("--list", action="store_true", help="list tracks and exit")
    args = parser.parse_args(_fuse_negative_values(sys.argv[1:]))

    if args.export_fur:
        fur_path = Path(args.export_fur)
        vgm_path = VGM_DIR / f"{fur_path.stem}.vgm"
        _validate_fur(fur_path)
        _export_vgm(fur_path, vgm_path)
        info = _audit_vgm(vgm_path)
        print(
            f"  {fur_path.stem:5s}  exported from {fur_path} -> {vgm_path}  "
            f"{info['bytes']:6d} B  {info['seconds']:5.1f}s  loop={info['has_loop']}  "
            f"keyons={info['ch_keyons']}"
        )
        return 0

    if args.list:
        for spec in tracks.TRACKS:
            print(f"{spec.resource:6s}  style={spec.default_style:2d} ({compose.STYLE_NAMES[spec.default_style]})  "
                  f"seed={spec.default_seed}  {spec.description}")
        return 0

    bank = load_bank()
    prog = tuple(int(x) for x in args.prog.split(",")) if args.prog else None
    vol = _parse_vol(args.vol) if args.vol else None
    patch = _parse_patch(args.patch) if args.patch else None

    print("Generating RP6502 Sonar OPL2 soundtrack (musicgen + RPTracker gm_bank + Furnace):")
    if args.track.lower() == "all":
        for spec in tracks.TRACKS:
            generate_track(spec, bank)
    else:
        spec = tracks.resolve(args.track)
        generate_track(
            spec, bank,
            seed=args.seed, style=args.style, bpm=args.bpm,
            prog=prog, vol_overrides=vol, patch_overrides=patch,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
