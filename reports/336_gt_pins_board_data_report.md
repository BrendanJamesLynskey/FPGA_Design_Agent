# Brief 336 report: transceiver pins in the board pin data, so a declared GT reference clock can be placed

Plain headline: **the board pin data for the KR260 now lists the SFP+ transceiver pins (the reference clock pair on Y6 and Y5, RX on T2 and T1, TX on R4 and R3, all in quad 224) with a package pin and no I/O standard, the constraints check now accepts a clock on a port placed on the MGTREFCLK P pin, and stage 1 now refuses a declared transceiver reference clock the board data cannot place.** No agent run was made (item 5, the optional live re-run, was not started; see Known gaps). Nothing was run on Vivado or on the board.

Interview note: a rule that is right for one class of pin ("never invent an I/O standard") had been applied to a class it does not fit (dedicated transceiver pins take none), and that kept the pins out of the data altogether. The fix is a second class with its own marker, not a relaxed rule. How to say it: "a data gap and two checks that contradicted each other stopped the run at constraints; the data now has the pins, the check accepts a clock on a placed reference port, and stage 1 would have caught the missing pins."

Executor: Sonnet 5.5, 2026-12-19. Branch `b336-gtpins` from main `166f8f155`. Tests-first commit: `37278c5b9`. Progress: `_handoff/fpga_agent/progress/336.log`.

## Item 1: the chain, as found offline

From 335's records (`results/335_p6r6_rerun/`) and the code at `166f8f155`:

1. The KR260 pin file `boards/kr260/kr260-pins.xdc` left out `sfp_mgt_refclk_p` (Y6) and `_n` (Y5), because `tools/board_pins_import.py` writes a pin only when a standard is known and the source (`B96_XDC`) gives none for a transceiver pin. `board.yaml` `gt.sfp.refclk` already had Y6/Y5, but the resource list the agent's `board_constraints` tool offers is built from the pin file, so there was no MGTREFCLK resource.
2. The Architect declared `gt_refclk_p` with `gt_refclk: true`; the port had no `PACKAGE_PIN` and no resource to give one.
3. `check_xdc` (FDA-CON-1) accepted `create_clock` only on the board's clock port, or on a port the design had put on the board clock's pin. A clock on `gt_refclk_p` was refused (line `agent/core/constraints.py`, the `FDA-CON-1` message). That matches the run.
4. The agent then put the clock on the `IBUFDS_GTE4` input pin, which Vivado reports as TIMING-3. NSTD-1, UCIO-1, AVAL-324 and AVAL-326 stayed open because the port still had no pin.
5. **`post_synth_gt_refclk_pin_quad` would not have caught it.** `flow/gt_gates.py` `evaluate` returns nothing for a design with no GT Wizard core, and p6 has only the reference buffer and a clock mux (no channel). The gate does not appear in the run's records (0 hits in `verif__verif_gates.json` and `summary.json`).

The chain is as 335's diagnosis said; one detail is added (link 5).

## Done

- **Board data (item 2).** `tools/board_pins_import.py` has a transceiver-pin class: a spec key `gt_pins: {match, quad, source}`. A pin the source lists with no standard whose name matches is written as `#set_property -dict { PACKAGE_PIN Y6 } [get_ports { sfp_mgt_refclk_p }]; ...; dedicated transceiver pin (quad 224), no I/O standard`, the form the Digilent masters use for their MGT pins. Every other pin without a standard is still left out ("a standard is never invented"), and the importer now reads a `-dict { PACKAGE_PIN x }` line with no standard. `boards/kr260/pins_import.yaml` sets the class for the six SFP+ pins; `kr260-pins.xdc` is regenerated (`--check` passes against the pinned sources) with its own section.
- **Other boards.** Checked: no other pin file in `boards/` has a transceiver pin that a source gives. The "left out" pins of adalm_pluto, zcu104 and zedboard are PS, DDR, UART and audio/OLED pins, not transceivers; aup_zu3, pynq_z2, redpitaya and ultra96_v2 leave nothing out. `boards/nexys_video/Nexys-Video-Master.xdc` (a vendor file) already lists its MGT pins without a standard. Nothing else was changed (a board with a transceiver and no source for its pins stays without them).
- **Resources.** The transceiver pins are board resources (`sfp_mgt_refclk_p`, `sfp_mgt_refclk_n`, `sfp_rx_p`, ...). `board_constraints` writes them with `PACKAGE_PIN` and no IOSTANDARD, and writes no `create_clock` (the frequency is the design's to state).
- **Constraint check (item 3).** FDA-CON-1 now accepts `create_clock` on a port the design placed on an MGTREFCLK **P** pin (the board's own list: pin file and `board.yaml` `gt`). It still refuses a clock on an unplaced port, an unknown port, a port on another pin, and the N pin. Its message now says: a transceiver reference clock is constrained on its top-level port, placed on the MGTREFCLK P pin (named, with the board resource), never on the `IBUFDS_GTE` buffer's input pin. The gt_refclk fix line the Constraints role reads from `check_constraints` says the same. New FDA-CON-3 findings: an `IOSTANDARD` on a dedicated transceiver pin, and a board-named transceiver port on the wrong pin.
- **Stage 1 (item 4).** `flow/architecture.py` `gt_refclk_board_problems`, run by `check_design` when the stage 1 exit check gives it the board directory (`agent/graph/run.py`). Each clock domain with `gt_refclk: true` needs one MGTREFCLK pair listed in the board's pin data. The finding names the port, the board and its MGTREFCLK pins (for example `board kr260: MGTREFCLK pins Y6/Y5`), whether the board has none or fewer pairs than declared.

## Prompt change

None. Item 3's repair text reaches the Constraints role through the `check_constraints` result (the FDA-CON-1 message and the fix line), which is code, so no knowledge PR, no pin move and no golden change were needed (`test_08f_golden_requests.py` passes unchanged). If the planner wants the same sentence in the role prompt, that is a separate knowledge PR.

## CDC-13 (noted, not changed)

CDC-13 is a crossing into a non-flip-flop primitive (`docs/debug_playbook.md`: "synchronise before the primitive"). In 335 the select register `req_q_reg` drives the `BUFGCTRL` select directly. 208's guidance (`flow/clock_mux_check.py`, CLKMUX-CE-SELECT and the safe-switch protocol, UG472) wants the select to meet setup and hold to both clocks, so yes, a synchroniser (or a select register clocked by the right domain, with the architecture's `crossings` naming it) is wanted there. It is an RTL and architecture issue: the XDC cannot fix it, and the agent said so. Not changed here.

## How it was verified

- `flow/tests/test_336_gt_pins.py`: 16 tests, committed failing first (`37278c5b9`, 8 failed, 8 passed against the old code), all pass after. They cover the importer class (and that another pin without a standard is still left out), the KR260 file against `board.yaml`, the other boards listing no unsourced transceiver pin, `board_constraints`, FDA-CON-1 (accept placed P; refuse unplaced, unknown, other pin, N pin), the IOSTANDARD finding, and the stage 1 check (pass on KR260; fail with port and pins when the pin data lacks them, when the board has none, and when more are declared than listed; ignored when `gt_refclk` is false or absent).
- Regression: `flow/tests` and `agent/tests` selected by `board|inventory|pins|xdc|constraint|architecture|arch|gt|offchip|si_|stage`, with `FDA_PROMPTS_DIR` at the prompts checkout: all pass; the 12 named files (boards, GT gates, constraints complete, golden requests, stage 3 IO) 299 passed, 1 skipped.
- `python3 tools/board_pins_import.py boards/kr260/pins_import.yaml --source-dir <the two pinned sources> --check`: no difference.
- Leak gate, public-file checks and CI: see the PR and `progress/336.log`.

## What is illustrative

Nothing was measured on Vivado or on the board. That the Constraints role will now map `sfp_mgt_refclk_p` in `board_constraints` and write the clock on the port is expected from the tool output, not shown in a run.

## Known gaps

- **No live run (item 5 skipped).** It needs the PR's CI green first (2.5 to 5.5 h, and this executor does not merge), then about 220 minutes in the heavy slot, from a start at 72 % weekly usage. The planner can launch r7 from merged main.
- The Architect may still declare the reference clock on a name the agent maps by hand; the stage 1 check only knows whether the board has a pair, not which port name the design will use.
- The quad number in the pin file comes from `board.yaml` (Vivado package database, brief 56A), not from the B96 source.
- Boards other than the KR260 with transceivers (zcu104, aup_zu3, genesys2, nexys_video) have no `gt` block in `board.yaml`; a declared reference clock there is refused at stage 1 even where the hardware has one. That is the safe direction, and needs sourced pin data per board.

## Gotchas

- `parse_xdc` (`tools/inventory_check.py`) still reads only `-dict` lines with an `IOSTANDARD`, so the transceiver pins are not in the master-port table; they are read by `parse_gt_pins` and `board_gt_pins` next to it. This keeps every existing consumer unchanged.
- The importer's `std_from_pin` merge and `iostandard` rules are untouched; the class applies only to a pin with no standard from any source.

## Course impact

None: no new measured fact. (A rule, that a dedicated transceiver pin takes no IOSTANDARD, is UG576's.)

## Follow-ups for the planner

1. Launch p6 r7 from merged main (335's method) to see whether the Constraints role now places and clocks the reference port, and to reach the stage 9 pause.
2. Optionally put the "constrain the reference clock on its port, never on the buffer pin" sentence in the Constraints role prompt through a knowledge PR.
3. CDC-13: decide whether the Architect's `crossings` should require a named synchroniser for a clock-mux select (an architecture rule), since the RTL repair loop cannot change the frozen architecture.
4. Source transceiver pins for the other boards that have them (zcu104, aup_zu3) when their `gt` blocks are written.
