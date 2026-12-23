# Serial console on a MicroBlaze V: task, tests and reference design (brief 337A)

A first software task for tier T4: a RISC-V soft processor on a Nexys A7-100T runs a bare-metal C program that answers commands on the USB serial port, counts
milliseconds from a timer interrupt and toggles a heartbeat LED. This folder holds the customer specification, a black-box test bench written from that
specification before the design, a reference design built from source, and seeded faults that show the bench can fail. The repository's agent has not been run on
this task, and nothing here shows that it can do it.

## Files

| Path | What it is |
|---|---|
| [spec.md](spec.md) | what the customer asks for: pins, serial format, commands, replies, timing |
| [hidden/spec.yaml](hidden/spec.yaml) | the points spec.md leaves open (a solver is expected to ask), used by the bench |
| [tests/tb_mbv.sv](tests/tb_mbv.sv), [tests/grade.py](tests/grade.py) | 15 tests at the top-level pins, one xsim run each, and the script that builds and grades a design |
| [ref/](ref/) | the reference: [bd/soc_bd.tcl](ref/bd/soc_bd.tcl) (block design), [fw/](ref/fw/) (C, start-up code, linker script), [rtl/](ref/rtl/) (board top), [design.xdc](ref/design.xdc), [build.sh](ref/build.sh) |
| [faults/](faults/) | seeded faults and the script that runs them |

## Reference design

* Part and board: xc7a100tcsg324-1, Nexys A7-100T. Tool: Vivado 2026.1. Compiler: the RISC-V GCC shipped with it (`-march=rv32im_zicsr -mabi=ilp32`).
* One 100 MHz clock from the board oscillator. `CPU_RESETN` is synchronised by the block design's `proc_sys_reset`.
* MicroBlaze V with multiply and divide, 32 KB of block RAM for code and data, AXI interconnect, UART Lite (115200 8N1), AXI timer, interrupt controller, two
  AXI GPIO (LEDs and heartbeat out, the `HEARTBEAT_MS` setting in).

| Address | Block | Address | Block |
|---|---|---|---|
| 0x00000000 | 32 KB block RAM | 0x40600000 | UART Lite |
| 0x40000000 | GPIO: LEDs (+0), heartbeat (+8) | 0x41200000 | interrupt controller |
| 0x40010000 | GPIO: `HEARTBEAT_MS` | 0x41C00000 | timer |

Resources, timing and power of the built design are in [the results](../../../results/337_mbv_console/README.md).

## Build and test

```
ref/build.sh                                            # firmware, block design synthesis, flow build and gates, BRAM contents: ref/build/mbv_console.bit
python3 tests/grade.py ref --work /tmp/mbv --jobs 4     # more than 3 hours: 15 tests, 215 ms of simulated time
python3 faults/run_faults.py --work /tmp/mbv_faults     # each fault is built and graded
python3 -m pytest -q .                                  # what CI can run: no Vivado
```

`build.sh` and any step that starts Vivado need a heavy slot on the shared build PC. A design under test provides `sim_build.sh <work dir> <testbench>` (see
[ref/sim_build.sh](ref/sim_build.sh)).

## Why the simulation uses the synthesised netlist

The behavioural model of MicroBlaze V ran about 47 clocks a second in xsim on the build PC and the synthesised netlist about 1,200. The netlist is partly
encrypted, so Verilator cannot read it. The bench therefore runs in xsim and not in CI.

## Gaps and next steps

* One simulated millisecond costs about 75 s of computing for a single run and several times that with other runs beside it; the self-test cannot be checked from the pins.
* Nothing was run on a board.
* The netlist simulation is functional: no timing checks, no delays.
* Next: run the program on the board; then brief 337B, the agent on this task, which needs the capabilities listed in the brief 337A report first.
