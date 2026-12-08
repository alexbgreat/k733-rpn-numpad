@ Special-key stubs for the RPN image.
@
@ stub_numlock is installed in the special-key jump table (0x1DB04) slot for
@ code 0x49 (the Num Lock key), replacing 0xFDAA. Like stub_knob_click it is
@ entered by `mov pc, r3` from inside 0xFBB4 with {r4-r7, lr} pushed; it only
@ uses r3 (which held its own address), so the stock handler sees the same
@ registers it would have.
@   CAL mode: exit via 0xFC32 (pop {r4-r7, pc}) -> the key does nothing,
@             so the host's Num Lock state is left alone.
@   PC mode:  continue to the stock handler (sends usage 0x53).

        .syntax unified
        .thumb
        .section .text.keys, "ax"

        .global stub_numlock
        .thumb_func
stub_numlock:
        ldr     r3, =0x00845E05         @ FW_KBD_MODE (0x845DE8 + 0x1D)
        ldrb    r3, [r3]
        cmp     r3, #0x66               @ FW_MODE_CAL
        beq     1f
        ldr     r3, =0x0000FDAA         @ stock Num Lock handler
        mov     pc, r3
1:      ldr     r3, =0x0000FC32         @ 0xFBB4's common exit
        mov     pc, r3
        .ltorg
