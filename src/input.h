#ifndef INPUT_H
#define INPUT_H

#include <stdint.h>

#define IN_UP     0x0001u
#define IN_DOWN   0x0002u
#define IN_LEFT   0x0004u
#define IN_RIGHT  0x0008u
#define IN_PING   0x0010u /* Button 1 / Fire: Z, J, Space, Enter, Pad A */
#define IN_DECOY  0x0020u /* Button 2 / Random: X, C, K, Pad X */
#define IN_CHART  0x0040u /* Sector Chart toggle: Tab, M, Pad Y / Select */
#define IN_RESET  0x0080u /* Pause: P, Esc, Pad Start */
#define IN_BACK   0x0100u /* Back, on the menus: Esc, Bksp, Pad B */

extern uint16_t in_held;
extern uint16_t in_pressed;

void input_init(void);
void input_update(void);

#endif /* INPUT_H */
