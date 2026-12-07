# Brief 292: the 8 remaining K26 rows re-measured with the clock buffer modelled, and the lookup settled

Plain headline: **with the clock buffer modelled, 12 of the 20 Kria K26 characterisation rows lose more than 3 % of their estimated maximum frequency, 2 gain more than 3 % and 6 stay within 3 % (median change -4.35 %, range -15.5 % to +5.7 %); the 8 rows brief 289 had not re-measured behave the same way (6 lose more than 3 %, none gains more than 3 %, median -5.25 %).** The char files for all six K26 blocks now hold the new figures, the earlier ones stay in each row as `before_clock_source`, and the IP lookup reads the new figures. The 12 rows brief 289 measured were run again for their full records and reproduced brief 289's WNS, LUT, FF and insertion exactly on all 12 of 12. Brief 286's 10 registered-variant K26 rows (added after this brief's first runs) were re-measured the same way (amendment 1): its gain of the registered variant over the base on the K26 holds for icmp_echo `bram_reg` (+16.5 % and +6.1 % over the base, both buffer-modelled) and igmp_join `reg_in` at 4 groups (+13.2 %), is gone for icmp_echo `lutram_reg` at 16384 bytes (+10.0 % before, -1.6 % now), and its K26 losses vanish for ipv4_udp_rx `reg_cfg` (-5.5 % and -4.2 % before, +4.9 % and +2.5 % now) while arp_responder `reg_in` stays below its base. The change is a modelling choice acting through insertion (1.0 to 2.4 ns, median 1.78) and placement, one placement per row; the figures are estimates, not a board result.

## Setup

- Pre-registration: [PREREG.md](PREREG.md), committed and pushed before any run. Vivado 2026.1, one thread, place and route, `python -m flow.ipchar <block> --part xck26-sfvc784-2LV-c --build-dir build/ipchar292 --no-record`, each file's own clock (8 ns; sg_dma 4 ns), `HD.CLK_SRC BUFGCE_X0Y24` (brief 289), boundary delays a quarter of the period against a virtual clock carrying the measured insertion. Heavy slot 1, declared peak 5G, memory-capped scope 6G; the six batches took about 90 minutes.
- Rows: the 8 that brief 289 listed as not re-measured (icmp_echo 4, igmp_join 2, ipv4_udp_rx 2) and, for full records, the 12 it did measure (arp_responder 2, ipv4_udp_tx 4, sg_dma 6). No row was dropped or swapped; no job failed, so no re-run. After the first runs PR #418 (brief 286) merged, adding 10 registered-variant K26 rows measured without the buffer: [PREREG.md](PREREG.md) amendment 1 (committed and pushed before their runs) extended the rule to them, and they were run alone (`--only <variant>`, `build/ipchar292b`, heavy slot 1, peak 5G declared, about 40 minutes).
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

## Brief 286's registered variants on the K26, both sides buffer-modelled

Pre-registered comparison (amendment 1): each registered row against the base row of the same point, before (286's rows against the base rows' `before_clock_source`, neither buffer-modelled) and now (both with `BUFGCE_X0Y24`); a gain is claimed only above 3 % either way.

| Registered row | Fmax of the registered row, 286 / now (MHz) | Base row, before / now (MHz) | Registered over base, before (both without the buffer) | now (both with it) | Worst path of the registered row now | LUT 286 / now |
|---|---|---|---|---|---|---|
| arp_responder reg_in: CACHE_N 4 | 201.0 / 175.2 | 211.9 / 203.3 | -5.1 % | -13.8 % | input | 513 / 512 |
| arp_responder reg_in: CACHE_N 16 | 174.8 / 167.4 | 187.3 / 178.4 | -6.7 % | -6.2 % | input | 1123 / 1123 |
| icmp_echo bram_reg: BUF_BYTES 2048 | 277.2 / 245.9 | 236.2 / 211.0 | +17.4 % | +16.5 % | input | 395 / 395 |
| icmp_echo bram_reg: BUF_BYTES 16384 | 249.1 / 235.3 | 228.3 / 221.7 | +9.1 % | +6.1 % | input | 413 / 413 |
| icmp_echo lutram_reg: BUF_BYTES 2048 | 240.7 / 226.1 | 244.7 / 226.8 | -1.6 % | -0.3 % | none | 823 / 823 |
| icmp_echo lutram_reg: BUF_BYTES 16384 | 179.9 / 163.3 | 163.5 / 165.9 | +10.0 % | -1.6 % | none | 3861 / 3860 |
| igmp_join reg_in: N_GROUPS 4 | 246.1 / 249.3 | 228.0 / 220.3 | +7.9 % | +13.2 % | none | 1021 / 1022 |
| igmp_join reg_in: N_GROUPS 8 | 217.5 / 215.8 | 225.7 / 215.3 | -3.6 % | +0.2 % | none | 1502 / 1502 |
| ipv4_udp_rx reg_cfg: N_PORTS 4 | 213.1 / 214.4 | 225.4 / 204.4 | -5.5 % | +4.9 % | none | 447 / 447 |
| ipv4_udp_rx reg_cfg: N_PORTS 8 | 201.7 / 203.0 | 210.5 / 198.1 | -4.2 % | +2.5 % | input | 486 / 487 |

- Rows with the registered variant more than 3 % above the base: 4 of 10 before, 4 now; more than 3 % below: 5 before, 2 now. Per block: icmp_echo `bram_reg` holds (both points above 3 %, both before and now, a little smaller now); icmp_echo `lutram_reg` loses its gain (at 16384 bytes +10.0 % before, -1.6 % now, because the base row gained and the registered row lost: the registered row's own Fmax fell 9.2 %); igmp_join `reg_in` holds at 4 groups (+7.9 % to +13.2 %) and its 8-group loss (-3.6 %) is gone (+0.2 %, inside 3 %); ipv4_udp_rx `reg_cfg` goes from 4 to 5 % below the base to +4.9 % and +2.5 % (the registered row is within 1 % of its earlier figure, 0.6 %, while the base lost 9.3 % and 5.9 %); arp_responder `reg_in` stays below the base at both points (-5.1 % to -13.8 %, -6.7 % to -6.2 %).
- So 286's reading that registering does not help on the K26 changes: with both sides buffer-modelled it helps icmp_echo with a block RAM buffer and igmp_join at 4 groups, helps `reg_cfg` slightly, and still does not help arp_responder; most of the swing is the base rows' own fall (the registered rows move by -12.8 % to +1.3 % against their 286 figures). One placement per row; the variants' LUT counts differ from 286's by at most 1.
- The worst path of the registered rows now: input port for arp_responder (both), icmp_echo `bram_reg` (both) and ipv4_udp_rx `reg_cfg` at 8 ports; internal for the other five.

## Noise or effect

- Over the 20 rows: 12 lose more than 3 %, 2 gain more than 3 % (ipv4_udp_tx lutram 8972 and sg_dma DATA_W 128, DIR 0), 6 are within 3 % (not claimed as changes). Over the 8 new rows: 6 lose more than 3 %, 0 gain more than 3 %, 2 are within 3 % (icmp_echo bram 16384 and lutram 16384).
- Pre-registered expectation: rows whose old worst path starts at an input port lose slack. It held for 10 of the 13 input-started rows (6 of 7 among the new 8; the exception is icmp_echo lutram 16384, +1.5 %, inside 3 %). It was not a safe guide for the old register-to-register rows: of the 5 rows whose old worst path was internal, 2 stayed within 3 % and 3 lost 7.3 % to 10.8 % (icmp_echo lutram 2048 and sg_dma DATA_W 32, both directions); the new worst path of those rows starts at an input port in 2 of 3 cases. Why they lose was not isolated (not tested: the same placement with and without the property).
- Repeatability: the 12 rows run a second time reproduced brief 289 exactly (12 of 12 on WNS, LUT, FF and insertion), as brief 283's control showed for the K26 flow. A difference between old and new on a row is therefore the clock-source setting acting through insertion and placement; the two cannot be separated with one run per row. A gain cannot be the buffer model making a path faster: it is placement or optimiser spread.
- The worst-path kind changed on 8 of 20 rows (2 of the 8 new ones). 9 rows have a different LUT count against the old row (the 6 sg_dma rows, by 3 to 15 LUTs, and 3 of the new 8, by 1 to 2 LUTs); FF counts are equal on every row. Flagged, not discarded: the optimiser acts on timing and the timing changed.
- Insertion: 1.017 to 2.428 ns over the 20 rows (median 1.78); it follows where the placer puts the block relative to the one buffer site.

## What the IP lookup reads now

`agent ip` and `flow/ipvariants.py` read each row's own `wns_ns` and `fmax_mhz`, so for all 20 K26 rows they read the new, buffer-modelled figures; the Artix-7 and Zynq-7000 rows are untouched. Per block (K26 only; "meeting the clock" is WNS at or above zero at the file's clock):

| Block | Rows (base and registered) | Clock ns | Fmax the lookup read before (MHz) | reads now (MHz) | Rows meeting the clock before / now |
|---|---|---|---|---|---|
| arp_responder | 4 | 8 | 174.8 to 211.9 | 167.4 to 203.3 | 4 / 4 of 4 |
| icmp_echo | 8 | 8 | 163.5 to 277.2 | 163.3 to 245.9 | 8 / 8 of 8 |
| igmp_join | 4 | 8 | 217.5 to 246.1 | 215.3 to 249.3 | 4 / 4 of 4 |
| ipv4_udp_rx | 4 | 8 | 201.7 to 225.4 | 198.1 to 214.4 | 4 / 4 of 4 |
| ipv4_udp_tx | 4 | 8 | 204.4 to 271.4 | 216.1 to 265.5 | 4 / 4 of 4 |
| sg_dma | 6 | 4 | 320.3 to 333.9 | 298.0 to 338.3 | 6 / 6 of 6 |

Ranking check (brief 283's form, K26 points of blocks with two or more variants, 10 points, now with the registered variants in the choice; `records/ranking.json`; before = the rows' `before_clock_source` figures kept in `records/before/`):

- arp_responder, CACHE_N 4, HOLDOFF 1000, IMPL base, clock 8 ns: order by Fmax base > reg_in before, base > reg_in now (unchanged); meeting the clock: base, reg_in before, base, reg_in now.
- arp_responder, CACHE_N 16, HOLDOFF 1000, IMPL base, clock 8 ns: order by Fmax base > reg_in before, base > reg_in now (unchanged); meeting the clock: base, reg_in before, base, reg_in now.
- icmp_echo, BUF_BYTES 2048, clock 8 ns: order by Fmax bram_reg > lutram > lutram_reg > bram before, bram_reg > lutram > lutram_reg > bram now (unchanged); meeting the clock: bram_reg, lutram, lutram_reg, bram before, bram_reg, lutram, lutram_reg, bram now.
- icmp_echo, BUF_BYTES 16384, clock 8 ns: order by Fmax bram_reg > bram > lutram_reg > lutram before, bram_reg > bram > lutram > lutram_reg now (changed); meeting the clock: bram_reg, bram, lutram_reg, lutram before, bram_reg, bram, lutram, lutram_reg now.
- igmp_join, N_GROUPS 4, TICK_CLKS 12500000, UNSOL_TICKS 100, IMPL base, clock 8 ns: order by Fmax reg_in > base before, reg_in > base now (unchanged); meeting the clock: reg_in, base before, reg_in, base now.
- igmp_join, N_GROUPS 8, TICK_CLKS 12500000, UNSOL_TICKS 100, IMPL base, clock 8 ns: order by Fmax base > reg_in before, reg_in > base now (changed); meeting the clock: base, reg_in before, reg_in, base now.
- ipv4_udp_rx, N_PORTS 4, CHECK_UDP 1, ACCEPT_BCAST 1, ACCEPT_MCAST 1, IMPL base, clock 8 ns: order by Fmax base > reg_cfg before, reg_cfg > base now (changed); meeting the clock: base, reg_cfg before, reg_cfg, base now.
- ipv4_udp_rx, N_PORTS 8, CHECK_UDP 1, ACCEPT_BCAST 1, ACCEPT_MCAST 1, IMPL base, clock 8 ns: order by Fmax base > reg_cfg before, reg_cfg > base now (changed); meeting the clock: base, reg_cfg before, reg_cfg, base now.
- ipv4_udp_tx, MAX_PAYLOAD 1472, clock 8 ns: order by Fmax lutram > bram before, bram > lutram now (changed); meeting the clock: lutram, bram before, bram, lutram now.
- ipv4_udp_tx, MAX_PAYLOAD 8972, clock 8 ns: order by Fmax bram > lutram before, bram > lutram now (unchanged); meeting the clock: bram, lutram before, bram, lutram now.

The set of variants meeting the clock changes at 0 of 10 points (every variant still meets 8 ns); the order by Fmax changes at 5 of 10 points (icmp_echo at 16384 bytes, igmp_join at 8 groups, ipv4_udp_rx at both port counts, and ipv4_udp_tx at MAX_PAYLOAD 1472, where block RAM is first again, the order it had before brief 283). `python -m agent ip rank` reads these figures; test_286 still passes (no recommendation for arp_responder on the K26 at 5 ns). The ip.yaml `status` text of the six blocks, their READMEs, `VERIFIED.md` and `verified.json` quote the new ranges; the 125 MHz verdicts on the Artix-7 are untouched.

## Records

- [PREREG.md](PREREG.md): rows, measures, comparison rules and the lookup rule, committed before any run.
- `records/rows.json`, `records/summary.json`: every row, old against new, from `score.py`; `records/ooc_boundary_lines.txt`: the boundary and refine lines of each run; `records/worst_setup/`: the worst setup report of each row; `records/lookup.json`, `records/ranking.json`, `records/before/`: the lookup and ranking check from `ranking.py`; `records/registered.json`: the registered-against-base comparison.
- [score.py](score.py) (the 20 base rows, from `build/ipchar292`, which is not kept; its output is `records/rows.json`), [ranking.py](ranking.py), [registered.py](registered.py), [make_readme.py](make_readme.py). The rewritten char files: `ip_lib/<block>/char/xck26-sfvc784-2LV-c.json` (six blocks).
- Report: [reports/292_k26_remeasure_report.md](../../reports/292_k26_remeasure_report.md); documentation: [docs/ooc_clock_source.md](../../docs/ooc_clock_source.md), [docs/ip_variants.md](../../docs/ip_variants.md). Test: `flow/tests/test_283_ipchar_boundary.py` (every K26 row carries `before_clock_source`).

## Known gaps and limits

- One placement per row, one buffer site (`BUFGCE_X0Y24`, brief 289: other sites give up to 0.8 ns more insertion on one block); no perturbed-placement repeat, so a row's change carries a spread this brief did not measure.
- The boundary budget (a quarter of the period) is still an assumption (brief 274); the model is one global buffer, not the parent's clock tree.
- Why the larger losses (3 internal-path rows and the input-path rows beyond 10 %) are as large as they are was not isolated.
- Other UltraScale+ parts (xczu3eg and the like) have no clock source property; only the K26 was measured. The Artix-7 and Zynq-7000 rows were not re-run (they already carried a site).
- Estimates from single runs out of context; no board run. `fmax_clock_buffer_mhz` (the part's limit) is unchanged and never binds.

## Reproduce

(After merging main the 10 registered rows were run with `--only <variant> --build-dir build/ipchar292b`; `score.py` reads `build/ipchar292` and so reproduces `records/rows.json` only where that run folder exists, as before.)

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
