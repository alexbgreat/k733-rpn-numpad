@ Knob-turn hook stubs (menu and later patches).

        .syntax unified
        .thumb
        .section .text.turn, "ax"

@ Knob-turn hooks. In the encoder decoder (0xC390), each direction reads the
@ backlight-adjust flag with `ldr r2,=0x845DE8 ; ldrb r0,[r2,#0x1C]`
@ (0xC41C = Vol+ direction, 0xC464 = Vol- direction). build.py replaces that
@ 4-byte pair with `bl stub_turn_*`. Live across the hook: r1 (phase pointer)
@ and r3 (new phase); lr was pushed by 0xC390's prologue, so it may be used.
@   not handled: recreate r2/r0 as the replaced pair would and return
@   handled:     go to 0xC4B8, the decoder's "no action" exit (saves the
@                phase via r1/r3 and continues), skipping the volume report
        .global stub_turn_cw
        .thumb_func
stub_turn_cw:
        movs    r0, #1
        b       turn_common

        .global stub_turn_ccw
        .thumb_func
stub_turn_ccw:
        movs    r0, #0
        subs    r0, #1

turn_common:
        push    {r1, r3, lr}
        bl      rpn_knob_turn
        cmp     r0, #0
        pop     {r1, r3}
        pop     {r2}                    @ return address (flags unaffected)
        bne     2f
        mov     lr, r2
        ldr     r2, =0x00845DE8
        ldrb    r0, [r2, #0x1C]
        bx      lr
2:      ldr     r2, =0x0000C4B8
        mov     pc, r2
        .ltorg

