# Brief 289 report: K26 block-alone builds get a clock-buffer model

Plain headline: **the Kria K26 had no clock-buffer model in block-alone runs because the flow simply had no entry for it, not because the tool cannot do it; the flow now sets `HD.CLK_SRC` to `BUFGCE_X0Y24` there, and the insertion the boundary delays use goes from 0.04 ns to 1.0 to 2.4 ns (median 1.78) depending on placement, against 1.8 ns on the Artix-7.** On 12 re-measured K26 rows Fmax changes by -15.5 % to +5.7 % (median -3.4 %). The committed char files and the IP lookup are unchanged; 8 K26 rows are not re-measured.

## Done

- Diagnosis first (crc32_step, 4 ns, K26 and xc7a100t, real boundary delays): the flow set `BUFGCTRL_X0Y16` on the Artix-7 (insertion 1.817 ns) and nothing on the K26 (insertion 0.043 ns): `SITES` in `flow/ooc_clock_src.py` had no `k26` key. No clock buffer cell is placed in either case; the property models it. The K26 accepts a `BUFGCE` site; four tried: X0Y24 2.231, X0Y0 2.507, X0Y48 2.735, X0Y72 3.012 ns. Tcl: `results/289_k26_clock_insertion/diagnose.tcl`; numbers: `records/*.diag.txt`.
- Pre-registration ([PREREG.md](../results/289_k26_clock_insertion/PREREG.md)) committed and pushed before the re-measurement: cause, fix (`BUFGCE_X0Y24`), and the rows (all K26 rows of arp_responder, ipv4_udp_tx and sg_dma: 12 rows; sg_dma has four rows whose worst path is internal).
- Fix: `SITES["k26"] = "BUFGCE_X0Y24"` in `flow/ooc_clock_src.py` (it feeds `flow/ipchar.py` and `flow/arith_pareto.py`); test `flow/tests/test_289_k26_clock_source.py`. 7-series unchanged: the jobs file for xc7a100t is identical apart from the build path, and a real run of crc32_step reproduces both committed rows exactly.
- Re-measurement of the 12 rows (old against new), `results/289_k26_clock_insertion/README.md`, `records/rows.json`, `records/summary.json`, the worst setup reports.
- Docs: `docs/ooc_clock_source.md` (new section), `docs/ip_variants.md` (one sentence), README row, journal line, site entry.

## How it was verified

- Vivado 2026.1, one thread, memory-capped scope, heavy slot 2 (`FPGA: 289 K26 insertion`, declared peak 2G; the tool's own peak read 4.4 GB of address space on the K26 and the scope cap of 3G held), load under 6 at start.
- `python results/289_k26_clock_insertion/score.py` recomputes every figure from the committed char rows and the run folders; `make_readme.py` writes the README. `pytest flow/tests/test_289_k26_clock_source.py flow/tests/test_271_ooc_clock_src.py flow/tests/test_283_ipchar_boundary.py flow/tests/test_137_arith_pareto.py`: passed.
- 7-series check: `records/a7_crc32_step_unchanged.txt` (word: WNS -0.524 ns, 221.0 MHz; byte: +0.048 ns, 253.0 MHz; both equal to the committed rows; insertion 1.817 ns).

## What the numbers say (and do not)

- The insertion is now of the same size on both parts, but it follows placement (1.0 to 2.4 ns on the K26 rows; 2.23 ns for crc32_step at the same site).
- Fmax: 6 rows lose more than 3 %, 2 gain more than 3 %, 4 are within 3 %. Pre-registered expectation (lower WNS where the old worst path starts at an input port): held for 4 of 6 rows; the other two rose. A gain cannot be the buffer model's doing; it is placement or optimiser spread. The cause of the larger losses was not isolated (same placement, with and without the property: not run).
- All six sg_dma rows changed LUT count by 3 to 15 (0.6 % to 2.9 %): the optimiser acts on the changed timing. The worst-path kind changed on 6 rows.
- The K26 boundary figures of brief 283 therefore moved by a few percent to 15 % when the buffer is modelled; they are not a pure 7-series-comparable number yet, because one placement per row and one site are noise-prone.

## What is illustrative

- The site `BUFGCE_X0Y24` (chosen on one block from four tried), the quarter-period boundary budget, and any reading of a single row.

## Known gaps

- 8 K26 rows not re-measured: icmp_echo (4), igmp_join (2), ipv4_udp_rx (2); the char files, `before_` fields and the lookup are not updated (the char files are pinned by the blocks' VERIFIED records; a follow-up that re-runs all 20 K26 rows can replace them with a `before_clock_source` field).
- One placement per row; no perturbed repeat. One site. Other UltraScale+ parts have no property. No board.
- The two slot rules: the declared peak of 2G was below the tool's reported 4.4 GB address-space peak (resident use was inside the 3G scope cap); a larger declaration is advisable for K26 runs.

## Gotchas

- `HD.CLK_SRC` on a K26 port is accepted for a site that is far from the block; the insertion then includes the long route. The 7-series `BUFGCTRL_X0Y16` is a valid K26 site name too (32 BUFGCTRL sites), which could hide the error: the flow must use `BUFGCE`.
- `ooc_insertion` reads 0 after routing for a block with no register-to-register path (crc32_step): `ooc_refine` then keeps the post-placement value ("not applied" line in the log). It is the existing behaviour, seen on both parts.
- `ipchar --parse-only` writes the char file even with `--no-record`; the scoring script reads the run folders directly instead.

## Course impact

None. A search of `FPGA_Design_Course/lessons` for `CLK_SRC` and `clock insertion` finds only board I/O clock insertion (part 3 lesson 3, part 10 lesson 2) and a cost-of-run note (part 19 lesson 8); no lesson quotes block-alone K26 insertion. No course branch.

## Follow-ups for the planner

1. Re-run the 8 remaining K26 rows, and decide whether to replace the K26 char rows (with `before_clock_source`, regenerating the VERIFIED records) once all 20 are done.
2. If the size of the loss matters, run one placement-perturbation repeat on arp_responder and ipv4_udp_tx lutram to separate the property from placement spread.
3. Consider a `BUFGCE` site for the other UltraScale+ parts (xczu3eg) when a brief uses them out of context.

## How to explain this in an interview

A block built alone needs a stand-in for the clock buffer it will sit behind; the K26 flow had none because nobody had told the tool which buffer site to assume, so its timing looked 1.8 ns kinder than the Artix-7's. Naming a global buffer site fixed that, and the honest result is that the numbers moved by a few percent, in both directions, because the tool also places differently.
