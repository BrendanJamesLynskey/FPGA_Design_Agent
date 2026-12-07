# Brief 292: the 8 remaining K26 rows re-measured with the clock buffer modelled, and the lookup settled

Plain headline: **with the clock buffer modelled, 12 of the 20 Kria K26 characterisation rows lose more than 3 % of their estimated maximum frequency, 2 gain more than 3 % and 6 stay within 3 % (median change -4.35 %, range -15.5 % to +5.7 %); the 8 rows brief 289 had not re-measured behave the same way (6 lose more than 3 %, none gains more than 3 %, median -5.25 %).** The char files for all six K26 blocks now hold the new figures, the earlier ones stay in each row as `before_clock_source`, and the IP lookup reads the new figures. The 12 rows brief 289 measured were run again for their full records and reproduced brief 289's WNS, LUT, FF and insertion exactly on all 12 of 12. The change is a modelling choice acting through insertion (1.0 to 2.4 ns, median 1.78) and placement, one placement per row; the figures are estimates, not a board result.

## Setup

- Pre-registration: [PREREG.md](PREREG.md), committed and pushed before any run. Vivado 2026.1, one thread, place and route, `python -m flow.ipchar <block> --part xck26-sfvc784-2LV-c --build-dir build/ipchar292 --no-record`, each file's own clock (8 ns; sg_dma 4 ns), `HD.CLK_SRC BUFGCE_X0Y24` (brief 289), boundary delays a quarter of the period against a virtual clock carrying the measured insertion. Heavy slot 1, declared peak 5G, memory-capped scope 6G; the six batches took about 90 minutes.
- Rows: the 8 that brief 289 listed as not re-measured (icmp_echo 4, igmp_join 2, ipv4_udp_rx 2) and, for full records, the 12 it did measure (arp_responder 2, ipv4_udp_tx 4, sg_dma 6). No row was dropped or swapped; no job failed, so no re-run.
- The char files were then rewritten from these runs with `python -m flow.ipchar <block> --part xck26-sfvc784-2LV-c --build-dir build/ipchar292 --parse-only` (a deviation from PREREG.md, which named an apply script: the runner's own `--parse-only` does the same and needs no new code). `flow/ipchar.py` now writes `before_clock_source` (the earlier row's lut, ff, wns_ns, fmax_setup_mhz, fmax_mhz, fmax_bound, worst_path_port, date) on rows of a K26 file that has no `clock_source` field, and a `clock_source` field (site, family) and a sentence in `flow` for every file whose part has a site. Each row's `before_boundary` is unchanged.

## The 8 rows not measured before (old = committed row of brief 283, new = this run)

| Row | Clock ns | Insertion (ns) | WNS old / new (ns) | Fmax old / new (MHz) | Fmax change | Worst path old / new | LUT old / new |
|---|---|---|---|---|---|---|---|
| icmp_echo bram: BUF_BYTES 2048 | 8 | 2.306 | +3.767 / +3.260 | 236.2 / 211.0 | -10.7 % | input / input | 397 / 397 |
| icmp_echo bram: BUF_BYTES 16384 | 8 | 2.139 | +3.619 / +3.489 | 228.3 / 221.7 | -2.9 % | input / input | 411 / 412 |
| icmp_echo lutram: BUF_BYTES 2048 | 8 | 1.475 | +3.913 / +3.591 | 244.7 / 226.8 | -7.3 % | none / input | 823 / 823 |
| icmp_echo lutram: BUF_BYTES 16384 | 8 | 1.468 | +1.883 / +1.973 | 163.5 / 165.9 | +1.5 % | input / none | 3859 / 3857 |
| igmp_join base: N_GROUPS 4 | 8 | 1.033 | +3.614 / +3.461 | 228.0 / 220.3 | -3.4 % | input / input | 1024 / 1022 |
| igmp_join base: N_GROUPS 8 | 8 | 1.528 | +3.570 / +3.356 | 225.7 / 215.3 | -4.6 % | input / input | 1502 / 1502 |
| ipv4_udp_rx base: N_PORTS 4 | 8 | 2.423 | +3.564 / +3.108 | 225.4 / 204.4 | -9.3 % | input / input | 447 / 447 |
| ipv4_udp_rx base: N_PORTS 8 | 8 | 1.834 | +3.250 / +2.951 | 210.5 / 198.1 | -5.9 % | input / input | 487 / 487 |

## All 20 rows

| Row | Clock ns | Insertion (ns) | WNS old / new (ns) | Fmax old / new (MHz) | Fmax change | Worst path old / new | LUT old / new |
|---|---|---|---|---|---|---|---|
| icmp_echo bram: BUF_BYTES 2048 | 8 | 2.306 | +3.767 / +3.260 | 236.2 / 211.0 | -10.7 % | input / input | 397 / 397 |
| icmp_echo bram: BUF_BYTES 16384 | 8 | 2.139 | +3.619 / +3.489 | 228.3 / 221.7 | -2.9 % | input / input | 411 / 412 |
| icmp_echo lutram: BUF_BYTES 2048 | 8 | 1.475 | +3.913 / +3.591 | 244.7 / 226.8 | -7.3 % | none / input | 823 / 823 |
| icmp_echo lutram: BUF_BYTES 16384 | 8 | 1.468 | +1.883 / +1.973 | 163.5 / 165.9 | +1.5 % | input / none | 3859 / 3857 |
| igmp_join base: N_GROUPS 4 | 8 | 1.033 | +3.614 / +3.461 | 228.0 / 220.3 | -3.4 % | input / input | 1024 / 1022 |
| igmp_join base: N_GROUPS 8 | 8 | 1.528 | +3.570 / +3.356 | 225.7 / 215.3 | -4.6 % | input / input | 1502 / 1502 |
| ipv4_udp_rx base: N_PORTS 4 | 8 | 2.423 | +3.564 / +3.108 | 225.4 / 204.4 | -9.3 % | input / input | 447 / 447 |
| ipv4_udp_rx base: N_PORTS 8 | 8 | 1.834 | +3.250 / +2.951 | 210.5 / 198.1 | -5.9 % | input / input | 487 / 487 |
| arp_responder base: CACHE_N 4 | 8 | 2.207 | +3.281 / +3.080 | 211.9 / 203.3 | -4.1 % | input / input | 514 / 514 |
| arp_responder base: CACHE_N 16 | 8 | 1.731 | +2.660 / +2.395 | 187.3 / 178.4 | -4.8 % | input / input | 1124 / 1124 |
| ipv4_udp_tx bram: MAX_PAYLOAD 1472 | 8 | 1.026 | +4.179 / +4.233 | 261.7 / 265.5 | +1.5 % | input / input | 489 / 489 |
| ipv4_udp_tx bram: MAX_PAYLOAD 8972 | 8 | 1.017 | +4.208 / +3.707 | 263.7 / 232.9 | -11.7 % | input / input | 531 / 531 |
| ipv4_udp_tx lutram: MAX_PAYLOAD 1472 | 8 | 2.428 | +4.316 / +3.639 | 271.4 / 229.3 | -15.5 % | input / input | 827 / 827 |
| ipv4_udp_tx lutram: MAX_PAYLOAD 8972 | 8 | 1.513 | +3.107 / +3.372 | 204.4 / 216.1 | +5.7 % | input / none | 2578 / 2578 |
| sg_dma base: DATA_W 32, DIR 0 | 4 | 2.233 | +1.005 / +0.644 | 333.9 / 298.0 | -10.8 % | none / none | 475 / 478 |
| sg_dma base: DATA_W 32, DIR 1 | 4 | 2.067 | +0.981 / +0.671 | 331.2 / 300.4 | -9.3 % | none / input | 484 / 490 |
| sg_dma base: DATA_W 64, DIR 0 | 4 | 1.829 | +0.920 / +0.833 | 324.7 / 315.8 | -2.7 % | none / input | 499 / 504 |
| sg_dma base: DATA_W 64, DIR 1 | 4 | 1.836 | +0.970 / +0.906 | 330.0 / 323.2 | -2.1 % | none / input | 505 / 510 |
| sg_dma base: DATA_W 128, DIR 0 | 4 | 1.033 | +0.924 / +1.044 | 325.1 / 338.3 | +4.1 % | output / input | 510 / 525 |
| sg_dma base: DATA_W 128, DIR 1 | 4 | 1.471 | +0.878 / +0.966 | 320.3 / 329.6 | +2.9 % | output / none | 509 / 512 |

## Noise or effect

- Over the 20 rows: 12 lose more than 3 %, 2 gain more than 3 % (ipv4_udp_tx lutram 8972 and sg_dma DATA_W 128, DIR 0), 6 are within 3 % (not claimed as changes). Over the 8 new rows: 6 lose more than 3 %, 0 gain more than 3 %, 2 are within 3 % (icmp_echo bram 16384 and lutram 16384).
- Pre-registered expectation: rows whose old worst path starts at an input port lose slack. It held for 10 of the 13 input-started rows (6 of 7 among the new 8; the exception is icmp_echo lutram 16384, +1.5 %, inside 3 %). It was not a safe guide for the old register-to-register rows: of the 5 rows whose old worst path was internal, 2 stayed within 3 % and 3 lost 7.3 % to 10.8 % (icmp_echo lutram 2048 and sg_dma DATA_W 32, both directions); the new worst path of those rows starts at an input port in 2 of 3 cases. Why they lose was not isolated (not tested: the same placement with and without the property).
- Repeatability: the 12 rows run a second time reproduced brief 289 exactly (12 of 12 on WNS, LUT, FF and insertion), as brief 283's control showed for the K26 flow. A difference between old and new on a row is therefore the clock-source setting acting through insertion and placement; the two cannot be separated with one run per row. A gain cannot be the buffer model making a path faster: it is placement or optimiser spread.
- The worst-path kind changed on 8 of 20 rows (2 of the 8 new ones). 9 rows have a different LUT count against the old row (the 6 sg_dma rows, by 3 to 15 LUTs, and 3 of the new 8, by 1 to 2 LUTs); FF counts are equal on every row. Flagged, not discarded: the optimiser acts on timing and the timing changed.
- Insertion: 1.017 to 2.428 ns over the 20 rows (median 1.78); it follows where the placer puts the block relative to the one buffer site.

## What the IP lookup reads now

`agent ip` and `flow/ipvariants.py` read each row's own `wns_ns` and `fmax_mhz`, so for all 20 K26 rows they read the new, buffer-modelled figures; the Artix-7 and Zynq-7000 rows are untouched. Per block (K26 only; "meeting the clock" is WNS at or above zero at the file's clock):

| Block | Rows | Clock ns | Fmax the lookup read before (MHz) | reads now (MHz) | Rows meeting the clock before / now |
|---|---|---|---|---|---|
| arp_responder | 2 | 8 | 187.3 to 211.9 | 178.4 to 203.3 | 2 / 2 of 2 |
| icmp_echo | 4 | 8 | 163.5 to 244.7 | 165.9 to 226.8 | 4 / 4 of 4 |
| igmp_join | 2 | 8 | 225.7 to 228.0 | 215.3 to 220.3 | 2 / 2 of 2 |
| ipv4_udp_rx | 2 | 8 | 210.5 to 225.4 | 198.1 to 204.4 | 2 / 2 of 2 |
| ipv4_udp_tx | 4 | 8 | 204.4 to 271.4 | 216.1 to 265.5 | 4 / 4 of 4 |
| sg_dma | 6 | 4 | 320.3 to 333.9 | 298.0 to 338.3 | 6 / 6 of 6 |

Ranking check (brief 283's form, K26 points of blocks with two or more variants, 4 points; `records/ranking.json`; before = the rows' `before_clock_source` figures kept in `records/before/`):

- icmp_echo, BUF_BYTES 2048, clock 8 ns: order by Fmax lutram > bram before, lutram > bram now (unchanged); meeting the clock: lutram, bram before, lutram, bram now.
- icmp_echo, BUF_BYTES 16384, clock 8 ns: order by Fmax bram > lutram before, bram > lutram now (unchanged); meeting the clock: bram, lutram before, bram, lutram now.
- ipv4_udp_tx, MAX_PAYLOAD 1472, clock 8 ns: order by Fmax lutram > bram before, bram > lutram now (changed); meeting the clock: lutram, bram before, bram, lutram now.
- ipv4_udp_tx, MAX_PAYLOAD 8972, clock 8 ns: order by Fmax bram > lutram before, bram > lutram now (unchanged); meeting the clock: bram, lutram before, bram, lutram now.

The set of variants meeting the clock does not change at any point; the order by Fmax changes at 1 of 4 points (ipv4_udp_tx at MAX_PAYLOAD 1472 returns to block RAM first, the order it had before brief 283). The ip.yaml `status` text of the six blocks, their READMEs, `VERIFIED.md` and `verified.json` quote the new ranges; the 125 MHz verdicts on the Artix-7 are untouched.

## Records

- [PREREG.md](PREREG.md): rows, measures, comparison rules and the lookup rule, committed before any run.
- `records/rows.json`, `records/summary.json`: every row, old against new, from `score.py`; `records/ooc_boundary_lines.txt`: the boundary and refine lines of each run; `records/worst_setup/`: the worst setup report of each row; `records/lookup.json`, `records/ranking.json`, `records/before/`: the lookup and ranking check from `ranking.py`.
- [score.py](score.py), [ranking.py](ranking.py), [make_readme.py](make_readme.py). The rewritten char files: `ip_lib/<block>/char/xck26-sfvc784-2LV-c.json` (six blocks).
- Report: [reports/292_k26_remeasure_report.md](../../reports/292_k26_remeasure_report.md); documentation: [docs/ooc_clock_source.md](../../docs/ooc_clock_source.md), [docs/ip_variants.md](../../docs/ip_variants.md). Test: `flow/tests/test_283_ipchar_boundary.py` (every K26 row carries `before_clock_source`).

## Known gaps and limits

- One placement per row, one buffer site (`BUFGCE_X0Y24`, brief 289: other sites give up to 0.8 ns more insertion on one block); no perturbed-placement repeat, so a row's change carries a spread this brief did not measure.
- The boundary budget (a quarter of the period) is still an assumption (brief 274); the model is one global buffer, not the parent's clock tree.
- Why the larger losses (3 internal-path rows and the input-path rows beyond 10 %) are as large as they are was not isolated.
- Other UltraScale+ parts (xczu3eg and the like) have no clock source property; only the K26 was measured. The Artix-7 and Zynq-7000 rows were not re-run (they already carried a site).
- Estimates from single runs out of context; no board run. `fmax_clock_buffer_mhz` (the part's limit) is unchanged and never binds.

## Reproduce

Needs Vivado 2026.1 and a free heavy slot; about 90 minutes and under 5 GB per batch. Scoring and this README need only Python and the committed records.

```
source /opt/Xilinx/2026.1/Vivado/settings64.sh
for b in icmp_echo igmp_join ipv4_udp_rx arp_responder ipv4_udp_tx sg_dma; do python -m flow.ipchar $b --part xck26-sfvc784-2LV-c --build-dir build/ipchar292 --no-record; done
python results/292_k26_remeasure/score.py && python results/292_k26_remeasure/ranking.py && python results/292_k26_remeasure/make_readme.py
# to rewrite the char files from the runs (only on rows of a K26 file without clock_source; the earlier row goes to before_clock_source):
for b in icmp_echo igmp_join ipv4_udp_rx arp_responder ipv4_udp_tx sg_dma; do python -m flow.ipchar $b --part xck26-sfvc784-2LV-c --build-dir build/ipchar292 --parse-only; done
python flow/net/ipdoc.py && python -m flow.verified ip_lib/<block> ...
python -m pytest -q flow/tests/test_283_ipchar_boundary.py
```
