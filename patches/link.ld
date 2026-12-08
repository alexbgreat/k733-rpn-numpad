/* Patch code lives in free flash after the stock image (stock size 0x1EB14). */
MEMORY
{
    FREE (rx) : ORIGIN = 0x0001EB20, LENGTH = 0x0001FF00 - 0x0001EB20
}

ENTRY(stub_knob_click)

SECTIONS
{
    .text : {
        KEEP(*(.text.stub))
        *(.text .text.*)
        *(.rodata .rodata.*)
    } > FREE

    /* Patches may not own initialised or zeroed RAM; build.py fails if these are non-empty. */
    .data : { *(.data .data.*) } > FREE
    .bss  : { *(.bss .bss.* COMMON) } > FREE

    /DISCARD/ : { *(.ARM.attributes) *(.comment) *(.ARM.exidx*) *(.note*) }
}
