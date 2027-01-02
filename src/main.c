#include <rp6502.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "game.h"
#include "gen/assets.h"
#include "input.h"
#include "math_fixed.h"
#include "music.h"
#include "save.h"
#include "sfx.h"
#include "video.h"
#include "world.h"
#include "xram.h"

/* ------------------------------------------------------------------ */
/* State Machine                                                      */
/* ------------------------------------------------------------------ */

typedef enum {
    ST_TITLE = 0,
    ST_PLAY,
    ST_CHART,
    ST_QUIT_CONFIRM,
    ST_OVER_DELAY,
    ST_FINALE
} game_state_t;

static game_state_t g_state;
static game_state_t quit_return_state;
static uint8_t frame_cnt;
static uint8_t end_reason;
static uint8_t over_timer;
static bool new_record;

/* Title screen state */
static uint8_t t_r;
static uint8_t t_pause;
static uint8_t t_hun_t;
static uint8_t t_gem_t;
static uint8_t t_hint;
static uint8_t t_cur_dig;
static uint8_t t_blink;
static uint8_t t_hint_last;

/* Gameplay audio/HUD state */
static uint8_t hunt_linger;
static uint8_t click_cd;
static bool hud_dirty;
static const char *ticker_msg;
static uint8_t ticker_timer;

/* Sprite slot assignments (48 hardware Mode 5 sprites) */
#define SPR_SUB        0u
#define SPR_HUNTER     1u
#define SPR_GEM_BASE   2u  /* 4 slots: 2..5 */
#define SPR_DEC_BASE   6u  /* 3 slots: 6..8 */
#define SPR_BEAR_BASE  9u  /* 4 slots: 9..12 */
#define SPR_BOOM      13u  /* 1 slot */
#define SPR_BUB_BASE  14u  /* 6 slots: 14..19 */
#define SPR_RING_BASE 20u  /* 24 slots: 20..43 (16 in-game rays / 24 title ring) */

/* ------------------------------------------------------------------ */
/* Helper: Ticker & Vsync                                             */
/* ------------------------------------------------------------------ */

static void wait_vsync(void)
{
    uint8_t v = RIA.vsync;
    while (RIA.vsync == v)
        ;
}

static void set_ticker(const char *msg, uint8_t frames)
{
    ticker_msg = msg;
    ticker_timer = frames;
    hud_dirty = true;
}

static void roll_random_seed(void)
{
    for (uint8_t i = 0; i < 4; i++)
        g_world.seed[i] = rng_mod(10u);
}

/* ------------------------------------------------------------------ */
/* HUD Rendering (100% custom 4bpp Mode 2 tiles + arcade font)        */
/* ------------------------------------------------------------------ */

static void draw_game_hud(void)
{
    /* Row 1: Top telemetry strip (cols 2..37) */
    ui_clear_row(1);
    ui_str(3, 1, "SONAR");

    ui_str(12, 1, "CAVE");
    for (uint8_t i = 0; i < 4; i++)
        ui_char((uint8_t)(17u + i), 1, (char)('0' + g_world.seed[i]));

    const char *zone;
    if (g_son.at_surface && g_son.sy == 0u) zone = "SURFACE";
    else if (g_son.sy <= 2u)                zone = "SHALLOW";
    else if (g_son.sy <= 5u)                zone = "MIDCAVE";
    else                                    zone = "ABYSS  ";
    ui_str(24, 1, zone);

    /* Threat LED + short tag */
    uint8_t led = UI_LED_GREEN;
    const char *st = "QUIET";
    if (end_reason == END_CAUGHT) {
        led = UI_LED_RED;
        st = "LOST!";
    } else if (end_reason == END_AIR) {
        led = UI_LED_RED;
        st = "NOAIR";
    } else if (end_reason == END_WIN) {
        led = UI_LED_CYAN;
        st = "CLEAR";
    } else if (g_hun.state == HS_CHASE || g_hun.state == HS_HUNT || hunt_linger > 0u) {
        led = (frame_cnt & 8u) ? UI_LED_RED : UI_LED_OFF;
        st = "HUNT!";
    } else if (g_hun.state == HS_DECOY) {
        led = UI_LED_CYAN;
        st = "DECOY";
    } else if (g_hun.state == HS_SEARCH) {
        led = UI_LED_GOLD;
        st = "SRCH ";
    }
    ui_tile(32, 1, led);
    ui_str(33, 1, st);

    /* Row 27: Primary submarine instrument readouts */
    ui_clear_row(27);
    ui_tile(3, 27, UI_ICO_GEM);
    ui_num(4, 27, g_son.held, 2, false);

    ui_tile(9, 27, UI_ICO_HOME);
    ui_num(10, 27, g_son.back, 2, false);
    ui_char(12, 27, '/');
    ui_num(13, 27, NPRIZES, 2, false);

    ui_tile(18, 27, UI_ICO_DECOY);
    ui_num(19, 27, g_dec.left, 1, true);

    ui_tile(23, 27, UI_ICO_SECTOR);
    ui_char(24, 27, (char)('A' + g_son.sx));
    ui_char(25, 27, (char)('0' + g_son.sy));

    ui_tile(29, 27, UI_ICO_AIR);
    bool low_blink = (g_son.air < 40u) && ((frame_cnt & 16u) != 0u);
    ui_draw_air_bar(30, 27, 8, g_son.air, AIR_MAX, low_blink);

    /* Row 28: Contextual status ticker */
    ui_clear_row(28);
    const char *line = "Z:PING  X:DECOY  TAB:CHART  P:PAUSE";
    if (ticker_timer > 0u && ticker_msg)
        line = ticker_msg;
    else if (g_son.filling)
        line = "AIR POCKET - REFILLING TANKS...";
    else if (g_son.air < 40u)
        line = "WARNING: AIR LOW! FIND SURFACE/POCKET";
    else if (g_hun.state == HS_CHASE)
        line = "ALERT: HUNTER IN PURSUIT! OUTRUN IT!";
    ui_center(28, line);

    hud_dirty = false;
}

/* ------------------------------------------------------------------ */
/* Title Screen                                                       */
/* ------------------------------------------------------------------ */

enum { ROW_DIVE, ROW_CAVE, ROW_QUIT, TITLE_ROWS };
static uint8_t t_sel;
static uint8_t t_rows; /* QUIT is there only if a launcher started us: without one, exit() stops a MiSTer, a Pocket, RetroArch or a web page for good */
static bool t_edit; /* the cave's digits: the arrows are theirs */

static void title_draw_menu(void)
{
    static const char *const plain[TITLE_ROWS] = {"DIVE", "CAVE: RANDOM", "QUIT"};
    for (uint8_t i = 0; i < t_rows; i++) {
        char buf[20] = "> ";
        strcat(buf, plain[i]);
        if (i == ROW_CAVE && !g_world.random_seed) {
            for (uint8_t k = 0; k < 4; k++)
                buf[8 + k] = (t_edit && k == t_cur_dig && (t_blink & 16u)) ? '_' : (char)('0' + g_world.seed[k]);
            buf[12] = 0;
        }
        strcat(buf, " <");
        if (i != t_sel) {
            buf[strlen(buf) - 2u] = 0;
            ui_center((uint8_t)(22u + i), buf + 2);
        } else {
            ui_center((uint8_t)(22u + i), buf);
        }
    }
}

#define HINTS 4u

static void title_draw_hint(uint8_t idx)
{
    static const char *const hints[HINTS + 1u] = {
        "FIND 40 PRIZES, BRING THEM UP",
        "A/Z: PING   X: DECOY   Y/TAB: CHART",
        "EVERY PING IS HEARD",
        "X: A RANDOM CAVE",
        "ARROWS: CAVE   A: DIVE   B: DONE"
    };
    static const uint8_t pals[HINTS + 1u] = {
        PAL_TXT_GOLD, PAL_TXT_WHITE, PAL_TXT_RED, PAL_TXT_CYAN, PAL_TXT_GREEN
    };
    video_set_ui_band_pal(2, pals[idx]);
    ui_center(20, hints[idx]);
}

static void enter_title(void)
{
    g_state = ST_TITLE;
    end_reason = END_NONE;
    t_r = 0;
    t_pause = 0;
    t_hun_t = 0;
    t_gem_t = 0;
    t_hint = 0;
    t_hint_last = 0xFFu;
    t_blink = 0;
    t_sel = ROW_DIVE;
    t_edit = false;

    video_set_mode(VID_TITLE);
    scope_bg_fill();
    ui_clear();

    /* Giant 4bpp scanline SONAR logo */
    ui_draw_logo(4, 2);
    ui_center(8, "A PING IN THE DARK");

    /* Subtle green scope divider at row 19 */
    for (uint8_t c = 4; c < 36; c++)
        ui_tile(c, 19, UI_SCAN_LINE);

    title_draw_menu();

    /* Persistent best dive */
    char bbuf[24] = "BEST DIVE: 00 OF 40";
    bbuf[11] = (g_save.best_dive >= 10u) ? (char)('0' + (g_save.best_dive / 10u)) : ' ';
    bbuf[12] = (char)('0' + (g_save.best_dive % 10u));
    ui_center(26, bbuf);

    ui_center(28, "RP6502 EDITION - JASON ROWE 2026");

    music_set_mask(0x7Fu);
    music_play(MUS_TITLE);
}

static void update_title(void)
{
    /* Stir RNG continuously so RANDOM dives depend on exact press timing */
    (void)rng_byte();

    /* Animated sonar ping demo in center of title scope */
    const int16_t cx = 160;
    const int16_t cy = 112;

    if (t_r == 0u && t_pause == 0u)
        sfx_player(SFX_PING, 2u);

    if (t_r < 54u) {
        t_r++;
        bool dim = (t_r > 38u);
        uint16_t fx_img = (uint16_t)(XRAM_IMG_FX + (dim ? FX_FRAME_BYTES : 0u));
        bool hide_flicker = (t_r > 44u && (frame_cnt & 1u));
        for (uint8_t k = 0; k < 24u; k++) {
            if (hide_flicker) {
                spr_hide((uint8_t)(SPR_RING_BASE + k));
            } else {
                uint8_t ang = (uint8_t)((uint16_t)k * 256u / 24u + (t_r >> 2));
                int16_t rx = cx + (int16_t)((cos256(ang) * (int16_t)t_r) >> 8) - 4;
                int16_t ry = cy + (int16_t)((sin256(ang) * (int16_t)t_r) >> 8) - 4;
                spr_place((uint8_t)(SPR_RING_BASE + k), fx_img, PAL_PING_GREEN,
                          MODE5_SIZE(8, 8), MODE5_4BPP, rx, ry);
            }
        }
        if (t_r == 34u) {
            t_gem_t = 72u;
            sfx_player(SFX_PRIZE_GLINT, 1u);
        }
        if (t_r == 40u)
            t_hun_t = 68u;
    } else {
        for (uint8_t k = 0; k < 24u; k++)
            spr_hide((uint8_t)(SPR_RING_BASE + k));
        if (++t_pause >= 60u) {
            t_pause = 0u;
            t_r = 0u;
        }
    }

    /* Bobbing player submarine */
    int16_t bob = (int16_t)((sin256((uint8_t)(frame_cnt << 1)) * 2) >> 8);
    uint8_t sf = (uint8_t)((frame_cnt >> 3) & 1u);
    spr_place(SPR_SUB, (uint16_t)(XRAM_IMG_SUB + sf * SUB_FRAME_BYTES),
              PAL_SUB, MODE5_SIZE(SUB_W, SUB_H), MODE5_4BPP, cx - 10, cy - 6 + bob);

    /* Glinting gold gem on the left as ring sweeps past */
    if (t_gem_t > 0u) {
        t_gem_t--;
        if (t_gem_t >= 20u || (frame_cnt & 2u) == 0u) {
            uint8_t gf = (uint8_t)((frame_cnt >> 3) & 3u);
            spr_place(SPR_GEM_BASE, (uint16_t)(XRAM_IMG_GEM + gf * GEM_FRAME_BYTES),
                      PAL_GEM, MODE5_SIZE(GEM_W, GEM_H), MODE5_4BPP, cx - 44, cy - 10);
        } else {
            spr_hide(SPR_GEM_BASE);
        }
    } else {
        spr_hide(SPR_GEM_BASE);
    }

    /* Lurking red hunter on the right as ring sweeps past */
    if (t_hun_t > 0u) {
        t_hun_t--;
        if (t_hun_t >= 20u || (frame_cnt & 2u) == 0u) {
            uint8_t hf = (uint8_t)((frame_cnt >> 3) & 1u);
            spr_place(SPR_HUNTER, (uint16_t)(XRAM_IMG_HUNTER + hf * HUNTER_FRAME_BYTES),
                      PAL_HUNTER, MODE5_SIZE(HUNTER_W, HUNTER_H),
                      (uint8_t)(MODE5_4BPP | MODE5_HFLIP), cx + 32, cy + 2 - bob);
        } else {
            spr_hide(SPR_HUNTER);
        }
    } else {
        spr_hide(SPR_HUNTER);
    }

    /* Rotating hint banner every 128 frames */
    if ((frame_cnt & 127u) == 0u)
        t_hint = (uint8_t)((t_hint + 1u) % HINTS);
    uint8_t hint = t_edit ? HINTS : t_hint;
    if (hint != t_hint_last) {
        title_draw_hint(hint);
        t_hint_last = hint;
    }

    bool dive = false;
    bool changed = true;
    if (in_pressed & IN_DECOY) {
        g_world.random_seed = true;
        t_edit = false;
    } else if (!t_edit && (in_pressed & (IN_UP | IN_DOWN))) {
        t_sel = (uint8_t)((t_sel + ((in_pressed & IN_DOWN) ? 1u : t_rows - 1u)) % t_rows);
    } else if (!t_edit && ((in_pressed & (IN_LEFT | IN_RIGHT)) || (t_sel == ROW_CAVE && (in_pressed & IN_PING)))) {
        t_sel = ROW_CAVE;
        t_edit = true;
        t_cur_dig = 0u;
        g_world.random_seed = false;
    } else if (in_pressed & IN_RIGHT) {
        if (t_cur_dig < 3u) t_cur_dig++;
    } else if (in_pressed & IN_LEFT) {
        if (t_cur_dig > 0u) t_cur_dig--;
    } else if (in_pressed & IN_UP) {
        g_world.seed[t_cur_dig] = (uint8_t)((g_world.seed[t_cur_dig] + 1u) % 10u);
    } else if (in_pressed & IN_DOWN) {
        g_world.seed[t_cur_dig] = (g_world.seed[t_cur_dig] == 0u) ? 9u : (uint8_t)(g_world.seed[t_cur_dig] - 1u);
    } else if ((in_pressed & IN_BACK) && (t_edit || t_rows > ROW_QUIT)) {
        t_sel = t_edit ? ROW_DIVE : ROW_QUIT; /* it only points there: nobody leaves by accident */
        t_edit = false;
    } else if ((in_pressed & IN_PING) && t_sel == ROW_QUIT) {
        music_stop();
        exit(0); /* back to the monitor, or a launcher */
    } else if (in_pressed & (IN_PING | IN_RESET)) {
        dive = t_sel != ROW_QUIT;
        changed = false;
    } else {
        changed = false;
    }
    if (changed) {
        t_blink = 0u;
        sfx_player(SFX_MENU_TICK, 3u);
    } else {
        t_blink++;
    }
    if (changed || (t_edit && (t_blink & 15u) == 0u))
        title_draw_menu();

    if (dive) {
        if (g_world.random_seed)
            roll_random_seed();
        for (uint8_t i = 0; i < 4; i++)
            g_save.last_seed[i] = g_world.seed[i];

        sonar_init_dive();
        end_reason = END_NONE;
        hunt_linger = 0u;
        click_cd = 0u;
        ticker_timer = 0u;
        ticker_msg = NULL;
        new_record = false;

        g_state = ST_PLAY;
        hud_bg_init_game();
        ui_clear();
        video_set_mode(VID_GAME);
        hud_dirty = true;
        draw_game_hud();

        music_set_mask(0x22u); /* Shallows: bass + hat */
        music_play(MUS_DIVE);
    }
}

/* ------------------------------------------------------------------ */
/* Sector Chart Overlay (RP6502 Enhancement)                          */
/* ------------------------------------------------------------------ */

static void enter_chart(void)
{
    g_state = ST_CHART;
    hud_bg_init_chart();
    ui_clear();
    video_set_mode(VID_CHART);

    char hdr[36] = "SONAR SECTOR CHART  CAVE #0000";
    for (uint8_t i = 0; i < 4; i++)
        hdr[26 + i] = (char)('0' + g_world.seed[i]);
    ui_center(1, hdr);

    /* Column labels A..J (each sector is 2 tiles wide: x = 6 + c*2) */
    for (uint8_t c = 0; c < WORLD_COLS; c++)
        ui_char((uint8_t)(6u + c * 2u), 4, (char)('A' + c));

    /* 10x10 sector grid (rows 6..24, cleanly above bottom divider at row 25) */
    for (uint8_t r = 0; r < WORLD_ROWS; r++) {
        uint8_t row = (uint8_t)(6u + r * 2u);
        ui_char(4, row, (char)('0' + r));
        for (uint8_t c = 0; c < WORLD_COLS; c++) {
            uint8_t s = (uint8_t)(r * WORLD_COLS + c);
            uint8_t col = (uint8_t)(6u + c * 2u);
            uint8_t t = UI_CH_UNVISITED;
            if (s == g_son.scr) {
                t = UI_CH_CUR;
            } else if (g_world.scr_visited[s]) {
                if (s == g_world.start_scr) {
                    t = UI_CH_SURF;
                } else if (g_world.scr_has_prize[s]) {
                    t = UI_CH_PRIZE;
                } else if (g_world.scr_has_air[s]) {
                    t = UI_CH_AIR;
                } else {
                    /* Combine left & right room external openings into N/E/S/W mask */
                    uint8_t ml = g_world.rmask[(uint8_t)(s * 2u)];
                    uint8_t mr = g_world.rmask[(uint8_t)(s * 2u + 1u)];
                    uint8_t sm = (uint8_t)(((ml | mr) & 1u) | (mr & 2u) | ((ml | mr) & 4u) | (ml & 8u));
                    t = (uint8_t)(UI_CH_BASE + sm);
                }
            }
            ui_tile(col, row, t);
        }
    }

    /* Legend on right side (cols 27..37) */
    ui_str(27, 6,  "LEGEND");
    ui_tile(27, 8,  UI_CH_CUR);   ui_str(29, 8,  "YOU");
    ui_tile(27, 10, UI_CH_SURF);  ui_str(29, 10, "SURFACE");
    ui_tile(27, 12, UI_CH_PRIZE); ui_str(29, 12, "PRIZE");
    ui_tile(27, 14, UI_CH_AIR);   ui_str(29, 14, "AIR");
    ui_tile(27, 16, UI_CH_BASE + 15); ui_str(29, 16, "VISITED");
    ui_tile(27, 18, UI_CH_UNVISITED); ui_str(29, 18, "DARK");

    ui_str(27, 21, "HOME:");
    ui_num(32, 21, g_son.back, 2, false);
    ui_str(34, 21, "/40");

    ui_str(27, 23, "HELD:");
    ui_num(32, 23, g_son.held, 2, false);

    /* Footer */
    char foot[38] = "EXPLORED 000/100   TAB/B: RESUME";
    uint8_t vc = g_world.visited_count;
    foot[9]  = (vc >= 100u) ? '1' : ' ';
    foot[10] = (vc >= 10u) ? (char)('0' + ((vc / 10u) % 10u)) : ' ';
    foot[11] = (char)('0' + (vc % 10u));
    ui_center(27, foot);
}

static void enter_quit_confirm(game_state_t from);

static void update_chart(void)
{
    /* Blink current sector tile */
    uint8_t row = (uint8_t)(6u + g_son.sy * 2u);
    uint8_t col = (uint8_t)(6u + g_son.sx * 2u);
    ui_tile(col, row, (frame_cnt & 16u) ? UI_CH_CUR : UI_CH_BASE + 15);

    if (in_pressed & (IN_CHART | IN_DECOY | IN_PING | IN_BACK)) {
        sfx_player(SFX_MENU_TICK, 3u);
        g_state = ST_PLAY;
        hud_bg_init_game();
        ui_clear();
        video_set_mode(VID_GAME);
        cave_mark_all();
        hud_dirty = true;
        draw_game_hud();
    } else if (in_pressed & IN_RESET) {
        enter_quit_confirm(ST_CHART);
    }
}

/* ------------------------------------------------------------------ */
/* Gameplay: Events, Music Director, Sprites                          */
/* ------------------------------------------------------------------ */

static void update_music_director(void)
{
    if (end_reason != END_NONE)
        return;

    if (g_hun.state == HS_CHASE || g_hun.state == HS_HUNT) {
        hunt_linger = 30u; /* 30 * 4 = 120 frames (2 seconds) */
    } else if (hunt_linger > 0u) {
        hunt_linger--;
    }

    /* Dive & Hunt use 6 channels (0=lead, 1=bass, 2=arp, 3=pad, 4=drums, 5=hat); Title uses 0..6 */
    if (hunt_linger > 0u) {
        uint8_t d = hunter_dist_to_sub(NULL, NULL);
        uint8_t mask = (d < 16u) ? 0x3Fu : ((d < 32u) ? 0x36u : 0x32u);
        music_set_mask(mask);
        music_play(MUS_HUNT);
    } else {
        uint8_t mask = (g_son.sy <= 2u) ? 0x22u : ((g_son.sy <= 5u) ? 0x3Au : 0x3Fu);
        music_set_mask(mask);
        music_play(MUS_DIVE);
    }
}

static void trigger_dive_end(uint8_t why)
{
    end_reason = why;
    over_timer = 150u; /* 2.5s dramatic beat before Finale */
    g_state = ST_OVER_DELAY;
    g_hun.blip_t = 0u;
    hud_dirty = true;

    if (why == END_WIN) {
        sfx_player(SFX_VICTORY, 9u);
        set_ticker("ALL 40 PRIZES HOME! WELL DONE!", 160u);
    } else {
        music_stop();
        sfx_enemy(SFX_CAUGHT, 9u);
        set_ticker(why == END_CAUGHT ? "SOMETHING IN THE DARK FOUND YOU!" : "OUT OF AIR! THE DIVE IS OVER!", 160u);
    }
}

static void dispatch_events(void)
{
    uint8_t ev = g_son.event;
    if (ev == EV_NONE)
        return;
    g_son.event = EV_NONE;

    switch (ev) {
    case EV_PRIZE_GET:
        sfx_player(SFX_PRIZE_GET, 6u);
        set_ticker("PRIZE ABOARD! BRING IT TO SURFACE", 120u);
        break;
    case EV_PRIZE_HOME:
        sfx_player(SFX_PRIZE_HOME, 7u);
        set_ticker("PRIZES BANKED AT SURFACE!", 120u);
        break;
    case EV_WIN:
        trigger_dive_end(END_WIN);
        break;
    case EV_HUD:
        hud_dirty = true;
        break;
    case EV_CAUGHT:
        trigger_dive_end(END_CAUGHT);
        break;
    case EV_NO_AIR:
        trigger_dive_end(END_AIR);
        break;
    case EV_HUN_ENTER:
        sfx_enemy(SFX_DREAD, 5u);
        hud_dirty = true;
        break;
    case EV_FIRST_SEEN:
        sfx_enemy(SFX_STING, 7u);
        set_ticker("CONTACT! SOMETHING MOVES IN THE DARK!", 130u);
        break;
    case EV_PRIZE_GLINT:
        sfx_player(SFX_PRIZE_GLINT, 2u);
        break;
    case EV_DECOY_PING:
        sfx_player(SFX_DECOY_PING, 3u);
        break;
    case EV_HUN_FOUND:
        sfx_enemy(SFX_STING, 8u);
        set_ticker("SONAR LOCK! HUNTER FOUND YOU!", 130u);
        break;
    case EV_DECOY_DROP:
        sfx_player(SFX_DECOY_DROP, 5u);
        set_ticker("DECOY DEPLOYED - GET CLEAR!", 100u);
        break;
    case EV_BOOM:
        sfx_enemy(SFX_BOOM, 8u);
        set_ticker("DECOY DETONATED - HUNTER DESTROYED!", 140u);
        break;
    case EV_BUMP:
        sfx_enemy(SFX_BUMP, 1u);
        break;
    default:
        break;
    }
}

static void render_game_sprites(bool caught_flash)
{
    int16_t sx = (int16_t)(g_son.sub_x >> 8);
    int16_t sy = (int16_t)(g_son.sub_y >> 8) + PLAY_Y0;

    /* 0. Player submarine (20x12, animated propeller) */
    uint8_t sframe = g_son.joy ? (uint8_t)((frame_cnt >> 2) & 1u) : (uint8_t)((frame_cnt >> 4) & 1u);
    uint8_t sopt = (uint8_t)(MODE5_4BPP | (g_son.face ? MODE5_HFLIP : 0u));
    spr_place(SPR_SUB, (uint16_t)(XRAM_IMG_SUB + sframe * SUB_FRAME_BYTES),
              PAL_SUB, MODE5_SIZE(SUB_W, SUB_H), sopt, sx - 10, sy - 6);

    /* 1. Hunter submarine blip */
    if (caught_flash && end_reason == END_CAUGHT && (frame_cnt & 4u)) {
        spr_place(SPR_HUNTER, XRAM_IMG_HUNTER, PAL_HUNTER,
                  MODE5_SIZE(HUNTER_W, HUNTER_H), MODE5_4BPP, sx - 10, sy - 6);
    } else if (g_hun.blip_t > 0u && (g_hun.blip_t >= 20u || (frame_cnt & 2u) == 0u)) {
        uint8_t hframe = (uint8_t)((frame_cnt >> 2) & 1u);
        uint8_t hopt = (uint8_t)(MODE5_4BPP | (g_hun.blip_f ? MODE5_HFLIP : 0u));
        spr_place(SPR_HUNTER, (uint16_t)(XRAM_IMG_HUNTER + hframe * HUNTER_FRAME_BYTES),
                  PAL_HUNTER, MODE5_SIZE(HUNTER_W, HUNTER_H), hopt,
                  (int16_t)g_hun.blip_x - 10, (int16_t)g_hun.blip_y + PLAY_Y0 - 6);
    } else {
        spr_hide(SPR_HUNTER);
    }

    /* 2..5. Gold treasure gems (12x12, sparkling 4-frame animation) */
    for (uint8_t i = 0; i < PRIZE_SLOTS; i++) {
        uint8_t pt = g_son.p_t[i];
        if (pt > 0u && (pt >= 25u || (frame_cnt & 2u) == 0u)) {
            uint8_t gf = (uint8_t)(((frame_cnt >> 3) + i) & 3u);
            spr_place((uint8_t)(SPR_GEM_BASE + i),
                      (uint16_t)(XRAM_IMG_GEM + gf * GEM_FRAME_BYTES),
                      PAL_GEM, MODE5_SIZE(GEM_W, GEM_H), MODE5_4BPP,
                      (int16_t)g_son.p_x[i] - 6, (int16_t)g_son.p_y[i] + PLAY_Y0 - 6);
        } else {
            spr_hide((uint8_t)(SPR_GEM_BASE + i));
        }
    }

    /* 6..8. Decoy beacons in current screen (12x12) */
    for (uint8_t i = 0; i < DECOY_MAX; i++) {
        decoy_t *d = &g_dec.slot[i];
        if (d->on && d->scr == g_son.scr) {
            uint8_t df = d->flash ? 2u : ((frame_cnt & 16u) ? 1u : 0u);
            spr_place((uint8_t)(SPR_DEC_BASE + i),
                      (uint16_t)(XRAM_IMG_DECOY + df * DECOY_FRAME_BYTES),
                      PAL_DECOY, MODE5_SIZE(DECOY_W, DECOY_H), MODE5_4BPP,
                      (int16_t)d->x - 6, (int16_t)d->y + PLAY_Y0 - 6);
        } else {
            spr_hide((uint8_t)(SPR_DEC_BASE + i));
        }
    }

    /* 9..12. Off-screen hunter ping bearing pips (1..4 crimson radar dots) */
    bool show_bear = (g_hun.b_t > 0u) && (g_hun.b_t >= 30u || (frame_cnt & 2u) == 0u);
    for (uint8_t i = 0; i < 4u; i++) {
        if (show_bear && i < g_hun.b_n) {
            uint8_t bf = (i < 2u) ? 2u : 3u; /* larger pip closer, smaller farther */
            spr_place((uint8_t)(SPR_BEAR_BASE + i),
                      (uint16_t)(XRAM_IMG_FX + bf * FX_FRAME_BYTES),
                      PAL_PING_RED, MODE5_SIZE(8, 8), MODE5_4BPP,
                      g_hun.b_x[i] - 4, g_hun.b_y[i] + PLAY_Y0 - 4);
        } else {
            spr_hide((uint8_t)(SPR_BEAR_BASE + i));
        }
    }

    /* 13. Underwater decoy detonation shockwave (24x24, 4 frames) */
    if (g_hun.boom_t > 0u) {
        uint8_t bf = (uint8_t)((24u - g_hun.boom_t) / 6u);
        if (bf >= BOOM_FRAMES) bf = BOOM_FRAMES - 1u;
        spr_place(SPR_BOOM, (uint16_t)(XRAM_IMG_BOOM + bf * BOOM_FRAME_BYTES),
                  PAL_PING_CYAN, MODE5_SIZE(BOOM_W, BOOM_H), MODE5_4BPP,
                  g_hun.boom_x - 12, g_hun.boom_y + PLAY_Y0 - 12);
    } else {
        spr_hide(SPR_BOOM);
    }

    /* 14..19. Rising engine wake & air-pocket bubbles */
    for (uint8_t i = 0; i < MAX_BUBBLES; i++) {
        bubble_t *b = &g_son.bubbles[i];
        if (b->life > 0u) {
            uint8_t bf = b->big ? 5u : 4u;
            spr_place((uint8_t)(SPR_BUB_BASE + i),
                      (uint16_t)(XRAM_IMG_FX + bf * FX_FRAME_BYTES),
                      PAL_PING_GREEN, MODE5_SIZE(8, 8), MODE5_4BPP,
                      b->x - 4, b->y + PLAY_Y0 - 4);
        } else {
            spr_hide((uint8_t)(SPR_BUB_BASE + i));
        }
    }

    /* 20..35. Live expanding 16-spark sonar wavefront ring! */
    uint8_t rpal = (g_son.ping_kind == PING_HUNTER) ? PAL_PING_RED :
                   ((g_son.ping_kind == PING_DECOY) ? PAL_PING_CYAN : PAL_PING_GREEN);
    uint8_t rframe = (g_son.ping_dist > 36u) ? 1u : 0u;
    uint16_t rimg = (uint16_t)(XRAM_IMG_FX + rframe * FX_FRAME_BYTES);
    for (uint8_t k = 0; k < 16u; k++) {
        uint8_t ri = (uint8_t)(k << 2);
        if (g_son.ping_steps > 0u && g_son.ralive[ri]) {
            int16_t rpx = (int16_t)(g_son.rx[ri] >> 8);
            int16_t rpy = (int16_t)(g_son.ry[ri] >> 8);
            spr_place((uint8_t)(SPR_RING_BASE + k), rimg, rpal,
                      MODE5_SIZE(8, 8), MODE5_4BPP, rpx - 4, rpy + PLAY_Y0 - 4);
        } else {
            spr_hide((uint8_t)(SPR_RING_BASE + k));
        }
    }
    for (uint8_t k = 16u; k < 24u; k++)
        spr_hide((uint8_t)(SPR_RING_BASE + k));
}

static bool to_title; /* the line that's chosen */

static void pause_draw(void)
{
    ui_center(16, to_title ? "RESUME" : "> RESUME <");
    ui_center(18, to_title ? "> TITLE SCREEN <" : "TITLE SCREEN");
    video_set_ui_band_pal(3, to_title ? PAL_TXT_WHITE : PAL_TXT_GREEN);
    video_set_ui_band_pal(4, to_title ? PAL_TXT_GREEN : PAL_TXT_WHITE);
}

static void enter_quit_confirm(game_state_t from)
{
    sfx_player(SFX_MENU_TICK, 5u);
    quit_return_state = from;
    g_state = ST_QUIT_CONFIRM;

    if (from == ST_CHART) {
        hud_bg_init_game();
        ui_clear();
        cave_mark_all();
        draw_game_hud();
        render_game_sprites(false);
    }

    hud_bg_init_quit();
    for (uint8_t r = 10u; r < 20u; r++)
        ui_clear_row(r);

    ui_center(11, "PAUSED");
    ui_center(14, g_son.held ? "LEAVING LOSES THE PRIZES ABOARD!"
                             : "LEAVING ENDS THIS DIVE");
    video_set_mode(VID_QUIT);
    to_title = false;
    pause_draw();
}

static void update_quit_confirm(void)
{
    if (in_pressed & (IN_UP | IN_DOWN)) {
        to_title = !to_title;
        pause_draw();
        sfx_player(SFX_MENU_TICK, 3u);
    } else if ((in_pressed & IN_PING) && to_title) {
        sfx_player(SFX_MENU_TICK, 5u);
        enter_title();
    } else if (in_pressed & (IN_PING | IN_RESET | IN_BACK)) { /* Start goes on, whatever is chosen */
        sfx_player(SFX_MENU_TICK, 4u);
        if (quit_return_state == ST_CHART) {
            enter_chart();
        } else {
            g_state = ST_PLAY;
            hud_bg_init_game();
            for (uint8_t r = 10u; r < 20u; r++)
                ui_clear_row(r);
            video_set_mode(VID_GAME);
            cave_mark_all();
            hud_dirty = true;
            draw_game_hud();
            render_game_sprites(false);
        }
    }
}

static void update_play(void)
{
    if (in_pressed & IN_RESET) {
        enter_quit_confirm(ST_PLAY);
        return;
    }
    if (in_pressed & IN_CHART) {
        sfx_player(SFX_MENU_TICK, 3u);
        enter_chart();
        return;
    }

    g_son.joy = (uint8_t)(in_held & 0x0Fu);
    sonar_move();
    sonar_tick();
    hunter_tick();
    decoy_tick();

    /* Player ping (Button 1) */
    if (in_pressed & IN_PING) {
        sonar_ping((uint16_t)(g_son.sub_x >> 8), (uint16_t)(g_son.sub_y >> 8), PING_SUB);
        hunter_hear_sub();
        sfx_player(SFX_PING, 4u);
        hud_dirty = true;
    }

    /* Player decoy (Button 2) */
    if (in_pressed & IN_DECOY)
        decoy_drop();

    /* Dispatch pending events */
    dispatch_events();

    /* Hunter ping audio */
    if (g_hun.psnd) {
        sfx_enemy(g_hun.psnd == 2u ? SFX_HPING_NEAR : SFX_HPING_FAR, 6u);
        g_hun.psnd = 0u;
    }

    /* Live channel-6 underwater synthesis: chase clicks, bubbles, low-air pip, cave echoes */
    if (g_hun.state == HS_CHASE || g_hun.state == HS_HUNT) {
        if (click_cd > 0u) {
            click_cd--;
        } else {
            sfx_click();
            click_cd = (uint8_t)((g_hun.hlen >> 1) + 6u);
        }
    } else if (g_son.filling) {
        if ((frame_cnt & 3u) == 0u)
            sfx_bubble(rng_byte());
    } else if (g_son.air < 40u) {
        if ((frame_cnt & 31u) == 0u)
            sfx_air_pip();
    } else if (g_son.ping_hits > 0u) {
        sfx_echo(g_son.ping_dist, g_son.ping_hits);
    }

    if ((frame_cnt & 3u) == 0u)
        update_music_director();

    if (ticker_timer > 0u) {
        if (--ticker_timer == 0u)
            hud_dirty = true;
    }

    /* Blink air gauge / hunt LED periodically */
    if ((frame_cnt & 15u) == 0u && (g_son.air < 40u || g_hun.state == HS_CHASE || g_hun.state == HS_HUNT || hunt_linger > 0u))
        hud_dirty = true;

    if (hud_dirty)
        draw_game_hud();

    render_game_sprites(false);
}

/* ------------------------------------------------------------------ */
/* Finale Screen                                                      */
/* ------------------------------------------------------------------ */

static void enter_finale(void)
{
    g_state = ST_FINALE;
    sfx_stop_all();

    if (g_son.back > g_save.best_dive) {
        g_save.best_dive = g_son.back;
        new_record = true;
    }
    if (end_reason == END_WIN && g_save.caves_cleared < 255u)
        g_save.caves_cleared++;
    save_store();

    video_set_mode(VID_FINALE);
    scope_bg_fill();
    ui_clear();

    if (end_reason == END_WIN) {
        video_set_ui_band_pal(0, PAL_TXT_GREEN);
        ui_center(5, "ALL 40 PRIZES ARE HOME!");
        ui_center(9, "THE CAVES ARE QUIET AGAIN");
        music_set_mask(0x7Fu);
        music_play(MUS_TITLE);
    } else {
        video_set_ui_band_pal(0, PAL_TXT_RED);
        ui_center(5, "THE DIVE IS OVER");
        ui_center(9, end_reason == END_CAUGHT ? "SOMETHING IN THE DARK FOUND YOU" : "YOUR AIR RAN OUT");
        music_stop();
    }

    char pbuf[28] = "PRIZES HOME:  0 OF 40";
    pbuf[13] = (g_son.back >= 10u) ? (char)('0' + (g_son.back / 10u)) : ' ';
    pbuf[14] = (char)('0' + (g_son.back % 10u));
    ui_center(13, pbuf);

    char bbuf[28] = "BEST DIVE:  0 OF 40";
    bbuf[11] = (g_save.best_dive >= 10u) ? (char)('0' + (g_save.best_dive / 10u)) : ' ';
    bbuf[12] = (char)('0' + (g_save.best_dive % 10u));
    ui_center(15, new_record ? "NEW RECORD!" : bbuf);

    char cbuf[20] = "CAVE NUMBER: 0000";
    for (uint8_t i = 0; i < 4; i++)
        cbuf[13 + i] = (char)('0' + g_world.seed[i]);
    ui_center(18, cbuf);

    char ebuf[28] = "SECTORS EXPLORED:   0/100";
    uint8_t vc = g_world.visited_count;
    ebuf[18] = (vc >= 100u) ? '1' : ' ';
    ebuf[19] = (vc >= 10u) ? (char)('0' + ((vc / 10u) % 10u)) : ' ';
    ebuf[20] = (char)('0' + (vc % 10u));
    ui_center(20, ebuf);

    /* Decorative sprites on Finale screen */
    spr_place(SPR_SUB, XRAM_IMG_SUB, PAL_SUB, MODE5_SIZE(SUB_W, SUB_H), MODE5_4BPP, 150, 184);
    if (end_reason == END_WIN) {
        spr_place(SPR_GEM_BASE, XRAM_IMG_GEM, PAL_GEM, MODE5_SIZE(GEM_W, GEM_H), MODE5_4BPP, 118, 184);
        spr_place(SPR_GEM_BASE + 1, XRAM_IMG_GEM, PAL_GEM, MODE5_SIZE(GEM_W, GEM_H), MODE5_4BPP, 190, 184);
    } else if (end_reason == END_CAUGHT) {
        spr_place(SPR_HUNTER, XRAM_IMG_HUNTER, PAL_HUNTER, MODE5_SIZE(HUNTER_W, HUNTER_H),
                  (uint8_t)(MODE5_4BPP | MODE5_HFLIP), 184, 184);
    }
}

static void update_finale(void)
{
    if ((frame_cnt & 32u) != 0u)
        ui_center(26, "PRESS FIRE TO CONTINUE");
    else
        ui_clear_row(26);

    if (in_pressed & (IN_PING | IN_RESET | IN_BACK))
        enter_title();
}

/* ------------------------------------------------------------------ */
/* Main Loop                                                          */
/* ------------------------------------------------------------------ */

int main(void)
{
    t_rows = ria_attr_get(RIA_ATTR_LAUNCHER) > 0 ? TITLE_ROWS : ROW_QUIT;
    input_init();
    music_init();
    sfx_init();
    world_init();
    save_load();
    video_init();

    g_world.random_seed = true;
    for (uint8_t i = 0; i < 4; i++)
        g_world.seed[i] = g_save.last_seed[i];

    enter_title();

    for (;;) {
        wait_vsync();
        frame_cnt++;

        input_update();
        music_update();
        sfx_update();

        switch (g_state) {
        case ST_TITLE:
            update_title();
            video_animate(frame_cnt, VID_TITLE, 0u);
            break;

        case ST_PLAY:
            update_play();
            video_animate(frame_cnt, VID_GAME, g_son.sy);
            break;

        case ST_CHART:
            update_chart();
            break;

        case ST_QUIT_CONFIRM:
            update_quit_confirm();
            break;

        case ST_OVER_DELAY:
            if (hud_dirty)
                draw_game_hud();
            render_game_sprites(true);
            video_animate(frame_cnt, VID_GAME, g_son.sy);
            if ((in_pressed & IN_RESET) || --over_timer == 0u)
                enter_finale();
            break;

        case ST_FINALE:
            update_finale();
            break;
        }

        video_commit();
    }
}
