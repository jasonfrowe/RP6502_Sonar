#include <rp6502.h>
#include <stdbool.h>
#include "opl.h"
#include "xram.h"

#define SFX_OFFSETS
#include "sfx.h"

#define SAMPLES_PER_FRAME 735u

_Static_assert(SFX_BLOB_SIZE <= SFX_DATA_MAX, "Grow SFX_DATA_MAX in xram.h");

typedef struct {
    uint16_t ptr;
    uint16_t wait;
    uint8_t priority;
    uint8_t key_reg;
    bool triggered;
} channel_t;

static channel_t ch_player = {.key_reg = 0xB7};
static channel_t ch_enemy  = {.key_reg = 0xB8};

/* Live OPL2 channel 6 (mod=0x10, car=0x13) for echoes, chase clicks, bubbles, air pip */
static uint8_t ch6_timer;
static uint8_t ch6_pri;

void sfx_init(void)
{
    ch_player.priority = 0;
    ch_enemy.priority = 0;
    ch6_timer = 0;
    ch6_pri = 0;
}

void sfx_stop_all(void)
{
    sfx_init();
    opl_write(0xB6, 0);
    opl_write(0xB7, 0);
    opl_write(0xB8, 0);
}

static void play_stream(channel_t *c, uint8_t id, uint8_t priority)
{
    if (c->priority && priority < c->priority)
        return;
    if (c->triggered && priority <= c->priority)
        return;
    c->triggered = true;
    opl_write(c->key_reg, 0);
    c->ptr = (uint16_t)(XRAM_SFX_DATA + sfx_offsets[id]);
    c->wait = 0;
    c->priority = priority;
}

void sfx_player(uint8_t id, uint8_t priority)
{
    play_stream(&ch_player, id, priority);
}

void sfx_enemy(uint8_t id, uint8_t priority)
{
    play_stream(&ch_enemy, id, priority);
}

static void ch6_tone(uint8_t pri, uint8_t dur, uint8_t car_tl, uint8_t mod_tl,
                     uint8_t fb, uint8_t fnum_lo, uint8_t blk_hi)
{
    if (ch6_timer && pri < ch6_pri)
        return;
    opl_write(0xB6, 0);
    opl_write(0x20 + 0x10, 0x01); /* mod mult=1, percussive */
    opl_write(0x20 + 0x13, 0x01); /* car mult=1, percussive */
    opl_write(0x40 + 0x10, mod_tl);
    opl_write(0x40 + 0x13, car_tl);
    opl_write(0x60 + 0x10, 0xFA); /* fast attack, quick decay */
    opl_write(0x60 + 0x13, 0xFA);
    opl_write(0x80 + 0x10, 0xAA);
    opl_write(0x80 + 0x13, 0xAA);
    opl_write(0xE0 + 0x10, 0x00);
    opl_write(0xE0 + 0x13, 0x00);
    opl_write(0xC6, (uint8_t)(fb << 1));
    opl_write(0xA6, fnum_lo);
    opl_write(0xB6, (uint8_t)(0x20u | blk_hi));
    ch6_timer = dur;
    ch6_pri = pri;
}

void sfx_echo(uint8_t dist, uint8_t hits)
{
    /* Lower pitch & softer the farther the sonar ring has travelled */
    uint8_t d = dist >> 3; /* 0..11 */
    static const uint16_t f_tbl[12] = {
        480, 440, 405, 370, 340, 310, 285, 260, 240, 220, 200, 185
    };
    if (d > 11) d = 11;
    uint16_t f = f_tbl[d];
    uint8_t tl = (hits >= 5) ? 14u : (uint8_t)(28u - hits * 3u);
    ch6_tone(1, 3, tl, 28, 1, (uint8_t)(f & 0xFFu), (uint8_t)((3u << 2) | (f >> 8)));
}

void sfx_click(void)
{
    /* Sharp hunter sonar-lock click */
    ch6_tone(4, 2, 8, 6, 5, 0x40, (uint8_t)((5u << 2) | 0x02u));
}

void sfx_bubble(uint8_t rnd)
{
    /* Gentle rising underwater air-pocket bubble pop */
    uint16_t f = (uint16_t)(300u + (uint16_t)(rnd & 7u) * 42u);
    ch6_tone(2, 3, 14, 30, 0, (uint8_t)(f & 0xFFu), (uint8_t)((4u << 2) | (f >> 8)));
}

void sfx_air_pip(void)
{
    /* Crisp low-air warning pip */
    ch6_tone(3, 3, 10, 32, 0, 0x80, (uint8_t)((5u << 2) | 0x02u));
}

static void advance(channel_t *c)
{
    c->triggered = false;
    if (!c->priority)
        return;
    uint16_t budget = SAMPLES_PER_FRAME;
    while (budget) {
        if (c->wait) {
            uint16_t step = (c->wait > budget) ? budget : c->wait;
            c->wait -= step;
            budget -= step;
            continue;
        }
        uint8_t cmd = xram0_peek8(c->ptr);
        uint16_t arg = xram0_peek16((uint16_t)(c->ptr + 1u));
        if (cmd == 0x5Au) {
            opl_write((uint8_t)arg, (uint8_t)(arg >> 8));
            c->ptr += 3u;
        } else if (cmd == 0x61u) {
            c->wait = arg;
            c->ptr += 3u;
        } else {
            c->priority = 0;
            return;
        }
    }
}

void sfx_update(void)
{
    advance(&ch_player);
    advance(&ch_enemy);
    if (ch6_timer) {
        if (--ch6_timer == 0) {
            opl_write(0xB6, 0);
            ch6_pri = 0;
        }
    }
}
