#!/usr/bin/env python3
"""Brief 292: write results/292_k26_remeasure/README.md from records/rows.json, summary.json, lookup.json and ranking.json (run score.py and ranking.py first)."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = json.loads((HERE / "records" / "rows.json").read_text())
S = json.loads((HERE / "records" / "summary.json").read_text())
L = json.loads((HERE / "records" / "lookup.json").read_text())
K = json.loads((HERE / "records" / "ranking.json").read_text())
A, N = S["all_20"], S["new_8"]
short = {"BUF_BYTES": "BUF_BYTES", "N_GROUPS": "N_GROUPS", "N_PORTS": "N_PORTS", "CACHE_N": "CACHE_N", "MAX_PAYLOAD": "MAX_PAYLOAD", "DATA_W": "DATA_W", "DIR": "DIR"}


def label(r):
    p = ", ".join(f"{short[k]} {v}" for k, v in r["params"].items() if k in short)
    return f"{r['block']} {r['variant']}: {p}"


def f(x, d=3):
    return f"{x:+.{d}f}"


def table(rows):
    out = ["| Row | Clock ns | Insertion (ns) | WNS old / new (ns) | Fmax old / new (MHz) | Fmax change | Worst path old / new | LUT old / new |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        o, n = r["old"], r["new"]
        out.append(f"| {label(r)} | {r['clock_ns']:g} | {r['insertion_ns']:.3f} | {f(o['wns_ns'])} / {f(n['wns_ns'])} | {o['fmax_mhz']} / {n['fmax_mhz']} | {r['dfmax_pct']:+.1f} % | "
                   f"{o['worst_path_port']} / {n['worst_path_port']} | {o['lut']} / {n['lut']} |")
    return "\n".join(out)


lk = ["| Block | Rows | Clock ns | Fmax the lookup read before (MHz) | reads now (MHz) | Rows meeting the clock before / now |", "|---|---|---|---|---|---|"]
for x in L:
    lk.append(f"| {x['block']} | {x['rows']} | {x['clock_ns']:g} | {x['fmax_before'][0]} to {x['fmax_before'][1]} | {x['fmax_after'][0]} to {x['fmax_after'][1]} | {x['meets_clock_before']} / {x['meets_clock_after']} of {x['rows']} |")
rk = []
for r in K:
    pt = ", ".join(f"{k} {v}" for k, v in r["point"].items() if k not in ("TTL", "CSUM", "RAM"))
    rk.append(f"- {r['block']}, {pt}, clock {r['clock_ns']:g} ns: order by Fmax {' > '.join(r['before']['fmax_all'])} before, {' > '.join(r['after']['fmax_all'])} now"
              f" ({'changed' if r['order_changed'] else 'unchanged'}); meeting the clock: {', '.join(r['before']['fmax'])} before, {', '.join(r['after']['fmax'])} now.")
rerun_ok = S["rerun_12"]["reproduce_289_exactly"]

txt = f"""# Brief 292: the 8 remaining K26 rows re-measured with the clock buffer modelled, and the lookup settled

Plain headline: **with the clock buffer modelled, 12 of the 20 Kria K26 characterisation rows lose more than 3 % of their estimated maximum frequency, 2 gain more than 3 % and 6 stay within 3 % (median change {A['dfmax_pct']['median']:+.2f} %, range {A['dfmax_pct']['min']:+.1f} % to {A['dfmax_pct']['max']:+.1f} %); the 8 rows brief 289 had not re-measured behave the same way (6 lose more than 3 %, none gains more than 3 %, median {N['dfmax_pct']['median']:+.2f} %).** The char files for all six K26 blocks now hold the new figures, the earlier ones stay in each row as `before_clock_source`, and the IP lookup reads the new figures. The 12 rows brief 289 measured were run again for their full records and reproduced brief 289's WNS, LUT, FF and insertion exactly on all {rerun_ok} of 12. The change is a modelling choice acting through insertion ({A['insertion_ns']['min']:.1f} to {A['insertion_ns']['max']:.1f} ns, median {A['insertion_ns']['median']:.2f}) and placement, one placement per row; the figures are estimates, not a board result.

## Setup

- Pre-registration: [PREREG.md](PREREG.md), committed and pushed before any run. Vivado 2026.1, one thread, place and route, `python -m flow.ipchar <block> --part xck26-sfvc784-2LV-c --build-dir build/ipchar292 --no-record`, each file's own clock (8 ns; sg_dma 4 ns), `HD.CLK_SRC BUFGCE_X0Y24` (brief 289), boundary delays a quarter of the period against a virtual clock carrying the measured insertion. Heavy slot 1, declared peak 5G, memory-capped scope 6G; the six batches took about 90 minutes.
- Rows: the 8 that brief 289 listed as not re-measured (icmp_echo 4, igmp_join 2, ipv4_udp_rx 2) and, for full records, the 12 it did measure (arp_responder 2, ipv4_udp_tx 4, sg_dma 6). No row was dropped or swapped; no job failed, so no re-run.
- The char files were then rewritten from these runs with `python -m flow.ipchar <block> --part xck26-sfvc784-2LV-c --build-dir build/ipchar292 --parse-only` (a deviation from PREREG.md, which named an apply script: the runner's own `--parse-only` does the same and needs no new code). `flow/ipchar.py` now writes `before_clock_source` (the earlier row's lut, ff, wns_ns, fmax_setup_mhz, fmax_mhz, fmax_bound, worst_path_port, date) on rows of a K26 file that has no `clock_source` field, and a `clock_source` field (site, family) and a sentence in `flow` for every file whose part has a site. Each row's `before_boundary` is unchanged.

## The 8 rows not measured before (old = committed row of brief 283, new = this run)

{table([r for r in R if not r['in_289']])}

## All 20 rows

{table(R)}

## Noise or effect

- Over the 20 rows: {A['rows_below_minus3']} lose more than 3 %, {A['rows_above_plus3']} gain more than 3 % (ipv4_udp_tx lutram 8972 and sg_dma DATA_W 128, DIR 0), {A['rows_within_3']} are within 3 % (not claimed as changes). Over the 8 new rows: {N['rows_below_minus3']} lose more than 3 %, {N['rows_above_plus3']} gain more than 3 %, {N['rows_within_3']} are within 3 % (icmp_echo bram 16384 and lutram 16384).
- Pre-registered expectation: rows whose old worst path starts at an input port lose slack. It held for {A['old_input_started_and_wns_lower']} of the {A['old_input_started']} input-started rows (6 of 7 among the new 8; the exception is icmp_echo lutram 16384, +1.5 %, inside 3 %). It was not a safe guide for the old register-to-register rows: of the {A['old_internal']} rows whose old worst path was internal, {A['old_internal_within_3']} stayed within 3 % and 3 lost 7.3 % to 10.8 % (icmp_echo lutram 2048 and sg_dma DATA_W 32, both directions); the new worst path of those rows starts at an input port in 2 of 3 cases. Why they lose was not isolated (not tested: the same placement with and without the property).
- Repeatability: the 12 rows run a second time reproduced brief 289 exactly ({rerun_ok} of 12 on WNS, LUT, FF and insertion), as brief 283's control showed for the K26 flow. A difference between old and new on a row is therefore the clock-source setting acting through insertion and placement; the two cannot be separated with one run per row. A gain cannot be the buffer model making a path faster: it is placement or optimiser spread.
- The worst-path kind changed on {A['worst_path_kind_changed']} of 20 rows ({N['worst_path_kind_changed']} of the 8 new ones). {A['rows_netlist_differs']} rows have a different LUT count against the old row (the 6 sg_dma rows, by 3 to 15 LUTs, and 3 of the new 8, by 1 to 2 LUTs); FF counts are equal on every row. Flagged, not discarded: the optimiser acts on timing and the timing changed.
- Insertion: {A['insertion_ns']['min']:.3f} to {A['insertion_ns']['max']:.3f} ns over the 20 rows (median {A['insertion_ns']['median']:.2f}); it follows where the placer puts the block relative to the one buffer site.

## What the IP lookup reads now

`agent ip` and `flow/ipvariants.py` read each row's own `wns_ns` and `fmax_mhz`, so for all 20 K26 rows they read the new, buffer-modelled figures; the Artix-7 and Zynq-7000 rows are untouched. Per block (K26 only; "meeting the clock" is WNS at or above zero at the file's clock):

{chr(10).join(lk)}

Ranking check (brief 283's form, K26 points of blocks with two or more variants, {len(K)} points; `records/ranking.json`; before = the rows' `before_clock_source` figures kept in `records/before/`):

{chr(10).join(rk)}

The set of variants meeting the clock does not change at any point; the order by Fmax changes at {sum(r['order_changed'] for r in K)} of {len(K)} points (ipv4_udp_tx at MAX_PAYLOAD 1472 returns to block RAM first, the order it had before brief 283). The ip.yaml `status` text of the six blocks, their READMEs, `VERIFIED.md` and `verified.json` quote the new ranges; the 125 MHz verdicts on the Artix-7 are untouched.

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
"""
(HERE / "README.md").write_text(txt)
