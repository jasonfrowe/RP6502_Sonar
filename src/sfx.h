#ifndef SFX_H
#define SFX_H

#include <stdint.h>
#include "gen/sfx_ids.h"

void sfx_init(void);
void sfx_player(uint8_t id, uint8_t priority);
void sfx_enemy(uint8_t id, uint8_t priority);

/* Live channel-6 underwater synthesis (distance-pitched echoes, clicks, bubbles, air pip) */
void sfx_echo(uint8_t dist, uint8_t hits);
void sfx_click(void);
void sfx_bubble(uint8_t rnd);
void sfx_air_pip(void);

void sfx_update(void);
void sfx_stop_all(void);

#endif /* SFX_H */
