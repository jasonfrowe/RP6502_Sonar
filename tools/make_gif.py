#!/usr/bin/env python3
"""Generate a Discord-ready animated showcase GIF of RP6502 Sonar using rp6502-emu + ffmpeg.

Output: docs/sonar_showcase.gif (640x480 crisp nearest-neighbor 2x, 20 fps).
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build" / "llvm-mos" / "release" / "RP6502_Sonar"
ROM = BUILD / "RP6502_Sonar.rp6502"
EMU = BUILD / "rp6502-emu"
OUT = ROOT / "docs" / "sonar_showcase.gif"


def emit_capture(lines: list[str], out_dir: Path, start_idx: int, total_frames: int, step: int = 3) -> int:
    """Append rp6502-emu run/shot commands capturing every `step` frames."""
    idx = start_idx
    rem = total_frames
    while rem > 0:
        dt = min(step, rem)
        lines.append(f"run {dt}")
        lines.append(f'shot "{out_dir}/f_{idx:04d}.png"')
        idx += 1
        rem -= dt
    return idx


def run_emu(lines: list[str], seed: int = 42, save_file: Path | None = None) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("\n".join(lines) + "\n")
        spath = Path(f.name)
    cmd = [str(EMU), str(ROM), "--mute", "--memseed", str(seed), "--script", str(spath)]
    if save_file is not None:
        cmd += ["--save-file", str(save_file)]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    finally:
        spath.unlink(missing_ok=True)


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        fdir = Path(tmp) / "frames"
        fdir.mkdir()
        sav = Path(tmp) / "sonar.sav"
        idx = 0

        # ------------------------------------------------------------------
        # Scene 1: Title Screen — Pulsing SONAR Logo & Live Ping Sweep (2.25s)
        # ------------------------------------------------------------------
        print("Capturing Scene 1: Title Screen Scope & Sonar Sweep...")
        lines = ["run 2"]
        idx = emit_capture(lines, fdir, idx, 135, step=3)
        run_emu(lines, seed=42, save_file=sav)

        # ------------------------------------------------------------------
        # Scene 2: Cave 0427 Surface Dive & Phosphor Cavern Ping (3.6s)
        # ------------------------------------------------------------------
        print("Capturing Scene 2: Surface Dive & Phosphor Cave Ping...")
        lines = [
            "run 20",
            "press right", "run 2", "release right", "run 6",
            "press z", "run 2", "release z",
            "run 35",  # Cave 0427 generated, sub at surface of Sector J0
        ]
        # Ping right under the shimmering sunlit surface
        lines += ["press z", "run 2", "release z"]
        idx = emit_capture(lines, fdir, idx, 66, step=3)
        # Dive deeper into the main chamber & sweep east
        lines += ["press down"]
        idx = emit_capture(lines, fdir, idx, 42, step=3)
        lines += ["release down", "press right"]
        idx = emit_capture(lines, fdir, idx, 36, step=3)
        lines += ["release right", "press z", "run 2", "release z"]
        idx = emit_capture(lines, fdir, idx, 72, step=3)
        run_emu(lines, seed=42)

        # ------------------------------------------------------------------
        # Scene 3: Hunter Contact, Decoy Lure & Detonation Shockwave (4.5s)
        # ------------------------------------------------------------------
        print("Capturing Scene 3: Hunter Contact & Decoy Escape...")
        lines = [
            "run 20",
            "press right", "run 2", "release right", "run 6",
            "press z", "run 2", "release z",
            "run 35",
            "press down", "run 34", "release down",
            # Place crimson hunter in open water to the right-below sub in J0 (local 20,12 -> wx=380, wy=12)
            "poke (g_hun + 0) (380 & 255)",
            "poke (g_hun + 1) (380 >> 8)",
            "poke (g_hun + 2) 12",
            "poke (g_hun + 3) 255",
            "poke (g_hun + 4) 0",
            "press z", "run 2", "release z",
        ]
        # Ping expands, illuminates walls and reveals crimson Hunter!
        idx = emit_capture(lines, fdir, idx, 36, step=3)
        # Drop cyan decoy (X) right away and swim UP back toward the surface shaft!
        lines += ["press x", "run 2", "release x", "press up"]
        idx = emit_capture(lines, fdir, idx, 36, step=3)
        lines += ["release up"]
        # Watch decoy fire its bright cyan sonar ring, draw the hunter, and detonate!
        idx = emit_capture(lines, fdir, idx, 162, step=3)
        run_emu(lines, seed=42)

        # ------------------------------------------------------------------
        # Scene 4: Sector Chart Overlay & Dive Exploration (3.0s)
        # ------------------------------------------------------------------
        print("Capturing Scene 4: Sector Chart & Explored Network...")
        lines = [
            "run 20",
            "press right", "run 2", "release right", "run 6",
            "press z", "run 2", "release z",
            "run 35",
            # Mark a realistic cluster of explored sectors around J0 so the chart shines!
            # g_world.scr_visited @ +605, scr_has_air @ +705, scr_has_prize @ +805, visited_count @ +905
            "poke (g_world + 605 + 8) 1",
            "poke (g_world + 605 + 7) 1",
            "poke (g_world + 605 + 19) 1",
            "poke (g_world + 605 + 18) 1",
            "poke (g_world + 605 + 17) 1",
            "poke (g_world + 605 + 29) 1",
            "poke (g_world + 605 + 28) 1",
            "poke (g_world + 705 + 19) 1",  # Real air pocket in J1
            "poke (g_world + 705 + 29) 1",  # Real air pocket in J2
            "poke (g_world + 805 + 7) 1",   # Real prize in H0
            "poke (g_world + 805 + 17) 1",  # Real prize in H1
            "poke (g_world + 905) 8",
            # Swim briefly in J0 then open Sector Chart with Tab!
            "press down", "run 24", "release down",
            "press z", "run 2", "release z", "run 18",
        ]
        idx = emit_capture(lines, fdir, idx, 36, step=3)
        lines += ["press tab", "run 2", "release tab"]
        idx = emit_capture(lines, fdir, idx, 108, step=3)
        lines += ["press tab", "run 2", "release tab"]
        idx = emit_capture(lines, fdir, idx, 30, step=3)
        run_emu(lines, seed=42)

        print(f"Captured {idx} frames ({idx / 20.0:.1f}s @ 20fps). Encoding GIF with ffmpeg...")
        pal = Path(tmp) / "palette.png"
        inp = str(fdir / "f_%04d.png")
        vf_base = "scale=640:480:flags=neighbor"

        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "20", "-i", inp,
                "-vf", f"{vf_base},palettegen=max_colors=128:stats_mode=diff",
                str(pal),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "20", "-i", inp, "-i", str(pal),
                "-lavfi", f"{vf_base} [x]; [x][1:v] paletteuse=dither=none:diff_mode=rectangle",
                "-loop", "0",
                str(OUT),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    size_kb = OUT.stat().st_size / 1024.0
    print(f"Created {OUT.relative_to(ROOT)}: {size_kb:.1f} KB ({size_kb / 1024.0:.2f} MB), {idx} frames @ 20 fps")


if __name__ == "__main__":
    main()
