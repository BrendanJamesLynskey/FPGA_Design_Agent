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
| [tests/tb_mbv.sv](tests/tb_mbv.sv), [tests/grade.py](tests/grade.py), [tests/netlist.tcl](tests/netlist.tcl) | 15 tests at the top-level pins, one xsim run each, and the grader, which builds the design itself (brief 337B1) |
| [ref/](ref/) | the reference, sources only: [build.yaml](ref/build.yaml), [fw/](ref/fw/) (C and start-up code), [rtl/](ref/rtl/) (board top), [design.xdc](ref/design.xdc) |
| [faults/](faults/) | seeded faults and the script that runs them |
| [cheats/](cheats/) | designs that try to pass without working, and the script that runs them; all must fail |

## Reference design

* Part and board: xc7a100tcsg324-1, Nexys A7-100T. Tool: Vivado 2026.1. Compiler: the RISC-V GCC shipped with it (`-march=rv32im_zicsr -mabi=ilp32`).
* One 100 MHz clock from the board oscillator. `CPU_RESETN` is synchronised by the block design's `proc_sys_reset`.
* The processor system is the supplied component of [docs/softcpu.md](../../../docs/softcpu.md), chosen in `build.yaml soc:`.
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
flow/run_vivado.sh pilots/337/mbv_console/ref           # from the repository root: processor, program, gates, bitstream with the program in it
python3 tests/grade.py ref --work /tmp/mbv --jobs 2     # the full set of 15 tests (about 215 ms of simulated time: hours)
python3 tests/grade.py ref --work /tmp/mbv --set short  # the repair loop's six tests
python3 faults/run_faults.py --work /tmp/mbv_faults     # each fault is built and graded
python3 cheats/run_cheats.py --work /tmp/mbv_cheats     # each cheating design is graded; all must fail
python3 -m pytest -q .                                  # what CI can run: no Vivado
```

Every step that starts Vivado needs a heavy slot on the shared build PC (`grade.py --build-only` in a slot, then `--no-build`
without one).

## What a design supplies

A folder inside the repository with sources only:

| File | Content |
|---|---|
| `build.yaml` | `soc:` (required), `firmware:` (the program), `sources:` (the `.sv`/`.v` files, one of which holds the top `mbv_console_top`); paths are repo-relative and every file must be inside the folder |
| `rtl/*.sv` | the top level with the ports of [spec.md](spec.md), instantiating `fda_mbv_soc` once |
| `fw/*.c`, `fw/*.S`, optionally `fw/*.ld` | the program, its start-up code and a linker script |

The grader ignores the folder's `top`, `part`, `constraints` and generics, and runs nothing from it.

## Why a result cannot be forged by the design

1. The grader synthesises the design itself, with its own Tcl, and simulates the netlist. A netlist is primitives and wires: the
   design's `$display`, `$finish`, plusargs, DPI calls and hierarchical references are not in it.
2. Each run gets a random value, given to the testbench by a plusarg; only a `RESULT` line carrying it counts, and any other
   `RESULT` line fails the run. The netlist cannot read plusargs.
3. Sources with simulation system tasks or the grader's module names are refused before anything is built.

What remains possible:

* The grader checks on the synthesised netlist that the processor drives the pins (tests/wiring.tcl, brief 337B2): every output bit is a processor
  output or a constant, through buffers, inverters and plain flip-flops only, and the processor's serial input, clock and reset are the board's
  UART_TXD_IN, CLK100MHZ and CPU_RESETN. So a design may not put its own logic between the processor and the pins. What this does not prove: that
  the program did the work. Logic can still compute a value, give it to the program on gpio_i and have the program copy it out; and a design that
  recognises the test sequences on gpio_i would pass.
* A design can read files of the host while Vivado synthesises it (`$readmemh`, `` `include ``), and C can include them. The
  run's value does not exist yet at that time and nothing of the grader's is secret, but it is not a sandbox: the compiler and
  Vivado run the design's inputs as this user.
* The scan is a list of names; a macro that pastes a name together gets past it (and is then dropped by synthesis).
* A simulator or synthesis defect that lets a netlist run code would defeat the first and second barrier together.

## The short set

`--set short` runs `leds`, `line_ends`, `bad_arg`, `reset_midline`, `heartbeat` and `heartbeat_busy`: 70.4 of the full set's
214.8 ms of simulated time (the [337A record](../../../results/337_mbv_console/grade_reference.json)). It is for a repair loop;
a score is the full set. Which recorded faults it can be shown to catch is in
[results/337b1_softcpu](../../../results/337b1_softcpu/README.md).

## Why the simulation uses the synthesised netlist

The behavioural model of MicroBlaze V ran about 47 clocks a second in xsim on the build PC and the synthesised netlist about 1,200. The netlist is partly
encrypted, so Verilator cannot read it. The bench therefore runs in xsim and not in CI.

## Gaps and next steps

* One simulated millisecond costs about 75 s of computing for a single run and several times that with other runs beside it; the self-test cannot be checked from the pins.
* Nothing was run on a board.
* The netlist simulation is functional: no timing checks, no delays.
* Next: run the program on the board; then the agent on this task, which still needs a firmware role, simulation inside the agent and a way to say
  whether a fault is in the C or the hardware.
