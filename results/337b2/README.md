# Brief 337B2: the agent's side of the supplied soft processor (2026-12-23)

No live model was run. Nothing was run on a board.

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
