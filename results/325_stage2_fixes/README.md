# 325: the stage 2 RTL-stage record, the generate-block pin, the frozen architecture, the fresh-evidence skips

Question: three of the last eleven pilot runs on these specs (310 p4 r3, 324 p5 r3 and p6 r3) stopped at the stage 2 visit limit on one line, `rtl: did not run`. Why, and can the flow make the record without the model, name the clock paths it names itself, and compare skipped tests by their reason?

Executor: Sonnet 5.5, 2026-12-17. Report: [reports/325_rtl_record_stage2_fixes_report.md](../../reports/325_rtl_record_stage2_fixes_report.md). Code: `agent/graph/run.py` (`ensure_rtl_record`), `agent/graph/stages.py` (`rtl_record_line`), `agent/core/tools.py` (build `until: rtl`), `flow/build.tcl`, `flow/prepare.py`, `flow/build_cache.py`, `flow/known_constraints.py` (`resolve_instance`), `flow/standards_check.py` (`_leaf_name`), `flow/fresh_evidence.py`. Tests: `agent/tests/test_325_stage2.py`, `flow/tests/test_325_fresh_skip.py`.

## Records

| File | What |
|---|---|
| [replay.py](replay.py), [replay.json](replay.json) | The new gate replayed on the three stop records (310 p4 r3, 324 p5 r3, 324 p6 r3). Each had one failing line, the rtl one. With an elaboration that passes the gate passes; with one that fails the line carries the error and names `build(until="rtl")`. What the elaboration would have found is not in the records (the RTL and build directories are gone). The two 324 rows are read from PR 454's records. |
| [vivado/t1_rtl_only_run_vivado.log](vivado/t1_rtl_only_run_vivado.log) | One real run of `flow/run_vivado.sh designs/t1_dimmer_counter base` with `FDA_STOP_AFTER=rtl`, Vivado 2026.1: exit 0, 34.2 s, scope peak 2310 MiB (heavy slot 1, declared peak 4.5G from `vivado_peak.py`). The gates record: `rtl` ran and passed, the other four stages not run (no reports). |
| [vivado/p325_gen.sv](vivado/p325_gen.sv), [vivado/gen_pin_probe.tcl](vivado/gen_pin_probe.tcl), [vivado/gen_pin_probe.names.txt](vivado/gen_pin_probe.names.txt) | A BUFG_GT and IBUFDS_GTE4 inside a labelled generate block (`u_clk_rd_buf`), elaborated with `synth_design -rtl` for xck26-sfvc784-2LV-c in Vivado 2026.1 (41 s wall, slot 1, `MemoryMax=3G`). Names printed: the cell is `u_clk_rd_buf.u_bufg_gt` (BUFG_GT), its output pin `u_clk_rd_buf.u_bufg_gt/O`; `get_pins` finds one object with the dot spelling and none with `u_clk_rd_buf/u_bufg_gt/O`. The same names came out on 2025.2 in an earlier run of the same probe (not kept). |
| [fresh_compare_b96.json](fresh_compare_b96.json) | The committed b96 JUnit record against the assembled fresh run of the scheduled workflow (run 50014159761, tree `7600e1a1be`, artefacts `fresh-b96-pcs-rtl` and `fresh-b96-rest`), under the new rule: one difference, `test_b96_pyuvm::test_pyuvm_smoke_and_a_mutant_kill`, committed skip, fresh pass. The two other differing outcomes of brief 323's reading (xsim UVM smoke and the board-script test, both skipped fresh because the runner lacks the tool) now agree. Read only: no record was changed. |

## Reproduce

The tests and the replay need no Vivado and no model; the two Vivado commands need a heavy slot first (`_handoff/take_heavy_slot.sh`) and run under a memory cap. Paths are from the repository root.

```
export FDA_PROMPTS_DIR=<pinned prompts> PYTHONPATH=.
python -m pytest -q agent/tests/test_325_stage2.py flow/tests/test_325_fresh_skip.py
python results/325_stage2_fixes/replay.py
FDA_STOP_AFTER=rtl FDA_BUILD_CACHE=0 flow/run_vivado.sh designs/t1_dimmer_counter base       # heavy slot first
/opt/Xilinx/2026.1/Vivado/bin/vivado -mode batch -source results/325_stage2_fixes/vivado/gen_pin_probe.tcl -tclargs $PWD/results/325_stage2_fixes/vivado/p325_gen.sv
```

## Known gaps and limits

- The replay says which stop line would not recur if the elaboration passes; it cannot say the three designs' RTL elaborates (not in the records).
- The b96 record was not re-recorded (see the report), so issue 326 stays open.
- One design for the rtl-only run, one probe for the names; the names for an `if` generate block, not a `for` block with several iterations (322 measured the `for` form).
