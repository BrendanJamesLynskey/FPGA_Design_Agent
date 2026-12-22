# Brief 355 B: the flow's own false path over a port-fed synchroniser

A switch debouncer from the December success-rate runs was stopped at the constraints stage by a row the flow had written itself. All its synchronisers are fed by switches and buttons. The flow
false-paths those ports (`known_post.xdc`), and after synthesis it also false-paths every synchroniser's first stage (`flow/xpm_cdc.tcl`, its own copy of AMD's rule). Vivado listed the second as
"Totally overridden path by FP 8" and the exception gate failed it. No edit of the design could clear it.

**The fix is at the source, and the gate is unchanged.** The second false path is not written for a first stage whose every start point is a port the flow has already false-pathed. The port's false path is
the one to keep: it covers more (all of the port's fan-out), and the port checks need it. The fault shows only when every first stage in a design is port-fed: with one register-fed synchroniser the
rule covers a path of its own and Vivado does not list it.

The rule is still written, so an overlap still fails, when the design's own XDC has a false path that could reach a synchroniser or that cannot be read as plain text.

## Records

Vivado 2026.1, synthesis only, copies of the debouncer's design. [compare.json](compare.json) (made by [compare.py](compare.py)):

| Build | Post-synthesis gates | Ignored exceptions |
|---|---|---|
| before (flow code of main) | fail on `post_synth_exceptions_clean` | 1, overridden by FP 8 |
| after | pass | 0 |
| seeded: `set_false_path -from [get_ports {SW[*] BTNC}]` in the design's XDC | fail | 1, overridden by the seeded line |
| seeded: the same through a Tcl variable | fail | 2 |

* Before and after are the same netlist (same build stamp). `check_timing`, `report_cdc`, methodology, DRC, exceptions, utilisation and clock interaction reports are identical line for line apart from their headers;
  1938 timed endpoints and WNS 4.623 ns in both. So no endpoint became unconstrained and no CDC finding is new. The reports that show it are in [before/](before/) and [after/](after/).
* The exception reports of every kept build of the December runs, judged again: 75 of 75 give the recorded verdict (`kept_runs` in [compare.json](compare.json)).
* [expect.yaml](expect.yaml) and [replay.log](replay.log): the expect file (no verdict change), written before the gate replay, and the replay.
* Tests: [flow/tests/test_355b_port_fed_first_stage.py](../../../flow/tests/test_355b_port_fed_first_stage.py).

## Reproduce

```
python -m pytest flow/tests/test_355b_port_fed_first_stage.py
python -m flow.gate_replay --expect results/355_false_rejections/b/expect.yaml
FDA_STOP_AFTER=synth flow/run_vivado.sh runs/355b_after/<design> base                  # Vivado 2026.1; about 90 s
python results/355_false_rejections/b/compare.py runs <out.json> [<runs folder>]
```

The run folders are kept on the PC that ran them, not in the repository.

## Known gaps and limits

* One design, on the Artix-7 board, to post-synthesis only. No place and route was run.
* The Gray-pointer and handshake rules are not changed: their start points are registers.
* A design whose own XDC has a `set_false_path` from clocks, through a net, to cells or pins, or written with a variable or a loop keeps the old behaviour, so a switch-only design with such a line can still be
  failed. That is the strict side of the choice.
* The gate replay exits 2: one kept run folder (333a2_p2_bram_rom_r1) was changed after it was recorded, so it is not replayed. This was so before this change.
