# Brief 293 report: do the IP library's quoted Fmax figures hold on the Nexys A7?

Plain headline: **nothing failed on the board. Four library rows (`adc_histogram` dist_ram and bram, `ipv4_udp_tx` bram and lutram) gave the
simulation's signature in 3 of 3 runs at every one of twelve clocks, from 125 MHz to 400 MHz, so no quoted figure was contradicted; but two
controls at 300 and 400 MHz, with routed slack of -2.268 and -3.247 ns, also passed, so the test cannot say where the limit is and a board pass does not confirm the tool's slack. The
one place the quoted figures did not carry over is the harness build's own routed slack: for both `adc_histogram` rows the quoted clock had negative slack (by 5.5 % and 4.0 %).** The model that did the work is Claude Sonnet 5.5; no model produced a score.

## Done

- Pre-registration first ([PREREG.md](../results/293_nexys_fmax_validation/PREREG.md), committed before any build): four rows from the two blocks with xc7a100t char rows that PR #418 does not touch,
  a claim clock (highest integer-MMCM clock at or below the quote) and a stress clock (about 10 % above), a fixed-seed LFSR stimulus, the pass rule (signature equals the simulation's, read over the UART), 3 runs per point, and what counts as the claim holding.
  An early draft listed a third block that PR #418 changes; it was replaced before any build.
- A harness ([designs/b293_nexys_fmax](../designs/b293_nexys_fmax/README.md)): MMCM test clock, clock-domain crossings through XPM macros, per-block wrappers with registered inputs and outputs, a signature register and a
  gated clock counter that checks the achieved clock on the board (every point read back within 0.5 % of its intended frequency).
- Reference signatures from Icarus Verilog at full length ([reference.json](../results/293_nexys_fmax_validation/reference.json)); an independent Python model of the `adc_histogram` stimulus equals them.
- Twelve points built (Vivado 2026.1) and run on the board, 3 runs each, through `flow/board_check.py` (JTAG SRAM only): the eight pre-registered, two follow-ups for the rows whose claim clock had negative slack, two controls.
- Records, README, this report, a seeded-fault check of the signature, the design's handover documents, a line in the IP lookup docs, the README row, the site entry.

## How it was verified

- Simulation: `python3 results/293_nexys_fmax_validation/reference.py` (both starts of the test give one signature; the two RAM variants of each block agree; the Python model equals the RTL for the adc rows);
  `python3 -m pytest designs/b293_nexys_fmax/tests` runs the short-length version in CI.
- Builds: `flow/run_vivado.sh` per point, one routing each; `collect.py` reads the routed WNS of the test clock from the post-route timing summary of the programmed bitstream; `records/builds/<point>` keeps the reports and `records/builds.json` the bitstream hashes.
- Board: `results/293_nexys_fmax_validation/board_row.sh <row>`, one hold per row under `_handoff/nexys_board.lock`, each under 10 minutes; the program step checks the device by cable serial, the build ID over JTAG and over the UART, power and junction gates, and reads the XADC (all runs inside the Artix-7 -1 recommended operating conditions; 30.4 to 33.0 C at programming).
- Seeded faults: `sensitivity.py`; all five faults change the signature in simulation.
- `python3 flow/doccheck.py --check --strict` and the site tests are in the PR description.

## What the numbers say (and do not)

- By the pre-registered rule: `utx` and `utl` held at their claim clocks (positive slack, 3 of 3); `adcd` and `adcb` did not reproduce their claim clocks in this context (negative slack), and held at their follow-up clocks (166.667 and 142.857 MHz, positive slack, 3 of 3).
  All stress points passed 3 of 3, four of them with negative slack (reported as margin, not as a finding). No point failed on the board, so no "gap in the characterisation" of the kind the brief looks for was found.
- The in-context Fmax estimate of one row moves by roughly 5 or 6 % with the clock asked for, so a single-run estimate (the library's, or these) is good to about that; `utx` reaches 167.3 MHz when asked for 166.667, 11 % above its quote.
- The test does not discriminate: at 300 and 400 MHz the dist_ram `adc_histogram` still gave the right answer with slack of -2.268 and -3.247 ns. The reason is not established (candidates: a slow-corner model much more pessimistic than this die at 31 C; a worst path that the stimulus rarely exercises; a late value not being wrong when captured).
  What it does show is that the tool's negative slack is not a prediction of failure on this board.
- One die, one temperature, one routing per point.

## What is illustrative

- The two controls (chosen after seeing results), the test length (2 to the 20th or 21st clocks), the particular stimulus. The Fmax estimates "in context" are single runs.

## Known gaps

- See [the results README](../results/293_nexys_fmax_validation/README.md#known-gaps-and-limits): operating conditions read at programming time only; two blocks tested; the blocks PR #418 changes and `eth_mac_rgmii` not tested; the limit not found.

## Gotchas

- `flow/run_vivado.sh` and `flow/hw.py` refuse a Vivado while another runs (`FDA_VIVADO_MAX`, capped at 2 by `hw.py`): a build beside another lane's Vivado needs `FDA_VIVADO_MAX=2`, and a board step cannot run while two Vivados run. Plan board holds between builds.
- A heavy-slot lock text of "FPGA: 293 builds, ..." is not matched by an owner-checked release written for "FPGA: 293 builds:"; the release must match the text taken.
- A signature that depends on state left from an earlier start (the block's identification counter, a held sample) differs between two starts of one load; the wrapper resets the block and its sample at each start.
- Two `set_false_path` lines in a design's XDC duplicate the flow's own for the board's slow ports and fail the `exceptions_clean` gate; an AND of two asynchronous inputs before a reset synchroniser fails CDC-10.
- The XPM clock-domain-crossing macros' first stage must not have logic before it; the test clock's reset is two synchronisers combined in a flop.

## Follow-ups for the planner

- Decide whether to find the limit: a stimulus that exercises the worst path on purpose, or an over-clock of a block with a short worst path, so that a board result discriminates. Without one, board validation of Fmax is a no-contradiction check only.
- When PR #418 merges, run the same rule on the blocks it changes (the registered-boundary variants are the interesting ones), and re-read this page's quoted figures against the new char rows.
- The Fmax spread of one row across clocks (roughly 5 or 6 %) is evidence for a library statement that a single-run figure has that tolerance; the lookup text does not say so yet (not changed here: `docs/ip_variants.md` is in PR #418).

## Course impact

- None. No lesson of the FPGA course changes: the result is a no-contradiction check with a test that cannot discriminate, and the course states no Fmax figure from the library.
