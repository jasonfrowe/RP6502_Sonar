/* RP6502 VGA display manager — 100% custom 4bpp Mode 2 + Mode 5 (no Mode 1) */

#ifndef VIDEO_H
#define VIDEO_H

#include <stdbool.h>
#include <stdint.h>
#include "xram.h"

typedef enum {
    VID_NONE = 0,
    VID_TITLE,
    VID_GAME,
    VID_CHART,
    VID_QUIT,
    VID_FINALE
} vid_mode_t;

extern mode5_csprite_t spr[SPR_TOTAL_COUNT];
extern uint8_t cave_map[CAVE_ROWS][MAP_COLS];

void video_init(void);
void video_set_mode(vid_mode_t mode);
void video_set_cave_depth(uint8_t row_depth);
void video_set_ui_band_pal(uint8_t band, uint8_t pal);
void video_animate(uint8_t frame, vid_mode_t mode, uint8_t depth_band);
void video_commit(void);

/* Cave map helpers (fast RAM shadow + dirty-row XRAM flush) */
void cave_mark_row(uint8_t row);
void cave_mark_all(void);
void cave_set_cell(uint8_t cx, uint8_t cy, uint8_t code);

/* Mode 5 custom 4bpp sprites */
void spr_hide_all(void);
void spr_hide(uint8_t idx);
void spr_place(uint8_t idx, uint16_t img_addr, uint8_t pal, uint8_t wh,
               uint8_t opt, int16_t x, int16_t y);

/* Custom 4bpp UI tilemap & bevelled arcade font (Plane 2, Mode 2) */
void ui_clear(void);
void ui_clear_row(uint8_t row);
void ui_tile(uint8_t col, uint8_t row, uint8_t tile);
void ui_char(uint8_t col, uint8_t row, char ch);
void ui_str(uint8_t col, uint8_t row, const char *s);
void ui_center(uint8_t row, const char *s);
void ui_num(uint8_t col, uint8_t row, uint16_t val, uint8_t width, bool zero_pad);
void ui_draw_logo(uint8_t col0, uint8_t row0);
void ui_draw_air_bar(uint8_t col, uint8_t row, uint8_t cells, uint8_t air, uint8_t air_max, bool low_blink);

/* Console steel backdrop (Plane 0, Mode 2) */
void hud_bg_init_game(void);
void hud_bg_init_chart(void);
void hud_bg_init_quit(void);
void scope_bg_fill(void);

#endif /* VIDEO_H */
