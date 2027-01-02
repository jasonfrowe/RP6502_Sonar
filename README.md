# SONAR — A Ping in the Dark (Picocomputer RP6502)

<!-- rp6502
preset: llvm-mos/Release
publish: RP6502_Sonar.zip
frames: 48
-->
[![RP6502_Sonar](https://jasonfrowe.github.io/RP6502_Sonar/RP6502_Sonar/screenshot.png)](https://jasonfrowe.github.io/RP6502_Sonar/RP6502_Sonar/)

![RP6502 Sonar Gameplay Showcase](docs/sonar_showcase.gif)

**[Read the 16-Page 5×7 Pocket Game Manual (PDF)](docs/manual/Sonar_RP6502_Manual_5x7.pdf)**

A Picocomputer 6502 (**RP6502**) enhanced port of **Sonar** (originally created for the Atari 7800 + AstroCart MathUnit), rebuilt natively in C for the RP6502's 8 MHz 65C02 CPU, 320×240 3-plane 4bpp VGA graphics (**100% custom Mode 2 + Mode 5 — zero Mode 1 text**), Yamaha OPL2 FM audio, USB keyboard/gamepad input, and `SAVE:` filesystem persistence.

## Overview

A small submarine in a pitch-black underwater cave. The map is invisible: press **Fire** and a 64-ray sonar ping races outward, lighting the cavern walls in glowing phosphor green before they fade back into darkness. Find the **40 sunken gold prizes** hidden across a **10 × 10 interconnected cave network**, refuel at hidden **air pockets** or the sunlit **surface**, and bring every prize home before your **5 minutes of air** run out — while evading the **crimson Hunter submarine** that hears every ping you make.

## RP6502 Enhancements Over Atari 7800

- **100% Custom 4bpp Mode 2 + Mode 5 Graphics (Zero Mode 1)**:
  - Custom bevelled 4bpp arcade pixel font with drop shadows and scanline-banded multi-color palettes across Title, HUD, Chart, and Finale screens.
  - Giant pulsing 4bpp scanline `SONAR` title logo over a deep-ocean sonar scope graticule.
  - Riveted submarine steel top & bottom instrument console with multi-color icons, live threat status LED, contextual ticker, and color-graded segmented air gauge.
  - Multi-tone phosphor cave walls (hot white-mint leading edge → emerald → deep teal → pitch dark) with depth-reactive palettes (`Shallows`, `Mid-Caves`, `Abyss`), shimmering animated sunlit surface waves, and electric-cyan air pockets.
  - Detailed animated 4bpp Mode 5 sprites: yellow explorer submarine with glowing aqua viewport and spinning propeller, menacing crimson hunter submarine, 4-frame sparkling gold gems, pulsing cyan decoy beacons, 16-spark live expanding sonar wavefront rings (green/red/cyan), rising engine wake & refill bubbles, crimson off-screen bearing pips, and a 24×24 underwater decoy detonation shockwave.
- **No AstroCart MathUnit Required**: Software fixed-point trig (`cos256`/`sin256`), octant `atan2`, fast `hypot`, and bit-for-bit exact AstroCart 32-bit xorshift RNG (`src/math_fixed.c`) so every 4-digit cave seed (`0000`–`9999`, e.g. `0427`) generates the **exact same 100-screen cave** as Sonar 7800.
- **Toggleable Sonar Sector Chart**: Press `Y` / `SELECT` / `Tab` / `M` during a dive to inspect discovered sectors, passages, surface entrance, spotted prizes, and air pockets without spoiling unexplored dark sectors.
- **Adaptive 7-Channel OPL2 FM Audio**: 3 multi-section OPL2 tracks (`Title` orchestral *silvergun* theme, `Dive` minimal *techno* pulse, `Hunt` urgent *dnb* breakbeat) authored with `musicgen` + RPTracker's 256-patch `gm_bank` and exported via Furnace, featuring real-time 7-channel voice masking (layers open as you dive deeper or as the hunter closes in), 15 streamed FM SFX plus live distance-pitched cave echoes, chase clicks, bubbles, and low-air pips on channels 7–8.
- **Persistent Records**: Best dive, caves cleared, and last cave seed saved automatically to `SAVE:sonar.dat`.

| Title Scope | Surface Ping (Cave 0427) | Hunter Contact |
|---|---|---|
| ![Title](docs/shot_title.png) | ![Surface Ping](docs/shot_surface_ping.png) | ![Hunter Contact](docs/shot_hunter.png) |

| Decoy Ping & Bearing | Sonar Sector Chart | Victory |
|---|---|---|
| ![Decoy](docs/shot_decoy.png) | ![Sector Chart](docs/shot_chart.png) | ![Victory](docs/shot_victory.png) |

## Controls

| Action | Gamepad | Keyboard |
|---|---|---|
| Steer Submarine | D-Pad / Stick | Arrow Keys or `WASD` |
| Ping (& Dive) | `A` | `Z`, `J`, `Space`, or `Enter` |
| Drop Decoy (title: `RANDOM` cave) | `X` | `X`, `C`, or `K` |
| Sonar Sector Chart | `Y` or `SELECT` | `Tab` or `M` |
| Pause: a menu, with the title screen | `START` | `P` or `Esc` |
| Menus: choose, back | `A`, `B` | `Enter`, `Esc` |
| Choose a cave's number | `CAVE` on the title, then the arrows | the same |
| Leave the game, if started from the [Arcade](https://github.com/jasonfrowe/RP6502_Arcade) or another launcher | `QUIT`, on the title | `QUIT`, on the title |

## Building & Running

Requires **LLVM-MOS** (`mos-rp6502-clang`), **CMake 3.28+**, and **Python 3** (standard library only).

```bash
# Configure & build ROM + web player zip (fetches RP6502 emulator automatically)
cmake --preset llvm-mos/Release
cmake --build --preset llvm-mos/Release

# Play in the bundled RP6502 emulator
build/llvm-mos/release/RP6502_Sonar/rp6502-emu \
    build/llvm-mos/release/RP6502_Sonar/RP6502_Sonar.rp6502

# Run automated headless playtest, mechanics checks & screenshot suite
python3 tools/playtest.py
python3 tools/test_mechanics.py
```

### Regenerating Assets (optional)

All generated assets are committed and can be rebuilt with standard-library Python 3:

```bash
python3 tools/gen_rooms.py   # data/rooms.bin, data/room_solid.bin, src/gen/world_data.{h,c}
python3 tools/gen_art.py     # 4bpp PNG tiles/font/sprites, images/palettes.bin, src/gen/assets.h
python3 tools/gen_music.py   # music/fur/*.fur, music/{Title,Dive,Hunt}.vgm (musicgen + Furnace)
python3 tools/gen_sfx.py     # music/sfx.bin, src/gen/sfx_ids.h
python3 tools/make_gif.py    # docs/sonar_showcase.gif (640x480 @ 20 fps)
python3 tools/make_manual.py --shots  # docs/manual/Sonar_RP6502_Manual_5x7.pdf
```

## License

GPL-3.0, matching the Atari 7800 Sonar original.
