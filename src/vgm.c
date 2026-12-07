#include "vgm.h"

#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>

#include "opl.h"

#define VGM_SEEK_SET 0
#define VGM_MAX_COMMANDS_PER_UPDATE 256u

static uint32_t read_u32_le(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8u) |
           ((uint32_t)p[2] << 16u) | ((uint32_t)p[3] << 24u);
}

static int fill_buffer(vgm_player_t *player)
{
    int got = read(player->fd, player->buffer, sizeof(player->buffer));
    if (got <= 0)
        return got;
    player->buffer_pos = 0;
    player->buffer_size = (uint16_t)got;
    return got;
}

static bool read_byte(vgm_player_t *player, uint8_t *out)
{
    if (player->buffer_pos >= player->buffer_size) {
        if (fill_buffer(player) <= 0)
            return false;
    }
    *out = player->buffer[player->buffer_pos++];
    return true;
}

static bool skip_bytes(vgm_player_t *player, uint32_t count)
{
    uint8_t b;
    while (count--) {
        if (!read_byte(player, &b))
            return false;
    }
    return true;
}

static bool seek_data_start(vgm_player_t *player)
{
    if (lseek(player->fd, (long)player->data_offset, VGM_SEEK_SET) < 0)
        return false;
    player->buffer_pos = 0;
    player->buffer_size = 0;
    player->wait_samples = 0;
    player->reached_end = false;
    return true;
}

bool vgm_open(vgm_player_t *player, const char *path)
{
    uint8_t header[0x80];
    uint8_t mask = player->voice_mask ? player->voice_mask : 0x7Fu;

    memset(player, 0, sizeof(*player));
    player->fd = -1;
    player->loop_enabled = true;
    player->voice_mask = mask;

    player->fd = open(path, O_RDONLY);
    if (player->fd < 0)
        return false;

    int got = read(player->fd, header, sizeof(header));
    if (got < 0x40 || memcmp(header, "Vgm ", 4) != 0) {
        vgm_close(player);
        return false;
    }

    uint32_t data_rel = read_u32_le(&header[0x34]);
    player->data_offset = (data_rel == 0) ? 0x40u : (0x34u + data_rel);

    uint32_t loop_rel = read_u32_le(&header[0x1C]);
    if (loop_rel != 0) {
        player->has_loop = true;
        player->loop_offset = 0x1Cu + loop_rel;
    }

    if (!seek_data_start(player)) {
        vgm_close(player);
        return false;
    }
    return true;
}

bool vgm_restart(vgm_player_t *player)
{
    if (player->fd < 0)
        return false;
    return seek_data_start(player);
}

void vgm_close(vgm_player_t *player)
{
    if (player->fd >= 0) {
        close(player->fd);
        player->fd = -1;
    }
    player->buffer_pos = 0;
    player->buffer_size = 0;
    player->wait_samples = 0;
    player->reached_end = false;
}

static bool parse_next_command(vgm_player_t *player, bool *track_ended)
{
    uint8_t cmd;
    if (!read_byte(player, &cmd)) {
        *track_ended = true;
        player->reached_end = true;
        return false;
    }

    if (cmd >= 0x70 && cmd <= 0x7F) {
        player->wait_samples = (uint32_t)((cmd & 0x0Fu) + 1u);
        return true;
    }

    switch (cmd) {
    case 0x5A: {
        uint8_t reg, value;
        if (!read_byte(player, &reg) || !read_byte(player, &value)) {
            *track_ended = true;
            player->reached_end = true;
            return false;
        }
        if (reg >= 0xB0u && reg <= 0xB6u) {
            uint8_t ch = (uint8_t)(reg - 0xB0u);
            if (!(player->voice_mask & (uint8_t)(1u << ch)))
                value &= (uint8_t)~0x20u;
        }
        opl_write(reg, value);
        return true;
    }
    case 0x61: {
        uint8_t lo, hi;
        if (!read_byte(player, &lo) || !read_byte(player, &hi)) {
            *track_ended = true;
            player->reached_end = true;
            return false;
        }
        player->wait_samples = (uint32_t)lo | ((uint32_t)hi << 8u);
        return true;
    }
    case 0x62:
        player->wait_samples = 735u;
        return true;
    case 0x63:
        player->wait_samples = 882u;
        return true;
    case 0x66:
        if (player->has_loop && player->loop_enabled) {
            if (lseek(player->fd, (long)player->loop_offset, VGM_SEEK_SET) >= 0) {
                player->buffer_pos = 0;
                player->buffer_size = 0;
                return true;
            }
        }
        *track_ended = true;
        player->reached_end = true;
        return false;
    case 0x67: {
        uint8_t h[6];
        for (uint8_t i = 0; i < 6; i++) {
            if (!read_byte(player, &h[i])) {
                *track_ended = true;
                player->reached_end = true;
                return false;
            }
        }
        if (h[0] != 0x66)
            return true;
        uint32_t sz = read_u32_le(&h[2]);
        if (!skip_bytes(player, sz)) {
            *track_ended = true;
            player->reached_end = true;
            return false;
        }
        return true;
    }
    case 0x4F:
    case 0x50:
        return skip_bytes(player, 1);
    case 0x51:
    case 0x52:
    case 0x53:
    case 0x54:
    case 0x55:
    case 0x58:
    case 0x59:
        return skip_bytes(player, 2);
    case 0xE0:
        return skip_bytes(player, 4);
    default:
        return true;
    }
}

void vgm_update(vgm_player_t *player, uint32_t sample_budget, bool *track_ended)
{
    uint16_t commands = 0;
    *track_ended = false;
    if (player->fd < 0 || player->reached_end)
        return;

    while (sample_budget > 0 && !player->reached_end) {
        if (player->wait_samples > 0) {
            uint32_t step = player->wait_samples;
            if (step > sample_budget)
                step = sample_budget;
            player->wait_samples -= step;
            sample_budget -= step;
            continue;
        }
        if (commands >= VGM_MAX_COMMANDS_PER_UPDATE)
            break;
        if (!parse_next_command(player, track_ended))
            break;
        commands++;
    }
}
