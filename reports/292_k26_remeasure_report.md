# Brief 292 report: the K26 characterisation re-measured with the clock buffer modelled

Plain headline: **with the clock buffer modelled, 12 of the 20 Kria K26 characterisation rows lose more than 3 % of their estimated maximum frequency, 2 gain more than 3 % and 6 stay within 3 % (median -4.35 %, range -15.5 % to +5.7 %); the 8 rows brief 289 had not re-measured behave the same way (6 lose more than 3 %, none gains more than 3 %, median -5.25 %).** The K26 char files now hold the new figures, the earlier ones stay in each row as `before_clock_source`, and the IP lookup reads the new figures. The change is a modelling choice acting through insertion (1.0 to 2.4 ns) and placement, one placement per row; the figures are estimates, not a board result.

## Added after PR #418 (brief 286) merged

Main moved while this PR was open; it was merged in (never rebased) and the 10 registered-variant K26 rows of 286 (arp_responder `reg_in`, icmp_echo `bram_reg` and `lutram_reg`, igmp_join `reg_in`, ipv4_udp_rx `reg_cfg`, two points each) were measured without the buffer. PREREG.md amendment 1 (pushed before their runs) extended the rule to them; they were run alone (heavy slot 1, peak 5G declared, about 40 minutes) and take the new figures with 286's kept as `before_clock_source`. **Does 286's registered-over-base gain on the K26 still hold with both sides buffer-modelled? In part.** More than 3 % above the base: 4 rows before and 4 now (not the same four); more than 3 % below: 5 before, 2 now. It holds for icmp_echo `bram_reg` (+17.4 % and +9.1 % before, +16.5 % and +6.1 % now) and for igmp_join `reg_in` at 4 groups (+7.9 % to +13.2 %); it is gone for icmp_echo `lutram_reg` at 16 KB (+10.0 % to -1.6 %); the UDP receiver's `reg_cfg` goes from 4 to 6 % below its base to +4.9 % and +2.5 %; arp_responder `reg_in` stays below its base (-5.1 % to -13.8 % at 4 entries, -6.7 % to -6.2 % at 16). Most of the swing is the base rows falling (up to 9 % at the UDP receiver) while the registered rows moved by -12.8 % to +1.3 % against 286's figures. 286's statement that registering did not help on the K26 was made before the buffer was modelled and should be read with this table (`results/292_k26_remeasure/README.md`). The lookup's variant order changed at 5 of 10 points; the set of variants meeting the clock did not change. A defect found on the way: `flow/ipchar.py` would have given a registered row a `before_boundary` (it never had one); fixed and tested (`test_283`, `test_286`).

## Done

- Pre-registration ([PREREG.md](../results/292_k26_remeasure/PREREG.md)), committed and pushed before any run: the 8 rows, the measures, the comparison rules and the lookup rule (all 20 K26 rows take the new figures, the old kept as `before_clock_source`, or a stated reason why not).
- All 20 K26 rows run (icmp_echo 4, igmp_join 2, ipv4_udp_rx 2 new; the 12 of brief 289 run again because its build folders were gone and a char file needs the full row). No job failed. The 12 reproduced brief 289 exactly on WNS, LUT, FF and insertion.
- `flow/ipchar.py` writes `before_clock_source` and a `clock_source` field; `flow/ipvariants.py` accepts the row key; `flow/net/ipdoc.py` says so in the block README. The six char files, `ip.yaml` status texts, READMEs, `VERIFIED.md` and `verified.json` of the six blocks, `docs/ip_variants.md` and `docs/ooc_clock_source.md` were updated. The 286 work (PR #418) was not touched.
- Results: [results/292_k26_remeasure/README.md](../results/292_k26_remeasure/README.md) (tables, what the lookup reads per block, ranking check, records, gaps, reproduce).

## How it was verified

- Vivado 2026.1 through `python -m flow.ipchar`, heavy slot 1 (`FPGA: 292 K26 re-measure`, declared peak 5G), memory-capped scope, about 90 minutes for six batches.
- `python results/292_k26_remeasure/score.py`, `ranking.py`, `make_readme.py` recompute every figure from the committed char files and run folders.
- `pytest` of `flow/tests/test_283_ipchar_boundary.py` (a new test: every K26 row carries `before_clock_source` and the file names the site), `test_289_k26_clock_source.py`, `test_271_ooc_clock_src.py`, `test_144_verified.py`, `agent/tests/test_150_ip_lookup.py`, `test_62a_closure.py`, `test_267_documents.py` (124 passed), and the 225 ip and verified tests; `flow/net/ipdoc.py --check` clean. Site and doccheck: see the results README and the PR.

## What the numbers say (and do not)

- Input-started rows lose slack as pre-registered (10 of 13 with lower WNS); the expectation did not hold for register-to-register rows: 3 of 5 lost 7.3 % to 10.8 %. Why was not isolated.
- 2 rows gain more than 3 %; a buffer model cannot make a path faster, so those are placement or optimiser spread. 9 rows differ in LUT count (6 sg_dma, 3 new); FF counts are equal.
- Lookup: the set of variants meeting the clock does not change at any of the 4 variant points; the Fmax order changes at one (ipv4_udp_tx, MAX_PAYLOAD 1472: block RAM first again). All K26 rows still meet their clocks.

## What is illustrative

- Any single row's change (one placement), the site `BUFGCE_X0Y24`, and the quarter-period boundary budget.

## Known gaps

- No perturbed-placement repeat; one site; the cause of the larger losses not isolated; other UltraScale+ parts have no property; no board run.

## Gotchas

- `flow.ipchar --parse-only` writes the char file; it is the intended route here, and it keeps `before_clock_source` only on the first rewrite (a file with `clock_source` is left as it is).
- `python -m flow.verified --all` rewrites every record in the repository (the commit line differs); only the six blocks' records were kept.
- `python -m agent ip` needs the access key, so the lookup was read through `flow.ipvariants.choose` (the same function).

## Course impact

None: no lesson quotes K26 block-alone figures.

## Follow-ups for the planner

1. If the loss size matters, one placement-perturbation repeat on arp_responder and ipv4_udp_tx lutram would separate the property from placement spread.
2. Consider a BUFGCE site for other UltraScale+ parts when a brief uses them out of context.
3. PR #418 (286) adds registered variants whose K26 rows, if any, were not measured with this brief's rule; merge order: if #418 lands first, merge main in and keep both sides' char rows.
