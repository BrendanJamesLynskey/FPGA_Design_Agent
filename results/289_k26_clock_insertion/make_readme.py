#!/usr/bin/env python3
"""Brief 289: write README.md from records/rows.json and records/summary.json (run score.py first). No Vivado."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
rows = json.loads((HERE / "records" / "rows.json").read_text())
S = json.loads((HERE / "records" / "summary.json").read_text())


def p(d):
    return ", ".join(f"{k} {v}" for k, v in d.items())


def label(r):
    return {"arp_responder": "arp_responder", "ipv4_udp_tx": "ipv4_udp_tx", "sg_dma": "sg_dma"}[r["block"]] + " " + r["variant"] + ": " + p(
        {k: v for k, v in r["params"].items() if k in ("CACHE_N", "MAX_PAYLOAD", "DATA_W", "DIR")})


table = "\n".join(
    f"| {label(r)} | {r['clock_ns']:g} | {r['insertion_ns']:.3f} | {r['old']['wns_ns']:+.3f} / {r['new']['wns_ns']:+.3f} | {r['old']['fmax_mhz']} / {r['new']['fmax_mhz']} | "
    f"{r['dfmax_pct']:+.1f} % | {r['old']['worst_path_port']} / {r['new']['worst_path_port']} | {r['old']['lut']} / {r['new']['lut']} |" for r in rows)
ins = S["insertion_ns"]
d = S["dfmax_pct"]
text = f"""# Brief 289: K26 block-alone builds now model a global clock buffer

Plain headline: **the Kria K26 had no clock-buffer model in block-alone runs because the flow had no entry for it; it now sets `HD.CLK_SRC` to `BUFGCE_X0Y24`, and the insertion the boundary delays are referenced to moves from 0.04 ns to a placement-dependent {ins['min']:.1f} to {ins['max']:.1f} ns (median {ins['median']:.2f}), against 1.8 ns on the Artix-7.** On the {S['rows']} K26 rows re-measured (arp_responder, ipv4_udp_tx, sg_dma) Fmax changes by {d['min']:+.1f} % to {d['max']:+.1f} % (median {d['median']:+.1f} %): {S['rows_dfmax_below_minus3']} rows lose more than 3 %, {S['rows_dfmax_above_plus3']} gain more than 3 % (the clock source also changes placement; a boundary or buffer cannot make a path faster, so a gain is placement and optimiser spread), the worst-path kind changes on {S['worst_path_kind_changed']} rows. The Artix-7 flow is unchanged (the jobs file and two real rows reproduce). The library's committed K26 char files are not rewritten, so the lookup still reads brief 283's figures; the other 8 K26 rows have not been re-measured.

## Why (cause)

`flow/ooc_clock_src.py` held `SITES = {{"a7": ..., "z7": ...}}`; `site()` returned None for the K26 (`flow/fmax_cap.py` names its family `k26`, with no entry), so no `HD.CLK_SRC` was set, the clock port stayed an unbuffered net and `STARTPOINT_CLOCK_DELAY` read 0.043 ns. A site is accepted by the K26 tool: the part has 96 `BUFGCE` sites (X0Y0 to X0Y95, clock regions X1Y0 to X1Y3) and 32 `BUFGCTRL`; `BUFGCTRL_X0Y16` (the 7-series choice) is not a UltraScale+ fabric buffer site, so the fix names a `BUFGCE` site. The pre-registered diagnosis is in [PREREG.md](PREREG.md) with the Tcl in [diagnose.tcl](diagnose.tcl) and the numbers in `records/*.diag.txt` (block crc32_step, 4 ns, the real boundary delays):

| Part and setting | Insertion read by the flow (ns) |
|---|---|
| xc7a100t, `BUFGCTRL_X0Y16` (as before) | 1.817 |
| K26, no property (as before) | 0.043 |
| K26, `BUFGCE_X0Y24` (the fix) | 2.231 |
| K26, `BUFGCE_X0Y0` / `BUFGCE_X0Y48` / `BUFGCE_X0Y72` (tried, not used) | 2.507 / 2.735 / 3.012 |

The site was chosen on this one block before the re-measurement as the lowest of four tried, in the middle clock region; it is a model of one buffer, not the parent's real clock tree. The tool times the route from the buffer site to wherever the block is placed, so the insertion also depends on placement (below).

## The fix

- `flow/ooc_clock_src.py`: `SITES["k26"] = "BUFGCE_X0Y24"`. Both flows that take the site from it (`flow/ipchar.py`, `flow/arith_pareto.py`) pick it up; `FDA_OOC_CLK_SRC=none` still turns it off, and other UltraScale+ parts (zu2) keep no property.
- Test: `flow/tests/test_289_k26_clock_source.py` (site per family, jobs file carries `BUFGCE_X0Y24` for the K26 and `BUFGCTRL_X0Y16` for the Artix-7, switch-off works); `test_271_ooc_clock_src.py` has the K26 line.
- 7-series unchanged: the jobs file for xc7a100t is the same before and after except the build directory path; a real run of crc32_step on xc7a100t reproduces both committed rows exactly (word: 95 LUT, 33 FF, WNS -0.524 ns, 221.0 MHz; byte: 98, 92, +0.048 ns, 253.0 MHz; insertion 1.817 ns) (`records/a7_crc32_step_unchanged.txt`).

## Re-measured K26 rows (old against new)

Vivado 2026.1, one thread, place and route, through `python -m flow.ipchar <block> --part xck26-sfvc784-2LV-c --build-dir build/ipchar289 --no-record`; the committed char files were not rewritten. Old = the committed row (brief 283, no buffer model, insertion about 0.04 ns). Insertion = the value the boundary delays were referenced to after routing (`ooc_boundary_refine` in the log).

| Row | Clock ns | Insertion (ns) | WNS old / new (ns) | Fmax old / new (MHz) | Fmax change | Worst path old / new | LUT old / new |
|---|---|---|---|---|---|---|---|
{table}

## Noise or effect

- Insertion: {ins['min']:.3f} to {ins['max']:.3f} ns over the 12 rows (median {ins['median']:.3f}); the same site gave 2.231 ns on crc32_step, so the insertion follows where the placer puts a block relative to the buffer site. Brief 283's control showed this flow repeats exactly on the K26, so a difference between old and new on a row is the clock-source setting acting through insertion and placement; the two cannot be separated with one run per row.
- {S['rows_dfmax_below_minus3']} rows lose more than 3 % and {S['rows_dfmax_above_plus3']} gain more than 3 % (ipv4_udp_tx lutram 8972 and sg_dma DATA_W 128, DIR 0). Pre-registered expectation: lower WNS and Fmax on rows whose worst path starts at an input port. Observed: both arp_responder rows lower (-4.1 % and -4.8 %); the four ipv4_udp_tx rows, all input-started, went +1.5, -11.7, -15.5 and +5.7 %, so the expectation held for 4 of the 6 rows whose old worst path started at an input port (WNS lower), and not for the other two. A buffer model cannot make a path faster, so a gain is placement or optimiser spread; why the losses are as large as they are was not isolated (not tested: the same placement with and without the property).
- {S['rows_netlist_differs']} rows have a different LUT count against the old row (all six sg_dma rows, by 3 to 15 LUTs, 0.6 % to 2.9 %): the optimiser acts on timing, and the timing changed; flagged, not discarded. FF counts are equal on every row.
- Not enough to say the K26 and 7-series boundary figures are now comparable row by row: one placement per row, one buffer site, an assumed boundary budget. They are comparable in that both now have a modelled buffer whose insertion is of the same size (1.0 to 2.4 ns against about 1.8 ns).

## What the IP lookup reads

Unchanged: `agent ip` and `flow/ipvariants.py` read the committed char files, which still hold brief 283's K26 figures (no buffer model). These 12 rows have new figures only here. The lookup is not mixed row by row on purpose: the char files are pinned by the blocks' `verified.json` digests and the other 8 K26 rows would stay on the old model. A follow-up re-run of all 20 K26 rows (and the 6 Zynq-7000 and 42 Artix-7 rows need none) would replace them with a `before_clock_source` field in the 283 form.

## Records

- [PREREG.md](PREREG.md): the diagnosis, cause, fix and the rows to re-measure, committed before any re-measurement.
- `records/rows.json`, `records/summary.json`: every row, old against new, from `score.py`.
- `records/*.diag.txt`: the diagnosis runs; `records/a7_crc32_step_unchanged.txt`: the 7-series check; `records/ooc_boundary_lines.txt`: the boundary and refine lines of every K26 run; `records/worst_setup/`: the worst setup report of each of the 12 rows.
- [diagnose.tcl](diagnose.tcl), [score.py](score.py), [make_readme.py](make_readme.py).
- Report: [reports/289_k26_clock_insertion_report.md](../../reports/289_k26_clock_insertion_report.md); documentation: [docs/ooc_clock_source.md](../../docs/ooc_clock_source.md).

## Known gaps and limits

- 8 K26 rows not re-measured: icmp_echo (4 rows), igmp_join (2), ipv4_udp_rx (2). A follow-up run (about 40 minutes) can do them.
- One placement per row; the insertion and the Fmax move with placement, so a row's change carries a spread this brief did not measure (no repeat with a perturbed placement).
- One buffer site (`BUFGCE_X0Y24`), chosen on one block among four sites tried; other sites give up to 0.8 ns more insertion on that block. The model is one global buffer, not clock-region placement or the parent's clock tree.
- The boundary budget (a quarter of the period) is still an assumption (brief 274).
- Other UltraScale+ parts (xczu3eg and the like) still have no clock source property; the site was only tried on the K26.
- No board run; the char files and the IP lookup are unchanged.

## Reproduce

Needs Vivado 2026.1 on a machine with the heavy slot free and about 3 GB of memory per run; the three blocks take about 8, 15 and 30 minutes, the single-block diagnosis about 6 minutes. The scoring and the README need only Python and the committed records.

```
source /opt/Xilinx/2026.1/Vivado/settings64.sh
# diagnosis (one block, one part, one site; the last argument is place or route)
vivado -mode batch -source results/289_k26_clock_insertion/diagnose.tcl -tclargs xck26-sfvc784-2LV-c BUFGCE_X0Y24 build/diag289/k26 route
# re-measurement of the three blocks, then the comparison and this README
for b in arp_responder ipv4_udp_tx sg_dma; do python -m flow.ipchar $b --part xck26-sfvc784-2LV-c --build-dir build/ipchar289 --no-record; done
python results/289_k26_clock_insertion/score.py && python results/289_k26_clock_insertion/make_readme.py
python -m pytest -q flow/tests/test_289_k26_clock_source.py flow/tests/test_271_ooc_clock_src.py
```
"""
(HERE / "README.md").write_text(text)
print("wrote", HERE / "README.md")
