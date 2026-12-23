/* 32 KB of block RAM at 0 (instruction and data). .data has a pristine load copy that crt0 copies on every reset: the
   block RAM keeps what the program wrote, so a reset button press must not find the old values. */
ENTRY(_start)
MEMORY { ram (rwx) : ORIGIN = 0x00000000, LENGTH = 32K }
SECTIONS {
  /DISCARD/ : { *(.note*) }     /* a build-ID note would be placed at 0, where the reset vector must be */
  .text   : { KEEP(*(.text.start)) *(.text*) } > ram
  .rodata : ALIGN(4) { *(.rodata*) *(.srodata*) } > ram
  .data_load : ALIGN(4) { _data_load = .; . += SIZEOF(.data); } > ram
  .data   : ALIGN(4) { _data = .; *(.data*) *(.sdata*) . = ALIGN(4); _edata = .; } > ram
  .bss    : ALIGN(4) { _bss = .; *(.bss*) *(.sbss*) *(COMMON) . = ALIGN(4); _ebss = .; } > ram
  _stack_top = ORIGIN(ram) + LENGTH(ram);
  ASSERT(_start == ORIGIN(ram), "_start is not at the reset vector")
  ASSERT(_ebss + 2048 <= _stack_top, "less than 2 KB left for the stack")
}
