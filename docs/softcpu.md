# The supplied soft processor and its program (`soc:`, `firmware:`)

A design can ask the flow for a MicroBlaze V system and give it a program. The system is a component the maintainers own
([flow/softcpu](../flow/softcpu)): a design chooses and parameterises it and writes no block-design Tcl, so no design-written Tcl
runs in Vivado. Built and simulated for `xc7a100tcsg324-1` (Nexys A7-100T) with Vivado 2026.1; nothing here has been run on a board.
The agent can use these keys ([In the agent](#in-the-agent)); three live attempts at such a task have been recorded and none passed ([record](../results/337b3_first_attempt/README.md)).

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

The sheet also gives what a bench needs and the request does not say (brief 463): the serial bit as the UART makes it, in clocks, with its error against the
asked rate (864 clocks at 115200 baud, +0.47 %), and the fixed instruction time of the behavioural model. Both are computed from the configuration; a test
holds them to the model's own expressions.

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

## In the agent

Brief 337B2. No existing design changes: everything below starts only for a design with `soc:` in build.yaml, and the Designer only hears about it
in a run started with `--soc on` (which needs the private prompts `graph/run/soc_note` and `graph/run/prompt_firmware` in the prompts pin).

| Step | Who | What |
|---|---|---|
| Stage 1 and 2 | Designer | writes `soc:`, `firmware:` and the top; never `fw/` |
| Stage 2, first and again after the Designer | code | writes `build/soc/interface.md` and `fda_soc.h` from `soc:` |
| Stage 2 | Verifier | reads the sheet beside the specification and the model; no other file of the processor, the program or the RTL |
| Stage 2 | Firmware writer (the Designer's model) | reads the specification, the architecture and the sheet; writes `fw/` only; tool `compile_firmware` |
| Every `simulate` | code | compiles the program again, builds the design with the behavioural model; a program that does not compile fails the simulation |
| A failed comparison | code | runs the maintainers' known-good program on the same RTL to decide who repairs |

`compile_firmware` returns the compiler's errors, the size against the memory and the three image checks. The compiler runs in the sandbox image
with only the design (read-only), the output directory and the compiler mounted; without docker it does not run (`FDA_FW_HOST=1` overrides this for a
maintainer). Before that, a source may include only a plain header name, may not use `.incbin` or `.include`, and a linker script may name no file.

A program is stale when its files or a `soc:` parameter differ from those of the last compile. The simulation compiles every time and the flow's build
compiles from the sources, so no stale program reaches a bitstream.

### A `--soc on` run (brief 337B3)

* It builds without the test shell: the processor's UART is the board's serial pins.
* Host tools in soc runs see only the design. Lint and the standards checks run in the sandbox (the run is refused without it). `sources`
  entries are HDL files, an `include` or `$readmem` names a plain file of the design or the shell as a literal, links are refused and so is
  `formal`. The Vivado build runs on the host, on inputs checked as text.
* The sandbox and the file guards of every run ([agent_core.md](agent_core.md)) apply as well; the rules above are stricter.
* The standards gate takes the supplied processor's own synchronisers: `ext_resetn` from the reset pin, and an asynchronous crossing
  `inline_in fda_mbv_soc`.
* A bench must be short: on the behavioural model one seed has to finish the Icarus cross-check within the simulation's wall limit (600 s
  by default), which is a few tens of milliseconds of simulated time.

### The behavioural model

[fda_mbv_model.sv](../flow/softcpu/model/fda_mbv_model.sv) is our own RV32IM model with the block RAM, GPIO, UART Lite, timer and interrupt
controller, written from their public descriptions. It runs in Icarus, Verilator and xsim, so the agent's own cocotb testbench works on it unchanged.
The vendor's behavioural simulation of the block design is not a faster choice: 337A measured it at about 47 clocks/s against about 1,200 for the
synthesised netlist. Measurements of the model are in [results/337b2](../results/337b2/README.md).

It **cannot** show:

* instruction timing: every instruction takes 3 clocks, so a program that only just keeps up may pass on the model and fail on the hardware;
* bus, interrupt and reset timing, or metastability;
* a fault in the block design itself (baud clock, parity, an interrupt not wired): the component is the maintainers' and the model replaces it;
* any register or mode of the vendor's blocks that it does not implement (capture, PWM and cascade modes of the timer; vectored or nested
  interrupts; debug);
* what a netlist shows: synthesis mismatches and timing.

A pass on the model is not a pass of the grader, which simulates the synthesised netlist.

### Program or hardware?

When a simulation comparison fails, [selftest](../flow/softcpu/selftest) (a polling program that sets a pattern on the outputs, sends `ST`, echoes
a byte, and checks the reset button) runs on the design's own RTL, driven by the board's port names. Who is asked to repair (brief 463):

| The simulation | Asked |
|---|---|
| The bench passes a parameter the top does not have | the Verifier; the Designer when the request or the architecture names the parameter |
| It was cut at the time limit and was still getting on | the Verifier alone, with the limit, how far it came and every failed test with its reason. What failed goes to another role when a bench finishes |
| A check failed, the known-good program passes | the firmware writer |
| A check failed, the known-good program fails | the Designer |
| A check failed, the known-good program did not run | both, told so |
| The same failure again after a repair | the other of the two as well, told what the known-good program does not check; and the Verifier, as in any design |

A run whose log had been silent for more than twice its longest earlier silence counts as stopped, not as slow, and is routed as in any other design.
The rule reads the known-good program's verdict, not the cause: a check that is itself wrong first goes to the firmware writer, and reaches the Verifier on
the second visit. The known-good program cannot see a fault in anything it does not use (a value the top feeds `gpio_i`, the timer, the interrupts), and it
assumes bit i of `gpio_o` drives bit i of `LED`.

## Limits

* One clock, 100 MHz; one part; one system shape (no other peripherals, no caches, no debug module, no DMA).
* The gate does not read the bitstream's block RAM contents back.
* `updatemem` cannot write an encrypted bitstream, so `firmware:` with bitstream encryption is expected to fail (not tried).
* The Quartus back end refuses both keys.
* CI checks the keys, the generated files, the image checks, the gate and the preparation. It does not synthesise, compile with
  the RISC-V GCC, run `updatemem` or simulate.
