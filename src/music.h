#ifndef MUSIC_H
#define MUSIC_H

#include <stdint.h>

#define MUS_NONE  0u
#define MUS_TITLE 1u
#define MUS_DIVE  2u
#define MUS_HUNT  3u

void music_init(void);
void music_stop(void);
void music_play(uint8_t song_id);
void music_set_mask(uint8_t voice_mask);
void music_update(void);
uint8_t music_current(void);

#endif /* MUSIC_H */
