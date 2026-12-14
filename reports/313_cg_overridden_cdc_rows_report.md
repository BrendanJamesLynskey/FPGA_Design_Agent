# Brief 313 report: the flow's own synchroniser and Gray-pointer exceptions overridden by clock groups

Plain headline: **with asynchronous clock groups set between a FIFO's two clocks, the flow's constraint step still wrote five delay exceptions (the false path to the reset synchronisers and the four Gray-pointer max delays) that the synthesis tool ignores as overridden, and the exception gate failed the build on them; it no longer writes them where the clock groups already cover the clocks. Real Vivado 2026.1, two parts: ignored exceptions 5 to 0 and the gate from fail to pass with groups; without groups, the same 6 exceptions are written and applied as before. Synthesis only, one 16 x 32 FIFO per part.**

Interview note: the fix for one row of a family (brief 312) left five rows of the same family, and the report that said so was the only reason they were found. Looking for the siblings of a fixed fault is part of fixing it.
How to say it: "wrote the failing test first, applied the rule to every exception the procedure writes per clock pair, and re-ran the real tool on both parts with and without groups; my first version passed the stub and failed the real tool on one row, so the stub was not evidence."

Executor: Sonnet 5.5, 2026-12-13 (stamps from `date`). Branch `b313-cgrows` from main `6c159df2a`. Results and the table: [results/313_cg_overridden_cdc_rows/README.md](../results/313_cg_overridden_cdc_rows/README.md).

## Done

1. **Reproduced** on main in the with-groups runs on both parts (distributed RAM): 5 ignored rows (4, 5, 7, 9, 11), gate fails `EXC-IGNORED` on all five and `TIMING-24`. Row 4 is the `xpm_cdc_single` / `xpm_cdc_sync_rst` first-stage `set_false_path` (the FIFO's reset synchronisers `rrst_wr_inst`, `wrst_rd_inst`); rows 5, 7, 9, 11 are the four `xpm_cdc_gray` `set_max_delay -datapath_only` rows. All from `apply_xpm_cdc_constraints` in `flow/xpm_cdc.tcl`.
2. **Failing test first** (`f2f25b5aa`): `flow/tests/test_313_cg_overridden_cdc_rows.py`, Tcl stub; 2 failed, 4 passed on main.
3. **Fix** (`flow/xpm_cdc.tcl`): `xpm_async_grouped`; the false path, Gray max delay and handshake max delay are not written for a pair whose clocks are all in async groups, and the count is on the `xpm_cdc:` line. The bus-skew bound is kept (a clock group does not bound skew, and it is not an exception row). Not changed: `flow/exceptions_check.py`, any threshold.
4. **Real Vivado**, 8 runs plus one debug run: with groups 5 to 0 ignored rows and gate fail to pass on xck26 and xc7a100t; without groups 0 to 0 ignored, 6 exception rows before and after, same `xpm_cdc:` counts; methodology codes without `TIMING-24` after; timing through the RAM unchanged.
5. **p5 r3 (310, group C): no, a different row.** Position 9 there is a clock-to-clock `max_dpo=6.4` written by `flow/known_constraints.py` (`known_post.xdc`), not a cell-level row of `xpm_cdc.tcl`; the saved record cuts off what overrode it. Not touched, not re-run.

## How it was verified

- `pytest flow/tests/test_313_cg_overridden_cdc_rows.py flow/tests/test_312_lutram_fifo_segmentation.py`: 16 passed. Full flow tests, test_105a, test_144, doccheck and the site tests: see the PR.
- Real Vivado 2026.1 through `results/313_cg_overridden_cdc_rows/run_ooc.sh` (one slot at a time, `MemoryMax=5G`); records and `gate_verdicts.json` committed.

## What is illustrative

The FIFO design is small and out of context: the groups are set by hand, no placement, and none of AMD's scoped XPM files. A full build with groups and these crossings was not run.

## Known gaps

- Block-RAM FIFOs with groups, the handshake rule, and a design with some pairs grouped and some not: stub only, not Vivado.
- Whether Vivado reports a bus-skew check for the kept `set_bus_skew` in a with-groups synthesis run was not measured.
- The first version of the fix passed the stub and failed on row 4 in real Vivado (a cell name with `[0]` did not resolve to its clock); fixed by taking the cell from the D pin. The first "after" runs were discarded.

## Gotchas

- Vivado object lists lose their object type through `foreach`/`lindex` when given back to `-of_objects` by name: bracketed names do not resolve. Take the cell from a pin instead.
- Rows without groups now print differently in `report_exceptions` (explicit cell lists rather than the filter expression), with the same content.

## Course impact

None (no lesson states which exceptions the flow writes with clock groups).

## Follow-ups for the planner

- p5 r3's position-9 row (the clock-pair bound in `known_post.xdc`) is the other half of "do not write exceptions that something overrides"; a brief to find what overrode it (the record is truncated) and apply the same rule in `flow/known_constraints.py`.
- A placed-and-routed run with groups and a Gray or synchroniser crossing would confirm the gate on a real build.
