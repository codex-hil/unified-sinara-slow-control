/* SPDX-License-Identifier: MIT
 * Application loaded by existing LiteX BIOS after DDR initialization. */
OUTPUT_FORMAT("elf32-littleriscv")
ENTRY(_start)
MEMORY { runtime (rwx) : ORIGIN = 0x40000000, LENGTH = 8M }
SECTIONS {
 .text : { KEEP(*crt0*(.text)) *(.text .text.*) } > runtime
 .rodata : { *(.rodata .rodata.* .srodata .srodata.*) *(.eh_frame*) } > runtime
 .preinit_array : {
  . = ALIGN(4); __preinit_array_start = .;
  KEEP(*(.preinit_array*)) __preinit_array_end = .;
 } > runtime
 .init_array : {
  . = ALIGN(4); __init_array_start = .;
  KEEP(*(SORT(.init_array.*))) KEEP(*(.init_array))
  __init_array_end = .;
 } > runtime
 .fini_array : {
  . = ALIGN(4); __fini_array_start = .;
  KEEP(*(.fini_array*)) __fini_array_end = .;
 } > runtime
 .data : {
  . = ALIGN(8); _fdata = .; *(.data .data.* .sdata .sdata.*)
  . = ALIGN(8); _edata = .;
 } > runtime
 _fdata_rom = LOADADDR(.data);
 .bss (NOLOAD) : {
  . = ALIGN(8); _fbss = .; *(.bss .bss.* .sbss .sbss.* COMMON)
  . = ALIGN(8); _ebss = .;
 } > runtime
 .heap (NOLOAD) : {
  . = ALIGN(16); _heap_start = .; . += 256K; _heap_end = .;
 } > runtime
 _fstack = ORIGIN(runtime) + LENGTH(runtime);
 _stack_bottom = _fstack - 32K;
 ASSERT(_heap_end <= _stack_bottom, "Runtime heap/stack overlap")
 /DISCARD/ : { *(.comment) }
}
