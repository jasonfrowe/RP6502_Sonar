#include <fcntl.h>
#include <string.h>
#include <unistd.h>
#include "save.h"

#define SAVE_MAGIC 0x524E4F53u /* 'SONR' */
#define SAVE_PATH  "SAVE:sonar.dat"

sonar_save_t g_save;

void save_load(void)
{
    memset(&g_save, 0, sizeof(g_save));
    g_save.last_seed[0] = 0;
    g_save.last_seed[1] = 4;
    g_save.last_seed[2] = 2;
    g_save.last_seed[3] = 7;

    sonar_save_t tmp;
    int fd = open(SAVE_PATH, O_RDONLY);
    if (fd < 0)
        return;
    int n = read(fd, &tmp, sizeof(tmp));
    close(fd);
    if (n == (int)sizeof(tmp) && tmp.magic == SAVE_MAGIC) {
        g_save = tmp;
        for (uint8_t i = 0; i < 4; i++) {
            if (g_save.last_seed[i] > 9)
                g_save.last_seed[i] = 0;
        }
    }
}

bool save_store(void)
{
    g_save.magic = SAVE_MAGIC;
    int fd = open(SAVE_PATH, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0)
        return false;
    int n = write(fd, &g_save, sizeof(g_save));
    close(fd);
    return n == (int)sizeof(g_save);
}
