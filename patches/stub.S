@ Entry stubs and stock-firmware symbol bindings.
@
@ stub_knob_click is installed in the special-key jump table (0x1DB04) slot for
@ key 0x4A (the knob click), replacing 0xFD66. It is entered by `mov pc, r3`
@ from inside 0xFBB4, whose frame {r4-r7, lr} is already pushed and whose r4
@ (= 0x846DD0) the stock 0xFD66 handler relies on. The C handler preserves
@ r4-r7 (AAPCS), so falling through to 0xFD66 afterwards is safe.

        .syntax unified
        .thumb

        .section .text.stub, "ax"
        .global stub_knob_click
        .thumb_func
stub_knob_click:
        bl      rpn_knob_click
        cmp     r0, #0
        beq     1f
        ldr     r3, =0x0000FC32         @ 0xFBB4's common exit: pop {r4-r7, pc}
        mov     pc, r3
1:      ldr     r3, =0x0000FD66         @ stock knob-click handler
        mov     pc, r3
        .ltorg

        .global fw_disp_send
        .type   fw_disp_send, %function
        .thumb_set fw_disp_send, 0x000090CC

        .global fw_delay_us
        .type   fw_delay_us, %function
        .thumb_set fw_delay_us, 0x00001FD0
