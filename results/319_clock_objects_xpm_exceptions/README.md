# 319: clock objects for muxes, MMCMs and BUFG_GTs, the flow's pair bound beside a design clock group, and the change-request budget

Code: [flow/known_constraints.py](../../flow/known_constraints.py) (`clock_group_plan`, `_domain_clock_object`, `_mux_plan`, `clock_object_findings`), [flow/architecture.py](../../flow/architecture.py) (`clock_object_problem`, `ARCH_CHANGE_CAP`), [flow/exceptions_check.py](../../flow/exceptions_check.py) (`datapath_bound_keys`, `is_flow_pair_bound`), [agent/core/constraints.py](../../agent/core/constraints.py) (`spec_clock_port_names`, `match_board_ports`), [agent/graph/stages.py](../../agent/graph/stages.py) (`visits_after_arch_change`). Docs: [docs/constraints_complete.md](../../docs/constraints_complete.md) (last section), [docs/methodology.md](../../docs/methodology.md). Report: [reports/319_clock_objects_xpm_exceptions_report.md](../../reports/319_clock_objects_xpm_exceptions_report.md). Tests: `agent/tests/test_319_clock_objects.py`, `test_319_xpm_exceptions.py`, `test_319_arch_change_ports.py`. Vivado 2026.1, synthesis only, no placement or routing.

| File | What |
|---|---|
| `replay_310.py`, `replay_310.json` | the 310 stop records replayed with this code (main `aecacc20a` read with `git show` for the old side); which stop changes |
| `vivado/` | a two-clock BUFGMUX_CTRL design on xc7a35t with three XDC arms (no group, a group on the source clocks as main wrote it, the flow's generated clocks on the mux output); `records/` the reports and `clock_mux_check` input; `names_probe.txt` what the objects the flow writes resolve to |
| `p5_real/` | the p5 FIFO design of 242's replay (xck26, synthesis only) in four variants: `clean`, `plant_cg` (a design clock group over the FIFO's two clocks, before the rule), `plant_cg_after` (the same design after it), `plant_bound` (a design-written bound for a pair); `records/<variant>/` the reports the gate reads |
| `eval_gate.py`, `gate_verdicts.json` | the exception gate of main and of this branch on the same four build directories |

## Records

### The two-clock mux, three arms (`vivado/records`, `clock_mux_check` on each)

| Arm | What the XDC wrote | `clock_mux_check` | TIMING-6/7 rows |
|---|---|---|---|
| none | nothing | FAIL CLKMUX-NO-GROUPS (clk0 and clk1 timed against each other) | 3 |
| src | what main wrote for a declared mux: an exclusive group on the source clocks | **FAIL CLKMUX-SRC-GROUPED** (32 registers outside the fanout feed it and 16 are fed by it; their pairs are not timed) | 1 |
| flow | what this branch writes: a generated clock per input on the mux output and the group over those two | **pass** (advisory CLKMUX-STOP only) | 5 |

The flow arm keeps the real crossings in timing (clk0 to the second generated clock, 16 endpoints; clk1 to the first, 16 endpoints), which is brief 208's rule and why it has more TIMING-6/7 rows than the group on the sources. `names_probe.txt`: `get_clocks -of_objects [get_pins {u_mmcm/CLKOUT0}]` is one clock (the auto-derived `mm_o`), and the same on the mux's `O` pin is `clk0 clk1` without generated clocks and the two generated clocks with them.

### The p5 FIFO design, exception gate on real reports (`gate_verdicts.json`)

| Variant | Ignored rows (Vivado) | Gate of main | Gate of this branch |
|---|---|---|---|
| clean | the flow's two pair bounds, "Totally overridden path by FP/DPO" (positions 8, 9) | pass, two information rows | pass, two information rows |
| plant_cg (design group over the two clocks, named by their Vivado names) | the flow's two bounds, "Totally overridden path by CG 8" | **fail**: `EXC-IGNORED` on two lines of `known_post.xdc`, `TIMING-24` twice | same (the flow had written them) |
| plant_cg_after | none | pass | pass |
| plant_bound (the design's own bound for a pair, overridden by the macros' rows) | the design's line and the flow's two | **fail** `EXC-IGNORED` at `design.xdc` (the design's line) | **fail**, the same row; the flow's two rows are information |

`plant_cg` against `plant_cg_after` is the rule of this brief (the flow writes nothing beside a design clock group that separates the pair), run on the same design with the code before and after. The `clean` run shows the earlier rule (brief 242, information for rows the macros override) already holds when no design group is involved.

### The 310 stops replayed (`replay_310.json`)

See the report's table. In short: p6 r2's stage 1 visit count after its request is 3 against a limit of 4 (it was 5, over the limit); `clk` (spec) maps to the board's `clk_25` (it did not); the mux output and the BUFG_GT output can be named by the flow; the p5 r3 row shape is information when the macros override it and still a failure when a design group does.

## Reproduce

- Tests: `FDA_PROMPTS_DIR=<kb>/prompts FDA_PROMPTS_UNPINNED=1 python -m pytest agent/tests/test_319_*.py agent/tests/test_242_clock_groups.py agent/tests/test_309_stop_causes.py`.
- Replay: `python3 results/319_clock_objects_xpm_exceptions/replay_310.py > results/319_clock_objects_xpm_exceptions/replay_310.json`.
- Mux arms: `python3 results/319_clock_objects_xpm_exceptions/vivado/make_arms.py results/319_clock_objects_xpm_exceptions/vivado`, then the jobs file through `results/208/tcl/run_jobs.tcl` (`vivado -mode batch -source results/208/tcl/run_jobs.tcl -tclargs jobs.txt records`, with absolute paths in `jobs.txt`), then `PYTHONPATH=. python3 flow/clock_mux_check.py records/p319_<arm>/clock_mux_dump_synth.txt --clock-interaction records/p319_<arm>/clock_interaction_synth.rpt --family 7`.
- p5 variants: `FDA_STOP_AFTER=synth flow/run_vivado.sh results/319_clock_objects_xpm_exceptions/p5_real/<variant>/p5_async_fifo base` under a heavy slot, then `python3 results/319_clock_objects_xpm_exceptions/eval_gate.py`.
- Vivado runs of this brief: three xc7a35t synthesis jobs in one session and four xck26 synthesis runs, one at a time in heavy slot 2, each under `MemoryMax=5G`, declared peak 4G (`_handoff/fpga_agent/resources/vivado_peak.py` had no samples for them).

## Known gaps and limits

- **The 310 p5 r3 build directory is gone**, and the gate record keeps only the first characters of the status ("Totally o"). Which override stopped it is not readable. The measured candidate is a design clock group (`plant_cg`: both flow rows listed as overridden by CG n, the row shape in 310's record); the agent's own message says its design.xdc had a group for another pair and that it then rewrote the group, and its rebuilds were refused (brief 317's cause), so the edit was never tested. A shift of the Positions was not measured (the clean run has none, and Vivado refuses a Tcl loop in an XDC), but the gate no longer depends on them.
- Synthesis only, one small design per question, 7 series for the mux and UltraScale+ for the FIFO. Not run: placement and routing, a design with the mux and the FIFO together, an MMCM output in a clock group in Vivado (the object resolves; no group on it was run), a BUFG_GT output (named by the same rule, not run in Vivado).
- The mux plan supports a two-input BUFGCTRL or BUFGMUX_CTRL whose instance is in the RTL files the flow reads, by its path or its last name. An instance inside a `generate` block is named by the RTL reader without the block's label (Vivado names it `g_x.u_mux`): give the full path, or restructure; not measured.
- The architect prompt (private knowledge bank) does not yet mention `clock_pin`; until it does, a run learns of it from the refusal text of `check_constraints`.
