#!/usr/bin/env python3
"""Automated headless playtest, invariant checker, and screenshot generator
for Sonar (RP6502) using rp6502-emu v0.45 --script."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build" / "llvm-mos" / "release" / "RP6502_Sonar"
ROM = BUILD / "RP6502_Sonar.rp6502"
EMU = BUILD / "rp6502-emu"


def run_emu(script: str, save_file: Path | None = None, seed: int = 42) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(script)
        spath = Path(f.name)
    cmd = [str(EMU), str(ROM), "--mute", "--memseed", str(seed), "--script", str(spath)]
    if save_file is not None:
        cmd += ["--save-file", str(save_file)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("STDOUT:\n", r.stdout)
            print("STDERR:\n", r.stderr)
            sys.exit(r.returncode)
        return r.stdout
    finally:
        spath.unlink(missing_ok=True)


def main():
    out = ROOT / "docs"
    out.mkdir(exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        sav = Path(td) / "sonar.sav"

        # Offsets inside g_son (packed 6502 structs, 1-byte alignment on llvm-mos):
        #   sub_x(4) sub_y(4) vx(2) vy(2) face(1) joy(1) scr(1) sx(1) sy(1)
        #   held(1) back(1) got[8](8) air(1) airc(1)
        #   => scr @ +14, sx @ +15, sy @ +16, held @ +17, back @ +18, air @ +27, airc @ +28
        # Offsets inside g_hun:
        #   wx(2) wy(1) dir(1) prog(1) speed_n(1) state(1) face(1) scr(1)
        #   => state @ +6, scr @ +8
        # Offsets inside g_dec:
        #   left(1) => left @ +0
        script = f"""
# 1. Title screen mid-ping (both gold gem & crimson hunter revealed inside ring!)
run 48
shot "{out}/shot_title.png"

# 2. Switch cave from RANDOM to 0427 and dive
press right
run 2
release right
run 6
press z
run 2
release z
# Wait for cave 0427 generation (~0.3s)
run 35

# Verify cave 0427 parity with Sonar 7800: entrance is Sector J0 (scr=9, sx=9, sy=0)
peek (g_son + 14) 9 9 0
peek (g_son + 27) 250
peek g_dec 3
peek (g_hun + 6) 0

# 3. First sonar ping at the surface!
press z
run 2
release z
run 22
shot "{out}/shot_surface_ping.png"
# Hunter heard the ping and switched to HS_SEARCH (state 4)!
peek (g_hun + 6) 4

# 4. Swim down into the cave, ping again
press down
run 42
release down
press left
run 18
release left
press z
run 2
release z
run 20
shot "{out}/shot_cave_ping.png"

# 5. Drop a decoy (X) -> g_dec.left becomes 2, decoy pings & draws hunter (HS_DECOY = 2)!
press x
run 2
release x
run 54
peek g_dec 2
peek (g_hun + 6) 2
shot "{out}/shot_decoy.png"

# 6. Toggle Sector Chart (Tab)
press tab
run 2
release tab
run 10
shot "{out}/shot_chart.png"
press tab
run 2
release tab
run 8

# 6b. Press P -> Quit Confirmation modal pauses dive (air frozen!), N cancels, P+Y quits
poke (g_son + 27) 200
poke (g_son + 28) 10
press p
run 2
release p
run 30
# Air must remain completely frozen while quit dialog is open!
peek (g_son + 27) 200
peek (g_son + 28) 10
shot "{out}/shot_quit.png"
# Press N to resume dive -> air ticks again!
press n
run 2
release n
run 15
peek (g_son + 27) 199

# 7. Simulate banking 3 prizes & running out of air -> verify Finale & SAVE persistence
poke (g_son + 18) 3
poke (g_son + 27) 1
poke (g_son + 28) 1
run 190
shot "{out}/shot_finale.png"

# 8. Press Fire on Finale to return to Title (which displays BEST DIVE: 3 OF 40)
press z
run 2
release z
run 20
peek (g_save + 4) 3

# 9. Start another dive, press P then Y -> confirm quit back to Title (g_state == 0)
press z
run 2
release z
run 35
peek g_state 1
press p
run 2
release p
run 8
peek g_state 3
press y
run 2
release y
run 10
peek g_state 0
"""
        run_emu(script, save_file=sav, seed=42)
        assert sav.exists() and sav.stat().st_size > 0, "SAVE:sonar.dat was not persisted!"

        # 9. Cold boot with the same --save-file and verify BEST DIVE == 3 reloaded from SAVE:
        run_emu("run 20\npeek (g_save + 4) 3\n", save_file=sav, seed=99)

    print("All RP6502_Sonar headless playtest & persistence checks PASSED!")


if __name__ == "__main__":
    main()
