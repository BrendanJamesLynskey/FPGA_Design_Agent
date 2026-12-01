/* p3_ref.c: a fast reference for the p3 soak (brief 259). Written from the specification (the CRC-32 of pilots/209/p3_crc_engine/spec.md and
 * the register map), not from the RTL, model.py or the Python references: it shares only the generator and signature definitions of
 * flow/soak.py (xorshift64 13/7/17, the 16-slot table, MISR with 0x04C11DB7), which are the soak's own interface.
 * Python does about a million operations a second; the board does 25 million, so a board run is checked with this.
 *
 *   p3_ref <seed> <rare_mask> <cnt_w> <n_ops> [checkpoint counts ...]
 * prints one line "<count> <signature in hex>" for each checkpoint count (ascending) and a last line for n_ops. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static uint32_t T[4][256];

static void tables(void) {
    for (uint32_t i = 0; i < 256; i++) {
        uint32_t c = i;
        for (int k = 0; k < 8; k++) c = (c & 1) ? (c >> 1) ^ 0xEDB88320u : c >> 1;
        T[0][i] = c;
    }
    for (uint32_t i = 0; i < 256; i++)
        for (int s = 1; s < 4; s++) T[s][i] = (T[s - 1][i] >> 8) ^ T[0][T[s - 1][i] & 0xFF];
}

static uint32_t crc_word(uint32_t c, uint32_t w) {      /* four bytes, least significant first */
    c ^= w;
    return T[3][c & 0xFF] ^ T[2][(c >> 8) & 0xFF] ^ T[1][(c >> 16) & 0xFF] ^ T[0][c >> 24];
}

static uint32_t crc_bytes(uint32_t c, uint32_t w, int n) {
    for (int i = 0; i < n; i++) c = (c >> 8) ^ T[0][(c ^ (w >> (8 * i))) & 0xFF];
    return c;
}

static uint64_t xs(uint64_t x) { x ^= x << 13; x ^= x >> 7; x ^= x << 17; return x; }
static uint32_t misr(uint32_t s, uint32_t d) { return (s << 1) ^ ((s >> 31) ? 0x04C11DB7u : 0) ^ d; }

/* the table: slot -> (is_write, addr, and_mask, or_mask, rare). Same 16 slots as pilots/209/p3_crc_engine/soak/make_soak.py. */
enum { P4 = 0x14, PN = 0x18, TAIL = 0x1C, CTRL = 0x10, SCR = 0x08, CRC = 0x20, BCNT = 0x24, BUSY = 0x28 };
static const struct { int wr; int addr; uint32_t and_m, or_m; int rare; } E[16] = {
    {1, P4, ~0u, 0, 0}, {1, P4, ~0u, 0, 0}, {1, P4, ~0u, 0, 0}, {1, P4, ~0u, 0, 0}, {1, P4, ~0u, 0, 0}, {1, P4, ~0u, 0, 0},
    {1, PN, ~0u, 0, 0}, {1, PN, ~0u, 0, 0}, {1, TAIL, 3, 0, 0}, {1, CTRL, 0, 1, 1}, {1, SCR, ~0u, 0, 0},
    {0, CRC, 0, 0, 0}, {0, CRC, 0, 0, 0}, {0, BCNT, 0, 0, 0}, {0, BUSY, 0, 0, 0}, {0, TAIL, 0, 0, 0}};

int main(int argc, char **argv) {
    if (argc < 5) { fprintf(stderr, "usage: p3_ref seed rare_mask cnt_w n_ops [checkpoints...]\n"); return 2; }
    tables();
    uint64_t state = strtoull(argv[1], 0, 0);
    if (!state) state = 0x9E3779B97F4A7C15ull;
    uint32_t rare = (uint32_t)strtoul(argv[2], 0, 0);
    int w = atoi(argv[3]);
    uint64_t n_ops = strtoull(argv[4], 0, 0), wmask = w >= 64 ? ~0ull : ((1ull << w) - 1);
    int nck = argc - 5, ck = 0;
    uint64_t *cks = malloc(sizeof(uint64_t) * (nck + 1));
    for (int i = 0; i < nck; i++) cks[i] = strtoull(argv[5 + i], 0, 0);
    uint32_t crc = 0xFFFFFFFFu, sig = 1, scr = 0, tail = 0;
    uint64_t bytes = 0, busy = 0;
    while (ck < nck && cks[ck] == 0) printf("0 %x\n", sig), ck++;
    for (uint64_t i = 0; i < n_ops; i++) {
        const int e = (int)(state & 15);
        const int fire = !E[e].rare || (((rare >> 31) & 1) == 0 && (((state >> 16) & 0xFFFF & rare) == 0));
        if (fire) {
            const uint32_t d = (((uint32_t)(state >> 32)) & E[e].and_m) | E[e].or_m;
            if (E[e].wr) {
                switch (E[e].addr) {
                case P4: crc = crc_word(crc, d); bytes = (bytes + 4) & wmask; busy = (busy + 1) & wmask; break;
                case PN: if (tail) { crc = crc_bytes(crc, d, (int)tail); bytes = (bytes + tail) & wmask; busy = (busy + 1) & wmask; } break;
                case TAIL: if (d <= 3) tail = d; break;
                case CTRL: if (d & 1) { crc = 0xFFFFFFFFu; bytes = 0; busy = 0; } break;
                case SCR: scr = d; break;
                }
            } else {
                uint32_t v = 0;
                switch (E[e].addr) {
                case CRC: v = crc ^ 0xFFFFFFFFu; break;
                case BCNT: v = (uint32_t)bytes; break;
                case BUSY: v = (uint32_t)busy; break;
                case TAIL: v = tail; break;
                }
                sig = misr(sig, v);
            }
        }
        state = xs(state);
        while (ck < nck && cks[ck] == i + 1) printf("%llu %x\n", (unsigned long long)(i + 1), sig), ck++;
    }
    printf("%llu %x\n", (unsigned long long)n_ops, sig);
    (void)scr;
    return 0;
}
