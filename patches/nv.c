/*
 * Persistent RPN settings, kept in flash sector 0x60000 with the stock
 * firmware's own record-log helpers (analysis/DECOMP.md section 8):
 *
 *   fw_nv_find_last 0xEF14  finds the newest record (first word != 0xFFFFFFFF),
 *                           copies it out, returns its offset (or -len if none);
 *                           erases + rewrites the sector if it is nearly full
 *   fw_nv_append    0xEE88  writes a record after `off`; erases the sector
 *                           first when the next one would pass 0xF00
 *
 * This is how the stock firmware saves the lighting state (0x41000) and its
 * other settings. 0x60000 is outside every address the stock image uses
 * (all of them are in 0x40000-0x53FFF or 0x74000 and up), including the
 * factory reset at 0xF02E, so a reset or a reflash to stock leaves it alone.
 *
 * Record: 16 bytes, magic first (so a record is never mistaken for blank),
 * checksum last (so a record torn by unplugging mid-write is ignored).
 */
#include "nv.h"
#include "rpnmem.h"

#define NV_SECTOR 0x00060000u
#define NV_MAGIC 0x31535052u /* "RPS1" */
#define NV_LEN 16
#define NV_FULL 0xF00 /* offset at which the stock helper erases */

struct nv_rec {
    u32 magic;   /* 0  */
    u8 rpn_on;   /* 4  */
    u8 rsv[10];  /* 5: reserved for later settings, written as 0 */
    u8 sum;      /* 15 */
};

static u8 nv_sum(const struct nv_rec *r)
{
    const u8 *p = (const u8 *)r;
    u8 s = 0xA5;
    for (int i = 0; i < NV_LEN - 1; i++)
        s += p[i];
    return s;
}

void nv_load(void)
{
    volatile struct rpn_state *st = RPN_ST;
    struct nv_rec r;
    int off = fw_nv_find_last(NV_SECTOR, &r, NV_LEN);
    if (off < 0) {
        st->nv_off = (short)off; /* empty: the first save lands at 0 */
        return;
    }
    if (r.magic == NV_MAGIC && r.sum == nv_sum(&r) && r.rpn_on <= 1) {
        st->rpn_on = r.rpn_on;
        st->nv_off = (short)off;
    } else {
        st->nv_off = NV_FULL; /* bad newest record: erase the sector on the next save */
    }
}

void nv_save(void)
{
    volatile struct rpn_state *st = RPN_ST;
    struct nv_rec r;
    u8 *p = (u8 *)&r;
    for (int i = 0; i < NV_LEN; i++)
        p[i] = 0;
    r.magic = NV_MAGIC;
    r.rpn_on = st->rpn_on;
    r.sum = nv_sum(&r);
    st->nv_off = (short)fw_nv_append(st->nv_off, NV_SECTOR, NV_LEN, &r);
}
