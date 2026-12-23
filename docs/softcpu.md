# The supplied soft processor and its program (`soc:`, `firmware:`)

A design can ask the flow for a MicroBlaze V system and give it a program. The system is a component the maintainers own
([flow/softcpu](../flow/softcpu)): a design chooses and parameterises it and writes no block-design Tcl, so no design-written Tcl
runs in Vivado. Built and simulated for `xc7a100tcsg324-1` (Nexys A7-100T) with Vivado 2026.1; nothing here has been run on a board,
and the repository's agent does not use these keys yet.

## build.yaml

```yaml
soc:
  memory_kb: 32
  uart_baud: 115200
  gpio_out_bits: 16
  gpio2_out_bits: 1
  gpio_in_bits: 16
  timer: true
firmware:
  sources:
    - pilots/337/mbv_console/ref/fw/crt0.S
    - pilots/337/mbv_console/ref/fw/main.c
```

Every `soc:` key is optional (`soc: {}` takes the defaults). An unknown key or a value outside its range fails the build in
`flow/prepare.py`.

| Key | Default | Allowed |
|---|---|---|
| `memory_kb` | 32 | 8, 16, 32, 64, 128: block RAM for code and data |
| `uart_baud` | 115200 | 9600, 19200, 38400, 57600, 115200, 128000, 230400 (UART Lite's divisor is within 2 % at 100 MHz) |
| `gpio_out_bits` | 16 | 1 to 32: output channel 1 |
| `gpio2_out_bits` | 0 | 0 (absent) to 32: output channel 2 |
| `gpio_in_bits` | 0 | 0 (no input GPIO) to 32 |
| `timer` | true | true or false: an AXI timer and its interrupt |

Only the values in the reference above (32 KB, 115200, 16/1/16, timer) have been synthesised. The other values are checked by the
range rules and by the address-map check after synthesis, not by a build.

`firmware.sources` takes `.c`, `.S` and `.s` files (repo-relative patterns). `firmware.linker_script` is optional; without it the
flow writes one for the chosen memory size. The start-up code is the design's: `_start` in section `.text.start`, copy
`_data_load` to `_data`..`_edata`, zero `_bss`..`_ebss` ([crt0.S](../pilots/337/mbv_console/ref/fw/crt0.S) is an example).
`firmware:` needs `soc:`.

## The top level

Instantiate the module `fda_mbv_soc` exactly once. Its ports: `clk` (must be 100 MHz), `ext_resetn` (active low,
asynchronous; synchronised inside), `uart_rxd`, `uart_txd`, `gpio_o[gpio_out_bits-1:0]`, and, only when their widths are not
zero, `gpio2_o` and `gpio_i`. Do not write a module of that name: the flow generates the black box.

`gpio_i` needs a registered driver: with a constant wired straight in, the vendor IP's own false path has no valid endpoint and the
exception gate fails ([mbv_console_top.sv](../pilots/337/mbv_console/ref/rtl/mbv_console_top.sv) keeps a register for it).

## The interface sheet

Each build writes `build/<variant>/soc/interface.md` (address map, interrupt numbers, clock, reset vector, memory size, instruction
set, ports) and `soc/fda_soc.h` (the same values as C macros; the program `#include`s `fda_soc.h`). Both, the block design's Tcl
variables and the black box come from one set of values ([config.py](../flow/softcpu/config.py)). After synthesis the flow reads
the built address map and the core's settings back from the log and refuses the checkpoint if they differ
([synth.py](../flow/softcpu/synth.py)). Interrupt numbers are not read back: they follow the order the Tcl wires them.

## What the flow does

| Step | Where | What |
|---|---|---|
| prepare | `flow/prepare.py` | checks the keys; writes the black box, header, sheet, `soc.json`; adds parameters, component files and program sources to the build stamp |
| compile | [firmware.py](../flow/softcpu/firmware.py) | GCC shipped with Vivado, `-march=rv32im_zicsr -mabi=ilp32`; refuses a bad image (below) |
| processor | [synth.py](../flow/softcpu/synth.py) | the block design synthesised out of context, cached on the hash of parameters, part, Vivado and component files (`build/soc_cache`, or `FDA_SOC_CACHE`) |
| build | `flow/build.tcl` | the checkpoint fills `fda_mbv_soc`; after `write_bitstream`, `updatemem` puts the program into the block RAM contents |
| gate | `flow/gates.py` | `bitstream_holds_firmware`: the compiled image is the one `updatemem` read, and the delivered `.bit` is the one it wrote |

The image is refused when the entry point is not at the reset vector (address 0), when a note section or no code is there (a
build-ID note at address 0 gave brief 337A a clean bitstream and a dead processor), or when the image with `.bss` does not fit.

The build record names the program: `run.json` `firmware` and `gates.json` `stages.bitstream.firmware` hold the SHA-256 of the ELF
and of the memory image. `build/<variant>/<top>.bit` holds the program; `<top>.nofw.bit` is the same bitstream without it.

A change of a C file, the linker script or a `soc:` parameter changes the build stamp, so an earlier build is not reused; only a
parameter or component change synthesises the processor again.

## Limits

* One clock, 100 MHz; one part; one system shape (no other peripherals, no caches, no debug module, no DMA).
* The gate does not read the bitstream's block RAM contents back.
* `updatemem` cannot write an encrypted bitstream, so `firmware:` with bitstream encryption is expected to fail (not tried).
* The Quartus back end refuses both keys.
* CI checks the keys, the generated files, the image checks, the gate and the preparation. It does not synthesise, compile with
  the RISC-V GCC, run `updatemem` or simulate.
