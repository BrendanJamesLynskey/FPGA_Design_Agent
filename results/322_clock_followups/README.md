# Brief 322: 319 follow-ups

Executor: Sonnet 5.5, 2026-12-16. Report: [reports/322_clock_followups_report.md](../../reports/322_clock_followups_report.md).

## Vivado run (the only one)

- Design: [vivado/p322_gen.v](vivado/p322_gen.v), a two-input BUFGCTRL clock mux inside the labelled generate block `g_mux` (one iteration), xc7a35tcpg236-1, out-of-context synthesis, Vivado 2025.2.
- Script and log: [vivado/gen_probe.tcl](vivado/gen_probe.tcl), [vivado/gen_probe.log](vivado/gen_probe.log). Slot 2 (light synthesis, declared peak 2G), `MemoryMax=3G`, 40 s wall.
- Names printed: the cell is `g_mux[0].u_mux`; its pins are `g_mux[0].u_mux/O`, `/I0`, `/I1`, `/S0`, `/S1`, `/CE0`, `/CE1`, `/IGNORE0`, `/IGNORE1`; `get_pins {g_mux[0].u_mux/O}` and `get_cells {g_mux[0].u_mux}` each find one object.
  The flow's generated-clock lines for a declared `g_mux[0].u_mux` use exactly these (`create_generated_clock ... -source [get_pins {g_mux[0].u_mux/I0}] [get_pins {g_mux[0].u_mux/O}]`).
- Not measured: the generated-clock lines themselves in this run, a loop of more than one iteration (the flow lists `g_mux[0].`, `g_mux[1].`, ... from a numeric bound; not run in Vivado), a mux of more than two inputs.
