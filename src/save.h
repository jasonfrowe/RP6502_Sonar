#ifndef SAVE_H
#define SAVE_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint32_t magic;
    uint8_t best_dive;
    uint8_t caves_cleared;
    uint8_t last_seed[4];
    uint8_t reserved[6];
} sonar_save_t;

extern sonar_save_t g_save;

void save_load(void);
bool save_store(void);

#endif /* SAVE_H */
