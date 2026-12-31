#include <rp6502.h>
#include <string.h>

#define ASSETS_DEFINE_LOGO
#include "gen/assets.h"
#include "video.h"

#define SPR_HIDDEN_Y (-64)

mode5_csprite_t spr[SPR_TOTAL_COUNT];
uint8_t cave_map[CAVE_ROWS][MAP_COLS];

static bool spr_dirty;
static uint32_t cave_dirty_rows;
static mode2_config_t cave_cfg;
static mode2_config_t hud_bg_cfg;
static mode2_config_t ui_band[UI_BAND_COUNT];
static uint8_t cur_depth_pal;
static uint8_t row_buf[MAP_COLS];

static uint8_t char_to_tile(char c)
{
    if (c >= 'a' && c <= 'z')
        c = (char)(c - ('a' - 'A'));
    if (c >= 32 && c <= 95)
        return (uint8_t)(c - 32);
    return 0;
}

static void write_m2_cfg(mode2_config_t *cfg, uint16_t addr, int16_t y_px,
                         int16_t ht, uint16_t data_ptr, uint8_t pal, uint16_t tiles_ptr)
{
    cfg->x_wrap = false;
    cfg->y_wrap = false;
    cfg->x_pos_px = 0;
    cfg->y_pos_px = y_px;
    cfg->width_tiles = MAP_COLS;
    cfg->height_tiles = ht;
    cfg->xram_data_ptr = data_ptr;
    cfg->xram_palette_ptr = PAL_ADDR(pal);
    cfg->xram_tile_ptr = tiles_ptr;
    xram0_write(addr, cfg, sizeof(*cfg));
}

static void __attribute__((noinline)) reg_m2(uint16_t cfg_addr, uint8_t plane, int16_t y0, int16_t y1)
{
    xreg_vga_mode2(MODE2_4BPP | MODE2_8X8, cfg_addr, plane, y0, y1);
}

void video_init(void)
{
    xreg_vga_canvas(CANVAS_320X240);
    cur_depth_pal = PAL_CAVE_SHALLOW;
    memset(cave_map, 0, sizeof(cave_map));
    cave_dirty_rows = 0;

    write_m2_cfg(&cave_cfg, XRAM_CAVE_CFG, PLAY_Y0, CAVE_ROWS,
                 XRAM_MAP_CAVE, PAL_CAVE_SHALLOW, XRAM_TILES_CAVE);
    write_m2_cfg(&hud_bg_cfg, XRAM_HUD_BG_CFG, 0, FULL_ROWS,
                 XRAM_MAP_HUD_BG, PAL_HUD, XRAM_TILES_UI);

    for (uint8_t i = 0; i < UI_BAND_COUNT; i++) {
        write_m2_cfg(&ui_band[i], UI_BAND_ADDR(i), 0, FULL_ROWS,
                     XRAM_MAP_UI, PAL_HUD, XRAM_TILES_UI);
    }

    spr_hide_all();
    ui_clear();
    hud_bg_init_game();
    video_commit();
}

void video_set_ui_band_pal(uint8_t band, uint8_t pal)
{
    if (band >= UI_BAND_COUNT)
        return;
    uint16_t paddr = PAL_ADDR(pal);
    if (ui_band[band].xram_palette_ptr != paddr) {
        ui_band[band].xram_palette_ptr = paddr;
        xram0_write((uint16_t)(UI_BAND_ADDR(band) + offsetof(mode2_config_t, xram_palette_ptr)),
                    &paddr, 2);
    }
}

void video_set_cave_depth(uint8_t row_depth)
{
    uint8_t pal = (row_depth <= 2u) ? PAL_CAVE_SHALLOW :
                  ((row_depth <= 5u) ? PAL_CAVE_MID : PAL_CAVE_DEEP);
    if (pal != cur_depth_pal) {
        cur_depth_pal = pal;
        cave_cfg.xram_palette_ptr = PAL_ADDR(pal);
        xram0_write((uint16_t)(XRAM_CAVE_CFG + offsetof(mode2_config_t, xram_palette_ptr)),
                    &cave_cfg.xram_palette_ptr, 2);
    }
}

void video_set_mode(vid_mode_t mode)
{
    xreg_vga_canvas(CANVAS_320X240);
    if (mode != VID_QUIT)
        spr_hide_all();

    if (mode == VID_TITLE) {
        write_m2_cfg(&cave_cfg, XRAM_CAVE_CFG, 0, FULL_ROWS,
                     XRAM_MAP_CAVE, PAL_CAVE_SHALLOW, XRAM_TILES_CAVE);
        reg_m2(XRAM_CAVE_CFG, 0, 0, SCREEN_H);
        xreg_vga_mode5(MODE5_CUSTOM, XRAM_SPR, SPR_TOTAL_COUNT, 1, 0, SCREEN_H);

        /* 6 scanline-banded custom 4bpp UI/font layers (ZERO Mode 1!) */
        video_set_ui_band_pal(0, PAL_LOGO);      /* rows 0..7: giant SONAR logo */
        video_set_ui_band_pal(1, PAL_TXT_CYAN);  /* rows 8..18: subtitle */
        video_set_ui_band_pal(2, PAL_TXT_GREEN); /* rows 19..20: rotating attract hint */
        video_set_ui_band_pal(3, PAL_TXT_CYAN);  /* rows 21..25: DIVE, CAVE, QUIT */
        video_set_ui_band_pal(4, PAL_TXT_GOLD);  /* rows 26..27: BEST DIVE */
        video_set_ui_band_pal(5, PAL_TXT_GREEN); /* rows 28..29: credits */
        reg_m2(UI_BAND_ADDR(0), 2,   0,  64);
        reg_m2(UI_BAND_ADDR(1), 2,  64, 152);
        reg_m2(UI_BAND_ADDR(2), 2, 152, 168);
        reg_m2(UI_BAND_ADDR(3), 2, 168, 208);
        reg_m2(UI_BAND_ADDR(4), 2, 208, 224);
        reg_m2(UI_BAND_ADDR(5), 2, 224, 240);
    } else if (mode == VID_GAME) {
        write_m2_cfg(&cave_cfg, XRAM_CAVE_CFG, PLAY_Y0, CAVE_ROWS,
                     XRAM_MAP_CAVE, cur_depth_pal, XRAM_TILES_CAVE);
        /* Plane 0: top steel bezel + 40x23 cave + bottom steel console */
        reg_m2(XRAM_HUD_BG_CFG, 0,   0,  24);
        reg_m2(XRAM_CAVE_CFG,   0,  24, 208);
        reg_m2(XRAM_HUD_BG_CFG, 0, 208, 240);
        /* Plane 1: 48 Mode 5 sprites strictly clipped to cave viewport */
        xreg_vga_mode5(MODE5_CUSTOM, XRAM_SPR, SPR_TOTAL_COUNT, 1, 24, 208);
        /* Plane 2: top & bottom custom 4bpp HUD text, icons, gauges, LEDs */
        video_set_ui_band_pal(0, PAL_HUD);
        video_set_ui_band_pal(1, PAL_HUD);
        reg_m2(UI_BAND_ADDR(0), 2,   0,  24);
        reg_m2(UI_BAND_ADDR(1), 2, 208, 240);
    } else if (mode == VID_CHART) {
        reg_m2(XRAM_HUD_BG_CFG, 0, 0, SCREEN_H);
        video_set_ui_band_pal(0, PAL_TXT_GREEN);
        video_set_ui_band_pal(1, PAL_HUD);
        video_set_ui_band_pal(2, PAL_TXT_CYAN);
        reg_m2(UI_BAND_ADDR(0), 2,   0,  32);
        reg_m2(UI_BAND_ADDR(1), 2,  32, 208);
        reg_m2(UI_BAND_ADDR(2), 2, 208, 240);
    } else if (mode == VID_QUIT) {
        write_m2_cfg(&cave_cfg, XRAM_CAVE_CFG, PLAY_Y0, CAVE_ROWS,
                     XRAM_MAP_CAVE, cur_depth_pal, XRAM_TILES_CAVE);
        /* Plane 0: top HUD + upper cave + riveted quit panel (y=80..160) + lower cave + bottom HUD */
        reg_m2(XRAM_HUD_BG_CFG, 0,   0,  24);
        reg_m2(XRAM_CAVE_CFG,   0,  24,  80);
        reg_m2(XRAM_HUD_BG_CFG, 0,  80, 160);
        reg_m2(XRAM_CAVE_CFG,   0, 160, 208);
        reg_m2(XRAM_HUD_BG_CFG, 0, 208, 240);
        /* Plane 1: frozen gameplay sprites clipped strictly outside the modal box */
        xreg_vga_mode5(MODE5_CUSTOM, XRAM_SPR, SPR_TOTAL_COUNT, 1,  24,  80);
        xreg_vga_mode5(MODE5_CUSTOM, XRAM_SPR, SPR_TOTAL_COUNT, 1, 160, 208);
        /* Plane 2: top HUD + multi-color modal text + bottom HUD (6 bands = UI_BAND_COUNT) */
        video_set_ui_band_pal(0, PAL_HUD);
        video_set_ui_band_pal(1, PAL_TXT_CYAN);  /* rows 10..12: PAUSED */
        video_set_ui_band_pal(2, PAL_TXT_GOLD);  /* rows 13..15: warning text */
        video_set_ui_band_pal(3, PAL_TXT_WHITE); /* rows 16..17: RESUME. pause_draw() lights the one that's chosen */
        video_set_ui_band_pal(4, PAL_TXT_WHITE); /* rows 18..19: TITLE SCREEN */
        video_set_ui_band_pal(5, PAL_HUD);
        reg_m2(UI_BAND_ADDR(0), 2,   0,  24);
        reg_m2(UI_BAND_ADDR(1), 2,  80, 104);
        reg_m2(UI_BAND_ADDR(2), 2, 104, 128);
        reg_m2(UI_BAND_ADDR(3), 2, 128, 144);
        reg_m2(UI_BAND_ADDR(4), 2, 144, 160);
        reg_m2(UI_BAND_ADDR(5), 2, 208, 240);
    } else if (mode == VID_FINALE) {
        write_m2_cfg(&cave_cfg, XRAM_CAVE_CFG, 0, FULL_ROWS,
                     XRAM_MAP_CAVE, PAL_CAVE_SHALLOW, XRAM_TILES_CAVE);
        reg_m2(XRAM_CAVE_CFG, 0, 0, SCREEN_H);
        xreg_vga_mode5(MODE5_CUSTOM, XRAM_SPR, SPR_TOTAL_COUNT, 1, 0, SCREEN_H);

        video_set_ui_band_pal(0, PAL_TXT_RED);   /* rows 0..7: outcome headline */
        video_set_ui_band_pal(1, PAL_TXT_WHITE); /* rows 8..11: reason */
        video_set_ui_band_pal(2, PAL_TXT_GOLD);  /* rows 12..16: prizes & best dive */
        video_set_ui_band_pal(3, PAL_TXT_CYAN);  /* rows 17..21: cave & explored */
        video_set_ui_band_pal(4, PAL_TXT_GREEN); /* rows 22..29: prompt */
        reg_m2(UI_BAND_ADDR(0), 2,   0,  64);
        reg_m2(UI_BAND_ADDR(1), 2,  64,  96);
        reg_m2(UI_BAND_ADDR(2), 2,  96, 136);
        reg_m2(UI_BAND_ADDR(3), 2, 136, 176);
        reg_m2(UI_BAND_ADDR(4), 2, 176, 240);
    }
    video_commit();
}

#define RGB555A(r, g, b) \
    ((uint16_t)(((((uint16_t)(b) >> 3) & 31u) << 11) | \
                ((((uint16_t)(g) >> 3) & 31u) << 6)  | \
                0x0020u | (((uint16_t)(r) >> 3) & 31u)))

void video_animate(uint8_t frame, vid_mode_t mode, uint8_t depth_band)
{
    if (mode == VID_TITLE) {
        /* Smooth phosphor green pulse on giant SONAR logo (PAL_LOGO indices 1..3) */
        if ((frame & 3u) != 0)
            return;
        static const uint16_t pulse_c1[8] = {
            RGB555A(184, 248, 200), RGB555A(204, 255, 216), RGB555A(224, 255, 232), RGB555A(244, 255, 248),
            RGB555A(255, 255, 255), RGB555A(244, 255, 248), RGB555A(224, 255, 232), RGB555A(204, 255, 216),
        };
        static const uint16_t pulse_c2[8] = {
            RGB555A(48, 212, 96),  RGB555A(64, 232, 112), RGB555A(80, 248, 128), RGB555A(104, 255, 148),
            RGB555A(128, 255, 168), RGB555A(104, 255, 148), RGB555A(80, 248, 128), RGB555A(64, 232, 112),
        };
        static const uint16_t pulse_c3[8] = {
            RGB555A(16, 112, 56), RGB555A(20, 128, 64), RGB555A(24, 144, 72), RGB555A(32, 164, 84),
            RGB555A(40, 184, 96), RGB555A(32, 164, 84), RGB555A(24, 144, 72), RGB555A(20, 128, 64),
        };
        uint8_t k = (uint8_t)((frame >> 3) & 7u);
        uint16_t c[3] = {pulse_c1[k], pulse_c2[k], pulse_c3[k]};
        xram0_write((uint16_t)(PAL_ADDR(PAL_LOGO) + 2u), c, sizeof(c));
    } else if (mode == VID_GAME) {
        /* Shimmer sunlit water surface wave (PAL_CAVE_* indices 8..10) */
        if ((frame & 7u) != 0)
            return;
        static const uint16_t w8[4] = {
            RGB555A(20, 128, 200), RGB555A(28, 144, 216), RGB555A(36, 160, 228), RGB555A(28, 144, 216),
        };
        static const uint16_t w9[4] = {
            RGB555A(56, 216, 255), RGB555A(72, 232, 255), RGB555A(96, 244, 255), RGB555A(72, 232, 255),
        };
        static const uint16_t w10[4] = {
            RGB555A(208, 248, 255), RGB555A(232, 255, 255), RGB555A(255, 255, 255), RGB555A(232, 255, 255),
        };
        uint8_t p = (uint8_t)((frame >> 3) & 3u);
        uint8_t pal = (depth_band <= 2u) ? PAL_CAVE_SHALLOW :
                      ((depth_band <= 5u) ? PAL_CAVE_MID : PAL_CAVE_DEEP);
        uint16_t c[3] = {w8[p], w9[p], w10[p]};
        xram0_write((uint16_t)(PAL_ADDR(pal) + 8u * 2u), c, sizeof(c));
    }
}

void cave_mark_row(uint8_t row)
{
    if (row < CAVE_ROWS)
        cave_dirty_rows |= (1UL << row);
}

void cave_mark_all(void)
{
    cave_dirty_rows = (1UL << CAVE_ROWS) - 1UL;
}

void cave_set_cell(uint8_t cx, uint8_t cy, uint8_t code)
{
    if (cx < MAP_COLS && cy < CAVE_ROWS) {
        if (cave_map[cy][cx] != code) {
            cave_map[cy][cx] = code;
            cave_dirty_rows |= (1UL << cy);
        }
    }
}

void video_commit(void)
{
    if (cave_dirty_rows) {
        uint32_t m = cave_dirty_rows;
        cave_dirty_rows = 0;
        for (uint8_t r = 0; r < CAVE_ROWS; r++) {
            if (m & 1UL) {
                xram0_write((uint16_t)(XRAM_MAP_CAVE + (uint16_t)r * MAP_COLS),
                            cave_map[r], MAP_COLS);
            }
            m >>= 1;
            if (!m)
                break;
        }
    }
    if (spr_dirty) {
        xram0_write(XRAM_SPR, spr, sizeof(spr));
        spr_dirty = false;
    }
}

/* ------------------------------------------------------------------ */
/* Mode 5 Custom Sprites                                              */
/* ------------------------------------------------------------------ */

void spr_hide_all(void)
{
    for (uint8_t i = 0; i < SPR_TOTAL_COUNT; i++) {
        spr[i].x_pos_px = 0;
        spr[i].y_pos_px = SPR_HIDDEN_Y;
        spr[i].xram_sprite_ptr = XRAM_IMG_FX;
        spr[i].palette_ptr = PAL_ADDR(PAL_PING_GREEN);
        spr[i].width_height = MODE5_SIZE(8, 8);
        spr[i].options = MODE5_4BPP;
    }
    spr_dirty = true;
}

void spr_hide(uint8_t idx)
{
    if (idx < SPR_TOTAL_COUNT && spr[idx].y_pos_px != SPR_HIDDEN_Y) {
        spr[idx].y_pos_px = SPR_HIDDEN_Y;
        spr_dirty = true;
    }
}

void spr_place(uint8_t idx, uint16_t img_addr, uint8_t pal, uint8_t wh,
               uint8_t opt, int16_t x, int16_t y)
{
    if (idx >= SPR_TOTAL_COUNT)
        return;
    mode5_csprite_t *s = &spr[idx];
    if (x <= -32 || x >= SCREEN_W || y <= -32 || y >= SCREEN_H) {
        s->y_pos_px = SPR_HIDDEN_Y;
    } else {
        s->x_pos_px = x;
        s->y_pos_px = y;
        s->xram_sprite_ptr = img_addr;
        s->palette_ptr = PAL_ADDR(pal);
        s->width_height = wh;
        s->options = opt;
    }
    spr_dirty = true;
}

/* ------------------------------------------------------------------ */
/* Custom 4bpp UI Tilemap & Bevelled Arcade Font                      */
/* ------------------------------------------------------------------ */

void ui_clear(void)
{
    memset(row_buf, 0, MAP_COLS);
    for (uint8_t r = 0; r < FULL_ROWS; r++)
        xram0_write((uint16_t)(XRAM_MAP_UI + (uint16_t)r * MAP_COLS), row_buf, MAP_COLS);
}

void ui_clear_row(uint8_t row)
{
    if (row >= FULL_ROWS)
        return;
    memset(row_buf, 0, MAP_COLS);
    xram0_write((uint16_t)(XRAM_MAP_UI + (uint16_t)row * MAP_COLS), row_buf, MAP_COLS);
}

void ui_tile(uint8_t col, uint8_t row, uint8_t tile)
{
    if (col < MAP_COLS && row < FULL_ROWS)
        xram0_poke8((uint16_t)(XRAM_MAP_UI + (uint16_t)row * MAP_COLS + col), tile);
}

void ui_char(uint8_t col, uint8_t row, char ch)
{
    ui_tile(col, row, char_to_tile(ch));
}

void ui_str(uint8_t col, uint8_t row, const char *s)
{
    if (row >= FULL_ROWS || col >= MAP_COLS)
        return;
    uint8_t n = 0;
    while (*s && (uint8_t)(col + n) < MAP_COLS)
        row_buf[n++] = char_to_tile(*s++);
    if (n)
        xram0_write((uint16_t)(XRAM_MAP_UI + (uint16_t)row * MAP_COLS + col), row_buf, n);
}

void ui_center(uint8_t row, const char *s)
{
    uint8_t len = (uint8_t)strlen(s);
    uint8_t col = (len < MAP_COLS) ? (uint8_t)((MAP_COLS - len) >> 1) : 0;
    ui_clear_row(row);
    ui_str(col, row, s);
}

void ui_num(uint8_t col, uint8_t row, uint16_t val, uint8_t width, bool zero_pad)
{
    char buf[8];
    if (width > 7) width = 7;
    buf[width] = '\0';
    for (int8_t i = (int8_t)width - 1; i >= 0; i--) {
        if (val > 0 || i == (int8_t)width - 1 || zero_pad) {
            buf[i] = (char)('0' + (val % 10u));
            val /= 10u;
        } else {
            buf[i] = ' ';
        }
    }
    ui_str(col, row, buf);
}

void ui_draw_logo(uint8_t col0, uint8_t row0)
{
    for (uint8_t r = 0; r < LOGO_ROWS; r++) {
        xram0_write((uint16_t)(XRAM_MAP_UI + (uint16_t)(row0 + r) * MAP_COLS + col0),
                    sonar_logo_map[r], LOGO_COLS);
    }
}

void ui_draw_air_bar(uint8_t col, uint8_t row, uint8_t cells, uint8_t air, uint8_t air_max, bool low_blink)
{
    if (row >= FULL_ROWS || col >= MAP_COLS)
        return;
    uint16_t steps = (uint16_t)air * cells * 4u / (air_max ? air_max : 1u);
    if (air > 0 && steps == 0)
        steps = 1;
    uint8_t base = (air < 40u) ? UI_BAR_RED_1 :
                   ((air < 100u) ? UI_BAR_GOLD_1 : UI_BAR_CYAN_1);
    for (uint8_t i = 0; i < cells && (uint8_t)(col + i) < MAP_COLS; i++) {
        uint8_t t = UI_BAR_EMPTY;
        if (air < 40u && low_blink) {
            t = UI_BAR_EMPTY;
        } else if (steps >= 4u) {
            t = (uint8_t)(base + 3u);
            steps -= 4u;
        } else if (steps > 0) {
            t = (uint8_t)(base + steps - 1u);
            steps = 0;
        }
        row_buf[i] = t;
    }
    xram0_write((uint16_t)(XRAM_MAP_UI + (uint16_t)row * MAP_COLS + col), row_buf, cells);
}

/* ------------------------------------------------------------------ */
/* Console Backdrops & Title Sonar Scope Graticule                    */
/* ------------------------------------------------------------------ */

static void write_hud_bg_row(uint8_t row, const uint8_t *tiles)
{
    xram0_write((uint16_t)(XRAM_MAP_HUD_BG + (uint16_t)row * MAP_COLS), tiles, MAP_COLS);
}

void hud_bg_init_game(void)
{
    /* Top console bar: rows 0..2 (y=0..23) */
    row_buf[0] = UI_CORNER_TL;
    memset(&row_buf[1], UI_TOP_RIM, MAP_COLS - 2);
    row_buf[MAP_COLS - 1] = UI_CORNER_TR;
    write_hud_bg_row(0, row_buf);

    /* Row 1: dark recessed glass telemetry strip */
    memset(row_buf, UI_WELL, MAP_COLS);
    row_buf[0] = UI_PANEL;
    row_buf[1] = UI_WELL_L;
    row_buf[MAP_COLS - 2] = UI_WELL_R;
    row_buf[MAP_COLS - 1] = UI_PANEL;
    row_buf[10] = UI_DIV;
    row_buf[22] = UI_DIV;
    row_buf[31] = UI_DIV;
    write_hud_bg_row(1, row_buf);

    row_buf[0] = UI_CORNER_BL;
    memset(&row_buf[1], UI_BOT_RIM, MAP_COLS - 2);
    row_buf[MAP_COLS - 1] = UI_CORNER_BR;
    write_hud_bg_row(2, row_buf);

    /* Middle rows unused on Plane 0 during VID_GAME */
    memset(row_buf, UI_TRANS, MAP_COLS);
    for (uint8_t r = 3; r < 26; r++)
        write_hud_bg_row(r, row_buf);

    /* Bottom submarine console: rows 26..29 (y=208..239) */
    row_buf[0] = UI_CORNER_TL;
    memset(&row_buf[1], UI_TOP_RIM, MAP_COLS - 2);
    row_buf[MAP_COLS - 1] = UI_CORNER_TR;
    write_hud_bg_row(26, row_buf);

    /* Row 27: primary instruments well (held, home, decoy, sector, air) */
    memset(row_buf, UI_WELL, MAP_COLS);
    row_buf[0] = UI_PANEL;
    row_buf[1] = UI_WELL_L;
    row_buf[MAP_COLS - 2] = UI_WELL_R;
    row_buf[MAP_COLS - 1] = UI_PANEL;
    row_buf[7]  = UI_DIV;
    row_buf[16] = UI_DIV;
    row_buf[21] = UI_DIV;
    row_buf[27] = UI_DIV;
    write_hud_bg_row(27, row_buf);

    /* Row 28: status / alert ticker well */
    memset(row_buf, UI_WELL, MAP_COLS);
    row_buf[0] = UI_PANEL;
    row_buf[1] = UI_WELL_L;
    row_buf[MAP_COLS - 2] = UI_WELL_R;
    row_buf[MAP_COLS - 1] = UI_PANEL;
    write_hud_bg_row(28, row_buf);

    row_buf[0] = UI_CORNER_BL;
    memset(&row_buf[1], UI_BOT_RIM, MAP_COLS - 2);
    row_buf[MAP_COLS - 1] = UI_CORNER_BR;
    write_hud_bg_row(29, row_buf);
}

void hud_bg_init_chart(void)
{
    /* Full-screen dark submarine chart console */
    row_buf[0] = UI_CORNER_TL;
    memset(&row_buf[1], UI_TOP_RIM, MAP_COLS - 2);
    row_buf[MAP_COLS - 1] = UI_CORNER_TR;
    write_hud_bg_row(0, row_buf);

    for (uint8_t r = 1; r < 29; r++) {
        memset(row_buf, UI_WELL, MAP_COLS);
        row_buf[0] = UI_PANEL;
        row_buf[1] = UI_WELL_L;
        row_buf[MAP_COLS - 2] = UI_WELL_R;
        row_buf[MAP_COLS - 1] = UI_PANEL;
        if (r == 3 || r == 25) {
            row_buf[0] = UI_PANEL;
            memset(&row_buf[1], UI_RIVET_H, MAP_COLS - 2);
            row_buf[MAP_COLS - 1] = UI_PANEL;
        }
        write_hud_bg_row(r, row_buf);
    }

    row_buf[0] = UI_CORNER_BL;
    memset(&row_buf[1], UI_BOT_RIM, MAP_COLS - 2);
    row_buf[MAP_COLS - 1] = UI_CORNER_BR;
    write_hud_bg_row(29, row_buf);
}

void hud_bg_init_quit(void)
{
    /* Riveted submarine abort dialog across rows 10..19 (y=80..160), leaving HUD rows intact */
    row_buf[0] = UI_CORNER_TL;
    memset(&row_buf[1], UI_TOP_RIM, MAP_COLS - 2);
    row_buf[MAP_COLS - 1] = UI_CORNER_TR;
    write_hud_bg_row(10, row_buf);

    for (uint8_t r = 11; r < 19; r++) {
        if (r == 12) {
            row_buf[0] = UI_PANEL;
            memset(&row_buf[1], UI_RIVET_H, MAP_COLS - 2);
            row_buf[MAP_COLS - 1] = UI_PANEL;
        } else {
            memset(row_buf, UI_WELL, MAP_COLS);
            row_buf[0] = UI_PANEL;
            row_buf[1] = UI_WELL_L;
            row_buf[MAP_COLS - 2] = UI_WELL_R;
            row_buf[MAP_COLS - 1] = UI_PANEL;
        }
        write_hud_bg_row(r, row_buf);
    }

    row_buf[0] = UI_CORNER_BL;
    memset(&row_buf[1], UI_BOT_RIM, MAP_COLS - 2);
    row_buf[MAP_COLS - 1] = UI_CORNER_BR;
    write_hud_bg_row(19, row_buf);
}

void scope_bg_fill(void)
{
    /* Deep-ocean dark sonar scope radar graticule centered at (20, 14) */
    for (uint8_t r = 0; r < FULL_ROWS; r++) {
        for (uint8_t c = 0; c < MAP_COLS; c++) {
            int16_t dx = (int16_t)c - 20;
            int16_t dy = (int16_t)r - 14;
            int16_t d2 = dx * dx + dy * dy;
            uint8_t t = CAVE_SCOPE_BASE + 0; /* void */
            if (r == 14 && c == 20)
                t = CAVE_SCOPE_BASE + 3; /* crosshair center */
            else if (r == 14)
                t = ((c & 3u) == 0) ? (CAVE_SCOPE_BASE + 5) : (CAVE_SCOPE_BASE + 1);
            else if (c == 20)
                t = ((r & 3u) == 0) ? (CAVE_SCOPE_BASE + 6) : (CAVE_SCOPE_BASE + 2);
            else if ((d2 >= 22 && d2 <= 28) || (d2 >= 76 && d2 <= 86) || (d2 >= 162 && d2 <= 176))
                t = CAVE_SCOPE_BASE + 4; /* concentric sonar range ring dot */
            else if (((r & 3u) == 0) && ((c & 3u) == 0))
                t = CAVE_SCOPE_BASE + 7; /* faint scope grid dot */
            row_buf[c] = t;
        }
        xram0_write((uint16_t)(XRAM_MAP_CAVE + (uint16_t)r * MAP_COLS), row_buf, MAP_COLS);
    }
}
