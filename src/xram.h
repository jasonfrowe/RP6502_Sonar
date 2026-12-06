/* RP6502 XRAM Layout for Sonar */

#ifndef XRAM_H
#define XRAM_H

#include <rp6502.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "gen/assets.h"
#include "gen/world_data.h"

/* ------------------------------------------------------------------ */
/* Screen & Hardware Constants                                        */
/* ------------------------------------------------------------------ */

#define SCREEN_W   320
#define SCREEN_H   240
#define PLAY_Y0    24
#define PLAY_H     184
#define MAP_COLS   40
#define CAVE_ROWS  23
#define FULL_ROWS  30

#define KEYBOARD_NO_KEY 0
#define KEYBOARD_PRESSED(keys, code) ((keys)[(code) >> 3] & (1 << ((code) & 7)))
#define xreg_ria_keyboard(...) xreg(0, 0, 0, __VA_ARGS__)

typedef struct {
    uint8_t keys[32];
} keyboard_t;

#define GAMEPAD_PLAYERS        4
#define GAMEPAD_DPAD_UP        0x01
#define GAMEPAD_DPAD_DOWN      0x02
#define GAMEPAD_DPAD_LEFT      0x04
#define GAMEPAD_DPAD_RIGHT     0x08
#define GAMEPAD_FEAT_CONNECTED 0x80

#define GAMEPAD_BTN0_A         0x01
#define GAMEPAD_BTN0_B         0x02
#define GAMEPAD_BTN0_C         0x04
#define GAMEPAD_BTN0_X         0x08
#define GAMEPAD_BTN0_Y         0x10
#define GAMEPAD_BTN0_Z         0x20
#define GAMEPAD_BTN0_L1        0x40
#define GAMEPAD_BTN0_R1        0x80

#define GAMEPAD_BTN1_SELECT    0x04
#define GAMEPAD_BTN1_START     0x08

#define xreg_ria_gamepad(...) xreg(0, 0, 2, __VA_ARGS__)

typedef struct {
    uint8_t dpad;
    uint8_t sticks;
    uint8_t btn0;
    uint8_t btn1;
    int8_t lx, ly, rx, ry;
    uint8_t l2, r2;
} gamepad_player_t;

typedef struct {
    gamepad_player_t player[GAMEPAD_PLAYERS];
} gamepad_t;

/* ------------------------------------------------------------------ */
/* RIA OPL2 Soundcard                                                 */
/* ------------------------------------------------------------------ */

#define xreg_ria_opl(...) xreg(0, 1, 1, __VA_ARGS__)

typedef struct {
    uint8_t reg[256];
} opl_t;

/* ------------------------------------------------------------------ */
/* VGA Modes and Configuration Structs (100% Mode 2 + Mode 5!)        */
/* ------------------------------------------------------------------ */

#define xreg_vga_canvas(...) xreg(1, 0, 0, __VA_ARGS__)
#define CANVAS_320X240 1

#define xreg_vga_mode2(...) xreg(1, 0, 1, 2, __VA_ARGS__)
#define MODE2_4BPP 0x02
#define MODE2_8X8  0x00

typedef struct {
    bool x_wrap;
    bool y_wrap;
    int16_t x_pos_px;
    int16_t y_pos_px;
    int16_t width_tiles;
    int16_t height_tiles;
    uint16_t xram_data_ptr;
    uint16_t xram_palette_ptr;
    uint16_t xram_tile_ptr;
} mode2_config_t;

#define xreg_vga_mode5(...) xreg(1, 0, 1, 5, __VA_ARGS__)
#define MODE5_4BPP   0x02
#define MODE5_CUSTOM 0x38
#define MODE5_HFLIP  0x10
#define MODE5_VFLIP  0x20

#define MODE5_SIZE(w, h) (uint8_t)(((((h) / 4) - 1) << 4) | (((w) / 4) - 1))

typedef struct {
    int16_t x_pos_px;
    int16_t y_pos_px;
    uint16_t xram_sprite_ptr;
    uint16_t palette_ptr;
    uint8_t width_height;
    uint8_t options;
} mode5_csprite_t;

/* ------------------------------------------------------------------ */
/* Sprite Slots & Bands                                               */
/* ------------------------------------------------------------------ */

#define SPR_TOTAL_COUNT 48
#define UI_BAND_COUNT   6
#define SFX_DATA_MAX    2048

typedef struct {
    uint16_t c[16];
} palette_t;

/* ------------------------------------------------------------------ */
/* Full XRAM Layout                                                   */
/* ------------------------------------------------------------------ */

typedef struct {
    /* OPL2 registers MUST be page-aligned at 0x0000 */
    opl_t opl;

    keyboard_t keyboard;
    gamepad_t gamepad;

    /* Video configuration structs (even-aligned) */
    mode2_config_t cave_cfg;
    mode2_config_t hud_bg_cfg;
    mode2_config_t ui_band_cfg[UI_BAND_COUNT];

    /* Hardware Mode 5 sprites */
    mode5_csprite_t spr[SPR_TOTAL_COUNT];

    /* Palettes */
    palette_t palettes[PAL_COUNT];

    /* 4bpp Tilesets loaded by ROM */
    uint8_t tiles_cave[TILES_CAVE_TOTAL_BYTES];
    uint8_t tiles_ui[TILES_UI_TOTAL_BYTES];

    /* 4bpp Sprite sheets loaded by ROM */
    uint8_t img_sub[SUB_TOTAL_BYTES];
    uint8_t img_hunter[HUNTER_TOTAL_BYTES];
    uint8_t img_gem[GEM_TOTAL_BYTES];
    uint8_t img_decoy[DECOY_TOTAL_BYTES];
    uint8_t img_fx[FX_TOTAL_BYTES];
    uint8_t img_boom[BOOM_TOTAL_BYTES];

    /* Tilemaps (filled dynamically in XRAM) */
    uint8_t map_cave[FULL_ROWS][MAP_COLS];   /* 40x30: cave (23 rows) or scope bg (30 rows) */
    uint8_t map_hud_bg[FULL_ROWS][MAP_COLS]; /* 40x30: riveted submarine console backdrop */
    uint8_t map_ui[FULL_ROWS][MAP_COLS];     /* 40x30: custom 4bpp font, logo, icons, chart */

    /* 1-bit solidity bitmask for all 202 rooms (instant O(1) lookups!) */
    uint8_t room_solid[ROOM_SOLID_TOTAL];

    /* OPL2 SFX blob loaded by ROM */
    uint8_t sfx_data[SFX_DATA_MAX];
} xram_layout_t;

#define XRAM_OPL          offsetof(xram_layout_t, opl)
_Static_assert((XRAM_OPL & 0xFF) == 0, "OPL2 must be on a page boundary");

#define XRAM_KEYBOARD     offsetof(xram_layout_t, keyboard)
#define XRAM_GAMEPAD      offsetof(xram_layout_t, gamepad)
#define XRAM_CAVE_CFG     offsetof(xram_layout_t, cave_cfg)
#define XRAM_HUD_BG_CFG   offsetof(xram_layout_t, hud_bg_cfg)
#define XRAM_UI_BAND_CFG  offsetof(xram_layout_t, ui_band_cfg)
#define XRAM_SPR          offsetof(xram_layout_t, spr)
#define XRAM_PALETTES     offsetof(xram_layout_t, palettes)

#define XRAM_TILES_CAVE   offsetof(xram_layout_t, tiles_cave)
#define XRAM_TILES_UI     offsetof(xram_layout_t, tiles_ui)

#define XRAM_IMG_SUB      offsetof(xram_layout_t, img_sub)
#define XRAM_IMG_HUNTER   offsetof(xram_layout_t, img_hunter)
#define XRAM_IMG_GEM      offsetof(xram_layout_t, img_gem)
#define XRAM_IMG_DECOY    offsetof(xram_layout_t, img_decoy)
#define XRAM_IMG_FX       offsetof(xram_layout_t, img_fx)
#define XRAM_IMG_BOOM     offsetof(xram_layout_t, img_boom)

#define XRAM_MAP_CAVE     offsetof(xram_layout_t, map_cave)
#define XRAM_MAP_HUD_BG   offsetof(xram_layout_t, map_hud_bg)
#define XRAM_MAP_UI       offsetof(xram_layout_t, map_ui)

#define XRAM_ROOM_SOLID   offsetof(xram_layout_t, room_solid)
#define XRAM_SFX_DATA     offsetof(xram_layout_t, sfx_data)

#define PAL_ADDR(p) (uint16_t)(XRAM_PALETTES + (uint16_t)(p) * sizeof(palette_t))
#define UI_BAND_ADDR(i) (uint16_t)(XRAM_UI_BAND_CFG + (uint16_t)(i) * sizeof(mode2_config_t))

_Static_assert(sizeof(xram_layout_t) <= 0xFF00u, "xram_layout_t exceeds XRAM budget");

#endif /* XRAM_H */
