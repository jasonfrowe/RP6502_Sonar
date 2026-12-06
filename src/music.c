#include <rp6502.h>
#include <stddef.h>
#include <string.h>
#include "music.h"
#include "opl.h"
#include "vgm.h"
#include "xram.h"

static vgm_player_t player;
static uint8_t cur_song;
static uint8_t cur_mask;

static const char *song_path(uint8_t id)
{
    switch (id) {
    case MUS_TITLE: return "ROM:Title.vgm";
    case MUS_DIVE:  return "ROM:Dive.vgm";
    case MUS_HUNT:  return "ROM:Hunt.vgm";
    default:        return NULL;
    }
}

void music_init(void)
{
    memset(&player, 0, sizeof(player));
    player.fd = -1;
    player.voice_mask = 0x3Fu;
    cur_song = MUS_NONE;
    cur_mask = 0x3Fu;
    xreg_ria_opl(XRAM_OPL);
    opl_init();
}

void music_stop(void)
{
    if (player.fd >= 0)
        vgm_close(&player);
    player.fd = -1;
    cur_song = MUS_NONE;
    for (uint8_t ch = 0; ch < 6; ch++)
        opl_write((uint8_t)(0xB0u + ch), 0);
}

void music_play(uint8_t song_id)
{
    if (song_id == cur_song)
        return;
    music_stop();
    const char *path = song_path(song_id);
    if (!path)
        return;
    player.voice_mask = cur_mask;
    if (vgm_open(&player, path))
        cur_song = song_id;
}

void music_set_mask(uint8_t voice_mask)
{
    uint8_t dropped = (uint8_t)(cur_mask & ~voice_mask);
    cur_mask = voice_mask;
    player.voice_mask = voice_mask;
    for (uint8_t ch = 0; ch < 6; ch++) {
        if (dropped & (uint8_t)(1u << ch))
            opl_write((uint8_t)(0xB0u + ch), 0);
    }
}

void music_update(void)
{
    bool ended = false;
    if (player.fd < 0)
        return;
    vgm_update(&player, 735u, &ended);
    if (ended && !vgm_restart(&player))
        music_stop();
}

uint8_t music_current(void)
{
    return cur_song;
}
