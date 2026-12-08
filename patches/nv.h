#ifndef NV_H
#define NV_H
#include "fw.h"

/* Load saved settings into RPN_ST (call once, from rpn_state_init). */
void nv_load(void);
/* Append the current settings to flash. Call only when a setting changes. */
void nv_save(void);

#endif
