# Brief 283 report: the IP library's characterisation re-measured with a timed boundary

Plain headline: **31 of 68 rows lose more than 3 % of their estimated Fmax when the block boundary is timed (23 of 42 on the Artix-7, 8 of 20 on the Kria K26, none of 6 on the Zynq-7000), the worst by 26.4 %, the median row by -2.3 %. In 28 of those 31 rows the drop is beyond what the unchanged flow does by itself (the control re-run of the same flow with the boundary off) and the worst path is at a port. Rows that missed their own clock: 18 before, 33 now.** Numbers: [results/283_ipchar_timed_boundary/README.md](../results/283_ipchar_timed_boundary/README.md) and `records/`. PR #414 (not merged).

## Done

- Pre-registered ([PREREG.md](../results/283_ipchar_timed_boundary/PREREG.md), pushed before any Vivado run), one dated amendment (rows whose netlist differs from the control are re-run once).
- Check first: `flow/ipchar.tcl` on main already timed the boundary for block-alone runs (briefs 274 and 276; `ooc_boundary:` lines in every job's log). No flow fix needed.
- All 68 rows of all 18 char files re-run with Vivado 2026.1 at each file's own clock, default settings (fraction 0.25, reference insertion), under the heavy slot (`FPGA283`, peak 3.5G, one thread, memory-capped scope). A control (boundary off, same flow) for all 68 rows, nothing recorded into `ip_lib`. One amendment-1 re-run of 7 rows.
- Old figures kept: whole old files in `results/283_ipchar_timed_boundary/before/`, and `before_boundary` (LUT, FF, WNS, Fmax, date) in each new row. The lookup reads the new, timed `wns_ns` and `fmax_mhz`. Each file's `flow` text says the boundary is timed and `boundary` records fraction and reference.
- Code: `flow/ipchar.py` (`worst_path_port`, `before_boundary`, `boundary`, `--build-dir`, `--no-record`), `flow/ipvariants.py` (row keys), `flow/net/ipdoc.py` (READMEs say the ports are timed), `agent/tests/test_150_ip_lookup.py` (one test updated, see below), new `flow/tests/test_283_ipchar_boundary.py`.
- Docs: `docs/ip_variants.md` (characterisation section), `docs/ooc_clock_source.md`, regenerated entry READMEs and `VERIFIED.md` records, `ip.yaml` status and `when` texts that quoted old Fmax figures, README row, journal line, `site/` `changes.yaml` entry and `merged_prs.json` line, site regenerated.
- Site library pages: the FPGA site has no page that shows library Fmax from the char files (searched `site/`); nothing to update there beyond the changes entry.

## How it was verified

- Timed run and control: Vivado logs under `build/ipchar*/` (not committed); `records/worst_setup/` holds each timed row's worst setup report. `score.py` and `apply_rerun.py` recompute every number from the char files, the `before/` copies and the build directories; `make_readme.py` writes the README from `records/*.json`.
- `pytest flow/tests/test_283_ipchar_boundary.py flow/tests/test_63a_ipvariants.py flow/tests/test_271_ooc_clock_src.py flow/tests/test_144_verified.py flow/tests/test_68_doccheck.py`, `agent/tests/test_150_ip_lookup.py` (with `FDA_PROMPTS_DIR` at a KB worktree at 57dc8ca), `site/tests` (see PR checks for the final state).

## What the numbers say (and do not)

- Noise against effect: the control reproduces the old figures within a median 1.6 % on the Artix-7 (largest 8.9 %, 13 of 41 rows beyond 3 %), exactly on the K26, within a median 1.4 % on the Zynq-7000. Of the 31 losing rows, 28 also lose more than 3 % against the control and have the worst path at a port (input 30 rows, output 6, both 2, in all 38 rows; 30 rows keep a register-to-register worst path). The other 3 are inside the control spread.
- The Zynq-7000 sg_dma rows are insensitive (register-to-register worst path), but synthesis gives the same netlist with the boundary on and off, and `opt_design` removes about 80 more LUTs when the ports are unconstrained: a repeatable effect of the boundary on the optimiser. Amendment 1 re-ran them once; the re-run is identical, so they are flagged in the README, not replaced.
- Lookup: for a fixed query (each entry with two or more variants, each characterised point, order by Fmax and throughput, and the set meeting the entry's own clock) the order changes at 5 of 18 points and the clock-meeting set at 7. Examples: all fir variants stop meeting 4 ns (250 MHz); the eth_mac_rgmii variants stop meeting 125 MHz at both depths; on the K26 `lutram` overtakes `bram` for icmp_echo (2 KB) and ipv4_udp_tx (1472 B). `crc32_step` `word` now has an Fmax (221 MHz, input path timed), so a lookup with a clock gets "fits" where it used to get "unknown"; `test_150_ip_lookup.py::test_a_variant_with_an_unmeasured_fmax_is_unknown_not_rejected` was rewritten to strip that figure and a new test states the new answer. CI caught a second test with the same cause: `agent/tests/test_62a_closure.py::test_plan_uses_ipvariants_choose_for_an_ip_lib_entry` planned a fir at 250 MHz, which no variant now meets (best 244 MHz); it plans at 200 MHz.

## What is illustrative

- The boundary budget (a quarter of the period each way) is an assumption from brief 274, not a measured parent. Fmax = 1000 / (period - WNS) with a fixed fraction of the period is an estimate; for a path at a port it shows the budget's effect, not a closure frequency. fir `dist_ram` and `serial` at 4 ns have a combinational input-to-output path as the worst path; its slack is set by the budget (half the period minus its delay), not by the block's registers.

## Known gaps

- One part per file, one clock per file, one placement per row; the control is one re-run per row, not a repeated measurement.
- K26 has no `HD.CLK_SRC` model, so its reference carries about 0.04 ns of insertion instead of about 1.6 ns; its rows are timed against an almost zero-latency reference.
- Rows that changed for RTL reasons since the old measurement (dds_awg 113 to 133 LUTs, reset conventions of 2026-11-14) are not the boundary's doing; the control shows it.
- Power and the resource columns were re-measured but not compared; no board; no live model run.
- Prose in `ip.yaml` (status and `when` lines) was updated for the entries whose figures moved; `sg_dma` quotes brief 241's numbers (2.5 ns, ports unconstrained) next to the characterisation figures, and its DATASHEET/results text from brief 241 is unchanged.

## Gotchas

- Vivado's report prints `Source:` and `Destination:`, not `Startpoint:`/`Endpoint:`. The first version of the port parser used the wrong words and recorded "none" for every row; the Artix-7 rows were fixed with `--parse-only` and a test now covers the report format.
- A single timed run of `eth_mac_rgmii` `lutram` at 32768 bytes pruned the whole 32 kB buffer at synthesis (222 LUTs against 9024 in the control and 9027 in the old row); the re-run per amendment 1 gave 9035 LUTs and replaced the row. Cause not found: same RTL and same inputs as the control. Worth watching: a synthesis result that depends on something other than the netlist input would make any single-run characterisation fragile.
- A few Vivado messages `Route 35-198` ("no HD.PARTPIN_LOCS") appear in timed runs; harmless here.

## Course impact

- None to a lesson as such. If a course lesson quotes block-alone Fmax from the IP library, it should say the figure depends on the boundary budget: lesson text not changed here.

## Follow-ups for the planner

- Decide whether the agent's closure and sizing logic should use the timed figures with the default quarter budget or a per-entry budget; today an entry with registered ports would read better than one with logic at its ports for the same reason.
- Decide whether to register the ports of the blocks whose worst path is now at a port (arp_responder, crc32_step, mdio_master, the fir variants) and re-measure; this report does not change any RTL.
- Investigate the one-off pruned RAM above (a possible Vivado 2026.1 issue); and the ~80 LUTs that `opt_design` removes only with unconstrained ports.
- Add the timed-boundary note to any published page that quotes library Fmax.

## How to explain this in an interview

Block-alone numbers flatter a block that has logic at its ports: once the ports are timed against a modest parent budget, about half the library's rows lose speed, and a control run of the unchanged flow is what lets one say the loss is the boundary and not placement noise. The method (pre-register, keep the old figures, control run, rerun rule fixed before looking) mattered more than any single number.
