#include "disp.h"

const u8 disp_hex[16] = {
    0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07,
    0x7F, 0x6F, 0x77, 0x7C, 0x39, 0x5E, 0x79, 0x71,
};

void disp_show(const u8 seg[10], u8 sepmask)
{
    u8 w[13];
    for (int i = 0; i < 13; i++)
        w[i] = FW_WIRE[i];
    for (int k = 0; k < 10; k++) /* wire[11] = leftmost digit ... wire[2] = rightmost */
        w[11 - k] = seg[k];
    /* sep 1-2: wire[12] bits 6-7; sep 3-7: wire[0] bits 0-4 */
    w[0] = (u8)((w[0] & ~0x1F) | ((sepmask >> 2) & 0x1F));
    w[12] = (u8)((w[12] & 0x3F) | ((sepmask & 1) ? 0x40 : 0) | ((sepmask & 2) ? 0x80 : 0));
    for (int i = 0; i < 13; i++) /* so any periodic resend shows the same thing */
        FW_WIRE[i] = w[i];
    fw_disp_send(0, w + 12, 13);
}
