# Brief 350: the ILA debug build on a resumed synthesis

The debug build with the ILA (the `ila` variant) stopped with `ERROR: [Ipptcl 7-1624] IP commands are only valid for RTL projects.` on every Nexys design of the December 333 runs, so stage 9 could not make its debug bitstream. This folder holds the cause, the two fixes and the rebuilds that show them working.

## What was wrong, and what changed

* **Cause 1 (flow, [flow/build.tcl](../../flow/build.tcl) and [flow/debug.tcl](../../flow/debug.tcl)).** The build cache resumes the ILA variant from the base build's `post_synth.dcp` when the synthesis key matches (`build cache: resume_synth`). `open_checkpoint` leaves a checkpoint design with no project, and `create_ip` (which makes the ILA IP) needs one. Fix: the IP is made first, in a project of its own, before `open_checkpoint` (`make_ila_ip`); the netlist edit that uses it stays after. A build that ran `synth_design` itself still makes the IP in the in-memory project, as before.
* **Cause 2 (flow, [flow/prepare.py](../../flow/prepare.py)), hidden behind cause 1.** Three of the four designs give a probe's `pins` as a one-item list (`pins: ["bin_reg[*]/Q"]`). `prepare.py` wrote the list's Python text into `probes.tcl`, so the build looked for the pattern `['bin_reg[*]/Q']` and found 0 pins. A one-item list now means the string; a longer list is refused with the reason.
* **Not a flow fault (design level).** `t1_elevator_fsm_r1` probes `state_reg[*]/Q` (2 bits). Vivado's finite-state-machine extraction re-encodes that register as three one-hot flip-flops (`FSM_onehot_state_reg[0..2]`), so the pattern matches 0 pins and the build stops with a message that lists the nearby cells, as the flow intends (it never probes something else quietly). The ILA rebuild of this design below used a variant of its `probes.yaml` without the `state` probe ([original](after/t1_elevator_fsm_r1.probes.original.yaml), [variant](after/t1_elevator_fsm_r1.probes.variant.yaml)); the agent's own fix at stage 9 (probe the one-hot flip-flops, or keep the encoding) is not made here.

## Records

Result: 3 of 4 designs finish the ILA build as written once both fixes are in; the fourth finishes only with its `state` probe dropped (see above). The regression design finishes too.

Vivado 2026.1, one thread, `MemoryMax=6G`, run by `flow/run_vivado.sh <design> ila` on copies of the 333 run folders (base build rebuilt first, so the ILA build resumes from it, as it did in 333). Before: the 333 attempt-3 logs ([before/](before/)). After: [after/](after/) (`*.out` run logs, `*.gates.json`, `*.run.json`).

| Design | Before (333 run) | After cause 1 only | After both fixes: exit, wall time | ILA build gates | Vivado peak (process RSS, scope anonymous) |
|---|---|---|---|---|---|
| t1_lfsr_dice_r1 | exit 1, 26 s, Ipptcl 7-1624 | exit 0 | exit 0, 462.6 s (resume_synth) | pass, bitstream and `.ltx` written | 2767 MiB, 4308 MiB |
| t1_gray_stepper_r1 | exit 1, Ipptcl 7-1624 | exit 1, 128.7 s: pattern `['bin_reg[*]/Q']` matched 0 pins | exit 0, 454.4 s (resume_synth) | pass | 2763 MiB, 4314 MiB |
| t1_bcd_updown_r1 | exit 1, Ipptcl 7-1624 | exit 1, 130.7 s: same list fault | exit 0, 454.3 s (resume_synth) | pass | 2796 MiB, 4313 MiB |
| t1_elevator_fsm_r1 | exit 1, Ipptcl 7-1624 | exit 1, 128.7 s: same list fault | exit 1, 130.7 s (`state_reg[*]/Q` matched 0 pins, design-level, as above); exit 0, 454.4 s with the `state` probe dropped (variant) | variant: pass | 2795 MiB, 4273 MiB (variant) |
| t1_dimmer_counter (regression: ILA build recorded earlier in [results/f0a_2026_1](../f0a_2026_1)) | not run | not run | exit 0, 474.6 s (resume_synth) | ILA-specific gates pass (`debug_probes_present`, `ila_hub_crossing_async`, bitstream); `exceptions_clean` fails at post-synthesis and post-route, **and fails identically in its base build** (rows `EXC-IGNORED` in `design.xdc`: a gate newer than the November record) | 2798 MiB, 4302 MiB |

A fresh (not resumed) ILA build of `t1_lfsr_dice_r1` (cache decision `fresh`) also finished: exit 0, 534.9 s, scope peak 5575 MiB anonymous 5259 MiB ([lfsr.out](after/lfsr.out)); this is the path that made the IP in the synthesis project before the fix and still does. Peak figures are the scope's own record (`cgroup`), not the 2 GiB the slot declared; the declared peak in the slot text was too low for the ILA build (about 4.5 GiB anonymous, 6 GiB cap never hit).

The gate replay over the kept corpus ([gate_replay_output.txt](gate_replay_output.txt), expect file [../gate_replay/expect_350.yaml](../gate_replay/expect_350.yaml) predicting no change): 0 verdicts changed against the baseline.

## Reproduce

* Tests (no Vivado): `python -m pytest flow/tests/test_350_ila_resume.py` (six tests; three fail on the code before the first fix, two more before the second).
* Gate replay: `python -m flow.gate_replay --expect results/gate_replay/expect_350.yaml`.
* Rebuild (needs Vivado 2026.1 and a heavy slot): copy a 333 run folder to `runs/<id>/<name>` in a checkout, then `FDA_VIVADO_THREADS=1 flow/run_vivado.sh runs/<id>/<name> both`. The ILA build must report `build cache: resume_synth` for the resumed path.

## Known gaps and limits

* The first fault was found by reading the logs and the code and then confirmed by the rebuild; I did not run the failing build again on the unfixed code, and did not bisect to the commit that made the resume path reach the ILA step. The November proof (4 of 4 captures) was a fresh build.
* Nothing here runs the agent: whether a stage-9 run now gets through the debug build is for the re-pinned 333 runs to say. No board was used, so no capture was made from these bitstreams.
* The elevator design still needs its agent-side probe fix; the flow reports it clearly but does not repair it. The rebuilt variant omits the state probe.
* The gate replay exits 2 for one reason that is not this change: the evidence of the kept run `333a2_p2_bram_rom_r1` was changed by an earlier resume, so it is not replayed (as in [348](../348_hw_resume/README.md)).
* `t1_dimmer_counter` fails `exceptions_clean` in both variants; this is unrelated to the ILA and not changed here.
