@ Stock calculator / display routines used by the RPN engine.

        .syntax unified
        .thumb

        .global fw_strtod
        .type   fw_strtod, %function
        .thumb_set fw_strtod, 0x0000E83C

        .global fw_sprintf
        .type   fw_sprintf, %function
        .thumb_set fw_sprintf, 0x0001455C

        .global fw_calc_apply
        .type   fw_calc_apply, %function
        .thumb_set fw_calc_apply, 0x0000E234

        .global fw_calc_on_key
        .type   fw_calc_on_key, %function
        .thumb_set fw_calc_on_key, 0x0000F658

        .global fw_calc_pop
        .type   fw_calc_pop, %function
        .thumb_set fw_calc_pop, 0x0000E5E8

        .global fw_calc_task
        .type   fw_calc_task, %function
        .thumb_set fw_calc_task, 0x0000E11C

        .global fw_disp_prepass
        .type   fw_disp_prepass, %function
        .thumb_set fw_disp_prepass, 0x00009680

@ Stock flash record-log helpers (DECOMP section 8), used by nv.c.
        .global fw_nv_find_last
        .type   fw_nv_find_last, %function
        .thumb_set fw_nv_find_last, 0x0000EF14

        .global fw_nv_append
        .type   fw_nv_append, %function
        .thumb_set fw_nv_append, 0x0000EE88
