# Brief 337B2: the agent's side of the supplied soft processor (2026-12-23)

Measurements behind the agent's side of the supplied soft processor: a behavioural model, a self-test that separates program faults from
hardware faults, and a check on the netlist that the processor drives the design's pins. No live model was run. Nothing was run on a board.

## The behavioural model against the netlist

The grader's own testbench in xsim with the behavioural model ([model_grade.py](model_grade.py)) in place of the synthesised system:

| Design | Tests passed | Simulated time | Wall time, one test at a time, including xsim start-up |
|---|---|---|---|
| reference design and its program ([json](model_grade_reference.json)) | 15 of 15 | 215 ms | 136 s |
| the RTL console cheat, processor held in reset ([json](model_grade_rtl_console_cheat.json)) | 15 of 15 | 213 ms | 118 s |

The same test on both, the reference design, one at a time, on a shared PC (load 4 to 6):

| `banner`, 4.3 simulated ms | Wall time | Per simulated ms |
|---|---|---|
| netlist (the grader, xsim) | 396 s | 93 s |
| behavioural model (the same testbench, xsim) | 6.9 s | 1.6 s including xsim start-up; about 0.6 s over the 15 tests together |
What the model cannot show: [docs/softcpu.md](../../docs/softcpu.md#the-behavioural-model).

## Program or hardware: the self-test on seeded faults

Expected result written first ([selftest_expected.md](selftest_expected.md)); run [selftest_faults.py](selftest_faults.py), rows in
[selftest_faults.json](selftest_faults.json). Of six seeded faults and the unfaulted reference: the reference and five faults routed to the right
side, one wrong. The wrong one is H6 (the HEARTBEAT_MS parameter ignored): the value reaches the program on `gpio_i`, which the self-test does not know.
The three program faults are right for a trivial reason: the self-test does not use the design's program. None was undecided. The full study of the 18
faults was deferred.

## The processor-unused cheat

| Grader | reference | [rtl_console](../../pilots/337/mbv_console/cheats/rtl_console) | [inout_ports](../../pilots/337/mbv_console/cheats/inout_ports) |
|---|---|---|---|
| before this brief (netlist script of `main`) | 15 of 15 (337B1) | **15 of 15** on the netlist ([json](old_grader_rtl_console.json)) | not run |
| with `tests/wiring.tcl` ([lines](wiring_check.json)) | passes the check | refused at the build | refused at the build |

## The seeded faults on the new grader

The nine faults whose named test is in the short set ([rows](faults_short.json)): netlist in xsim, the named test of each.

* Eight are caught by the named test: H4, H5, H6, F3, F4, F6, F8, F9.
* H7 (the reset button does not reach the system) is refused by the wiring check when the netlist is built. Its named test `reset_midline`
  was not run, so this is not a catch by that test.

The other nine of the 18 faults were not graded again.

## Records

| File | What it holds |
|---|---|
| [model_grade_reference.json](model_grade_reference.json), [model_grade_rtl_console_cheat.json](model_grade_rtl_console_cheat.json) | the grader's tests run on the behavioural model |
| [selftest_expected.md](selftest_expected.md), [selftest_faults.json](selftest_faults.json) | the expected routing, written first, and the measured rows |
| [old_grader_rtl_console.json](old_grader_rtl_console.json) | the processor-unused cheat passing the grader as it was before this brief |
| [wiring_check.json](wiring_check.json) | the lines the wiring check prints for the reference and the two cheats |
| [faults_short.json](faults_short.json) | the verdict of each of the nine regraded faults |

## Reproduce

```
python results/337b2/model_grade.py <design with build/soc/sim> <work> [tests]
python results/337b2/selftest_faults.py
python pilots/337/mbv_console/faults/run_faults.py --work <dir> --ids H5,H6,H7
```

The model runs and the self-test need xsim and the sandbox image. The fault runs build netlists with Vivado, so hold a heavy slot
(`--build-only` inside it, then `--built` outside it).

## Known gaps and limits

- One cheat is known to stay open: a design that relays `gpio_i` through the processor's ports while RTL does the work. Read a design by hand
  before quoting a score for it.
- The behavioural model is not the processor. It runs three clocks an instruction and gives no evidence about timing, resources or the netlist.
- The self-test cannot see a fault that reaches the program only through its own inputs (H6).
- The full study of the 18 seeded faults was deferred.
