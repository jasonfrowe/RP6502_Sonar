cmake_minimum_required(VERSION 3.28)

include(${CMAKE_CURRENT_LIST_DIR}/tools/rp6502.cmake)

project(RP6502_Sonar C CXX ASM)

find_package(Python3 REQUIRED COMPONENTS Interpreter)
set(ART_PYTHON ${Python3_EXECUTABLE})

add_executable(RP6502_Sonar)
rp6502_align(RP6502_Sonar "XRAM_(?!IMG_|TILES_|MAP_|ROOM_SOLID|SFX_DATA|KEYBOARD|GAMEPAD).*")

function(sonar_sheet name w h xram_dest)
    set(out ${CMAKE_CURRENT_BINARY_DIR}/${name}.bin)
    add_custom_command(
        OUTPUT ${out}
        COMMAND ${ART_PYTHON} ${CMAKE_CURRENT_SOURCE_DIR}/tools/png2bin.py
            ${CMAKE_CURRENT_SOURCE_DIR}/images/${name}.png ${out} ${w} ${h} 4
        DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/tools/png2bin.py ${CMAKE_CURRENT_SOURCE_DIR}/images/${name}.png
        VERBATIM
    )
    rp6502_asset(RP6502_Sonar XRAM(${xram_dest}) ${out})
endfunction()

# 4bpp Tilesets & Sprite Sheets (100% custom Mode 2 + Mode 5 art, zero Mode 1)
sonar_sheet(tiles_cave  8  8 XRAM_TILES_CAVE)
sonar_sheet(tiles_ui    8  8 XRAM_TILES_UI)
sonar_sheet(sub        20 12 XRAM_IMG_SUB)
sonar_sheet(hunter     20 12 XRAM_IMG_HUNTER)
sonar_sheet(gem        12 12 XRAM_IMG_GEM)
sonar_sheet(decoy      12 12 XRAM_IMG_DECOY)
sonar_sheet(fx          8  8 XRAM_IMG_FX)
sonar_sheet(boom       24 24 XRAM_IMG_BOOM)

# 16-color palettes, 1-bit room solidity map, and OPL2 SFX blob loaded directly into XRAM
rp6502_asset(RP6502_Sonar XRAM(XRAM_PALETTES)   images/palettes.bin)
rp6502_asset(RP6502_Sonar XRAM(XRAM_ROOM_SOLID) data/room_solid.bin)
rp6502_asset(RP6502_Sonar XRAM(XRAM_SFX_DATA)   music/sfx.bin)

# Room library (202 rooms) streamed on screen transition from ROM:rooms.bin
rp6502_asset(RP6502_Sonar rooms.bin data/rooms.bin)

# Streamed OPL2 VGM Music Tracks
foreach(track Title Dive Hunt)
    rp6502_asset(RP6502_Sonar ${track}.vgm music/${track}.vgm)
endforeach()

rp6502_executable(RP6502_Sonar DATA default RESET default)
rp6502_web(RP6502_Sonar)

target_include_directories(RP6502_Sonar PRIVATE src)
target_compile_options(RP6502_Sonar PRIVATE -Oz -fno-unroll-loops -Wall -Wextra)
target_link_options(RP6502_Sonar PRIVATE -Oz -Wl,-mllvm,-inline-threshold=0)

target_sources(RP6502_Sonar PRIVATE
    src/main.c
    src/decoy.c
    src/hunter.c
    src/input.c
    src/math_fixed.c
    src/music.c
    src/opl.c
    src/save.c
    src/sfx.c
    src/sonar.c
    src/vgm.c
    src/video.c
    src/world.c
    src/gen/world_data.c
)
