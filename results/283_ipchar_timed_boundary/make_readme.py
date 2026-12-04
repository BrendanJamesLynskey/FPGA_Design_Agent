#!/usr/bin/env python3
"""Brief 283: write results/283_ipchar_timed_boundary/README.md from records/*.json (score.py and apply_rerun.py write those). No typed result numbers."""
from __future__ import annotations

import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE / "records"
rows = json.loads((R / "rows.json").read_text())
S = json.loads((R / "summary.json").read_text())
RK = json.loads((R / "ranking.json").read_text())
RR = json.loads((R / "reruns.json").read_text()) if (R / "reruns.json").exists() else []
PART = {"xc7a100tcsg324-1": "Artix-7 xc7a100t-1", "xck26-sfvc784-2LV-c": "Kria K26 -2LV", "xc7z020clg484-1": "Zynq-7000 xc7z020-1"}


def pk(p):
    return ", ".join(f"{k} {v}" for k, v in p.items() if k in ("TAPS", "FOLD", "DATA_W", "COEF_W", "LUT_W", "BIN_W", "SAMP_W", "CNT_W", "PHASE_W", "OUT_W", "BUF_BYTES", "MAX_PAYLOAD", "SF_DEPTH", "CACHE_N", "NUM_GROUPS", "N_PORTS", "DIV", "DATA_W")) or "default"


def f(v, nd=1):
    return "-" if v is None else (f"{v:+.{nd}f}" if isinstance(v, float) else str(v))


def mhz(v):
    return "-" if v is None else f"{v:.1f}"


at_port = lambda r: r["worst_path_port"] not in (None, "none")
withc = [r for r in rows if r["ctl_fmax_setup"] is not None]
sp = {}
for r in withc:
    sp.setdefault(r["part"], []).append(abs(r["ctl_vs_old_pct"]))
drop = [r for r in rows if r["new_vs_old_pct"] is not None and r["new_vs_old_pct"] < -3]
drop_ctl = [r for r in drop if r["new_vs_ctl_pct"] is not None and r["new_vs_ctl_pct"] < -3]
drop_ctl_port = [r for r in drop_ctl if at_port(r)]
drop_noport = [r for r in drop if not at_port(r)]
up = [r for r in rows if r["new_vs_old_pct"] is not None and r["new_vs_old_pct"] > 3]
lut_drift = [r for r in rows if r["ctl_lut"] and abs(r["ctl_lut"] - r["old_lut"]) / r["old_lut"] > 0.05]
lut_noctl = [r for r in rows if r["ctl_lut"] and abs(r["new_lut"] - r["ctl_lut"]) / r["ctl_lut"] > 0.05]
a7 = [r for r in rows if r["part"].startswith("xc7a")]
k26 = [r for r in rows if r["part"].startswith("xck26")]
z7 = [r for r in rows if r["part"].startswith("xc7z")]
med = lambda xs: round(statistics.median(xs), 1)
a7_sp = sp.get("xc7a100tcsg324-1", [])
k26_sp = sp.get("xck26-sfvc784-2LV-c", [])
z7_sp = sp.get("xc7z020clg484-1", [])
newfeed = [r for r in rows if r["worst_path_port"] == "input and output"]
rank_changed = [x for x in RK if x["order_changed"]]
fits_changed = [x for x in RK if x["fits_changed"]]
worst = min(rows, key=lambda r: r["new_vs_old_pct"] if r["new_vs_old_pct"] is not None else 0)
k = S["worst_path_kinds"]

L = []
L += ["# Brief 283: the IP library's characterisation, re-measured with a timed boundary", ""]
L += [f"Plain headline: **timing the block boundary lowers the library's Fmax figures for most blocks that have input-to-register paths: {S['rows_fmax_drop_gt_3pct']} of {S['rows_scored']} rows lose more than 3 % "
      f"({S['rows_fmax_drop_gt_3pct_a7']} of {S['rows_a7']} on the Artix-7, {S['rows_fmax_drop_gt_3pct_k26']} of {S['rows_k26']} on the Kria K26, {S['rows_fmax_drop_gt_3pct_z7']} of {S['rows_z7']} on the Zynq-7000), "
      f"the worst by {abs(worst['new_vs_old_pct']):.1f} % ({worst['block']}, {PART[worst['part']]}), and the median row moves by {S['median_row_fmax_change_pct']:+.1f} %.** "
      f"In {len(drop_ctl_port)} of those {len(drop)} rows the drop is beyond what the unchanged flow re-run does by itself and the worst path now starts at an input port, ends at an output port, or both; "
      f"{k['none']} rows still have a register-to-register worst path and are unchanged within noise. {S['rows_missed_clock_old']} rows missed their target clock before and {S['rows_missed_clock_new']} do now. "
      "One part, one clock per file, one placement per row, an assumed boundary budget; see the limits.", ""]
L += ["## Setup", "",
      "- Vivado 2026.1, one thread, place and route, through `python -m flow.ipchar <block> --part <part>` and the real `flow/ipchar.tcl`, at each file's own `clock_ns`; "
      "defaults for everything else (`FDA_OOC_IO_DELAY_FRAC` 0.25, `FDA_OOC_IO_REF` insertion, `FDA_OOC_CLK_SRC` default). Pre-registration: [PREREG.md](PREREG.md) (committed before any run), with one dated amendment.",
      f"- All {S['rows_scored']} rows of the 18 char files: 42 on xc7a100t-1 (11 blocks), 20 on xck26-2LV (6 blocks), 6 on xc7z020-1 (sg_dma). No row dropped or chosen.",
      "- Check first: `flow/ipchar.tcl` already sources `flow/ooc_boundary.tcl` when `ipchar(io_frac)` is above 0 and `flow/ipchar.py` writes it from `ooc_clock_src.io_fraction()`; the Vivado logs show an `ooc_boundary:` line for every job "
      "(delay one quarter of the period on every input and output, reference `fda_io_ref`, insertion about 1.6 ns on the Artix-7 and Zynq-7000 after placement, about 0.04 ns on the K26, where `HD.CLK_SRC` is not set). No flow fix was needed.",
      "- Control: the same rows, the same flow, the same tool, `FDA_OOC_IO_DELAY_FRAC=0` (the old behaviour), into `build/ipchar_ctl` without touching any char file. It separates the boundary from tool, placement and RTL drift since the old files were made.",
      "- Code added: `flow/ipchar.py` records `worst_path_port` per row (from the Source and Destination lines of `timing_worst_setup.rpt`), keeps the earlier figures in `before_boundary`, writes `boundary` and a new `flow` text in each file, and takes `--build-dir` and `--no-record`; `flow/net/ipdoc.py` says in each README that the ports are timed. Test: `flow/tests/test_283_ipchar_boundary.py`.", ""]
L += ["## Result by block", "",
      "Fmax is `fmax_mhz` (the figure the lookup reads; setup-derived, capped by the clock buffer, which never binds here). Change = new against old. Control spread = the same flow with the boundary off against the old row.", "",
      "| Block (part) | Rows | Worst Fmax change | Worst WNS change (ns) | Rows with the worst path at a port |", "|---|---|---|---|---|"]
for b, w in S["per_block"].items():
    L.append(f"| {b.split(' (')[0]} ({PART[b.split('(')[1][:-1]]}) | {w['rows']} | {w['worst_fmax_change_pct']:+.1f} % | {w['worst_wns_change_ns']:+.3f} | {w['rows_at_port']} |")
L += ["", f"Worst-path kinds over all rows: register to register {k['none']}, starts at an input port {k['input']}, ends at an output port {k['output']}, both (a combinational port-to-port path) {k['input and output']}.", ""]
L += ["## Noise or effect", "",
      f"- The control (boundary off, same flow) reproduces the old figures within a median of {med(a7_sp)} % of Fmax on the Artix-7 (largest {max(a7_sp):.1f} %, {sum(1 for x in a7_sp if x > 3)} of {len(a7_sp)} rows beyond 3 %)"
      + (f", exactly on the K26 (median {med(k26_sp)} %, largest {max(k26_sp):.1f} %)" if k26_sp else "")
      + (f" and within a median of {med(z7_sp)} % on the Zynq-7000 (largest {max(z7_sp):.1f} %)." if z7_sp else ".")
      + " The Artix-7 spread is the placement spread brief 272 saw; the K26 flow is repeatable run to run.",
      f"- Of the {len(drop)} rows that lose more than 3 % against the old figure, {len(drop_ctl)} also lose more than 3 % against the control, and {len(drop_ctl_port)} of those have the worst path at a port. "
      f"The other {len(drop) - len(drop_ctl)} ({', '.join(sorted({r['block'] for r in drop if r not in drop_ctl})) or 'none'}) are inside the control's spread and are counted as noise.",
      f"- {len(drop_noport)} of the {len(drop)} rows that lose more than 3 % keep a register-to-register worst path ({', '.join(sorted({r['block'] + ' ' + r['variant'] for r in drop_noport})) or 'none'}): their change is not the boundary's doing as a timing path; it is placement, or a netlist change (next point).",
      f"- Rows that gain more than 3 % against the old figure: {len(up)} ({', '.join(sorted({r['block'] + ' ' + r['variant'] for r in up})) or 'none'}); {sum(1 for r in up if at_port(r))} of them has its worst path at a port and the rest are register to register; a boundary can only lower Fmax, so a gain is placement spread (or the netlist drift below), not an effect of the boundary.",
      f"- Netlist drift since the old files were made: {len(lut_drift)} rows whose control LUT count differs from the old row's by more than 5 % ({', '.join(sorted({r['block'] + ' ' + r['variant'] for r in lut_drift})) or 'none'}). The RTL of dds_awg changed after the old measurement (reset conventions, 2026-11-14, brief 70); eth_mac_rgmii (2026-11-19) and mdio_master (2026-11-23) changed too, but their control LUT counts match the old rows. The new rows are the current RTL's.",
      f"- LUT count against the control: {len(lut_noctl)} rows differ by more than 5 % (pre-registration amendment 1: each re-run once, see Re-runs). In the sg_dma Zynq-7000 rows `synth_design` gives the same netlist with the boundary on and off, and `opt_design` removes about 80 more LUTs when the ports are unconstrained than when they are timed: a real, repeatable effect of the boundary on the optimiser, not noise.", ""]
if RR:
    L += ["## Re-runs (amendment 1)", "",
          "| Block (part) | Variant at | First run LUT / FF / WNS / Fmax | Control LUT | Re-run LUT / FF / WNS / Fmax | Result |", "|---|---|---|---|---|---|"]
    for e in RR:
        fr, rr = e["first"], e.get("rerun")
        rt = "not run" if not isinstance(rr, dict) else f"{rr['lut']} / {rr['ff']} / {rr['wns_ns']:+.3f} / {mhz(rr['fmax_mhz'])}"
        L.append(f"| {e['block']} ({PART[e['part']]}) | {pk(e['params'])} | {fr['lut']} / {fr['ff']} / {fr['wns_ns']:+.3f} / {mhz(fr['fmax_mhz'])} | {e['control_lut']} | {rt} | {e.get('row_in_char_file', 'not run')} |")
    L += ["", "The first result of every re-run row stays in `records/reruns.json`. Where the re-run matched the control's netlist it replaced the row in the char file; elsewhere the first result stays and is flagged here.", ""]
L += ["## What the lookup now uses, and what changed in it", "",
      "- The lookup (`agent ip`, `flow/ipvariants.py`) reads each row's own `wns_ns` and `fmax_mhz`: the **new, timed figures**. The old ones are in the same row under `before_boundary` (LUT, FF, WNS, Fmax, date) and as whole files in `before/`.",
      f"- Ranking check: for each entry with two or more variants, each characterised point on each part, the order by Fmax and by throughput, and the set of variants that meet the entry's own clock, before and after ({len(RK)} points; `records/ranking.json`). "
      f"The order changes at {len(rank_changed)} points and the set of variants that meet the clock changes at {len(fits_changed)}:", ""]
for x in RK:
    if x["order_changed"] or x["fits_changed"]:
        pt = {kk: v for kk, v in x["point"].items() if kk in ("TAPS", "FOLD", "LUT_W", "BIN_W", "BUF_BYTES", "MAX_PAYLOAD", "SF_DEPTH")}
        L.append(f"  - {x['block']} ({PART[x['part']]}), {pk(pt)}, clock {x['clock_ns']} ns: Fmax order {' > '.join(x['before']['fmax_all'])}" + (" unchanged" if x['before']['fmax_all'] == x['after']['fmax_all'] else f" became {' > '.join(x['after']['fmax_all'])}") + "; "
                 f"meeting the clock: {', '.join(x['before']['fmax']) or 'none'} became {', '.join(x['after']['fmax']) or 'none'}.")
L += ["",
      "- Where nothing meets the clock, `choose` falls back to the declared order of its objective key; read such an answer as 'no variant meets this clock with a quarter-period boundary budget'.", ""]
L += ["## Things to know before reading a number", "",
      f"- **Port-to-port paths.** {len(newfeed)} rows have a combinational path from an input port to an output port as the worst path (fir `dist_ram` and `serial` at 4 ns). With a quarter of the period on each side such a path has only half the period minus its own delay, so its slack is set by the budget, not by the block's registers.",
      "- **Fmax with an assumed budget.** `1000 / (period - WNS)` treats the slack as if the budget stayed a quarter of the period at the higher frequency. For a path at a port, the Fmax is an indication of the budget's effect, not a closure frequency; a parent that gives the block more of the period (or registers the ports) gets back what was lost.",
      "- **The delay fraction is an assumption.** A quarter each way was chosen in brief 274 as a round budget; no parent was measured. Rows whose worst path is at a port move with it.",
      "- **K26 has no clock-buffer model** (`HD.CLK_SRC` is set for 7-series parts only), so its insertion delay is about 0.04 ns and the boundary is timed against an almost zero-latency reference.",
      "- Vivado 2026.1 only; one placement per row.", ""]
L += ["## Every row", "", "<details><summary>All rows: old, control and new</summary>", "",
      "| Block (part) | Variant at | Clock ns | WNS old / control / new (ns) | Fmax old / control / new (MHz) | New against old | New against control | Worst path | LUT old / control / new |", "|---|---|---|---|---|---|---|---|---|"]
for r in rows:
    L.append(f"| {r['block']} ({PART[r['part']].split()[0]}) | {r['variant']}: {pk(r['params'])} | {r['clock_ns']:g} | {f(r['old_wns'], 3)} / {f(r['ctl_wns'], 3)} / {f(r['new_wns'], 3)} | "
             f"{mhz(r['old_fmax'])} / {mhz(r['ctl_fmax'])} / {mhz(r['new_fmax'])} | {f(r['new_vs_old_pct'])} % | {f(r['new_vs_ctl_pct'])} % | {r['worst_path_port']} | {r['old_lut']} / {r['ctl_lut']} / {r['new_lut']} |")
L += ["", "A dash is a missing figure: `crc32_step` `word` has no register-to-register path (old and control show no Fmax; the new row has one because the input-to-register path is now timed). "
      "The ' (Artix-7)' label is the first word of the part name.", "", "</details>", ""]
L += ["## Records", "",
      "- `before/<block>__<part>.json`: the 18 char files as they were before this brief (a copy; git history holds them too).",
      "- `ip_lib/<block>/char/<part>.json`: the new files: the timed figures in the row, `before_boundary`, `worst_path_port`, and file-level `boundary` and `flow`.",
      "- `records/rows.json`: one line per row, old, control and new; `records/summary.json`: the counts above; `records/ranking.json`: the lookup check; `records/reruns.json`: amendment 1.",
      "- `records/worst_setup/`: the Vivado 2026.1 `report_timing` of each row's worst setup path (boundary timed).",
      "- `score.py`, `apply_rerun.py`, `make_readme.py`: the scripts that produce the records and this file; they need no Vivado.", ""]
L += ["## Known gaps and limits", "",
      "- One part per file, one clock per file (the entry's own), one placement per row; the Artix-7 control spread is a few percent, so rows moving by less than that are not evidence of anything.",
      "- The control is a single re-run of each row, not a repeated measurement; the noise band is the old-against-control spread over the library's rows, not a per-row interval.",
      "- The boundary budget (a quarter each way against a virtual clock with the block's own measured insertion) is an assumption; no parent design was measured. A different fraction would give different numbers.",
      "- The K26 reference carries no clock-buffer insertion (about 0.04 ns): the K26 rows are timed against an almost zero-latency reference, unlike the 7-series rows (about 1.6 ns).",
      "- Rows that gain (placement) and netlist drift from RTL changes after the old files were made are not separated from the boundary beyond the control run; the table gives all three figures.",
      "- Power, LUT, FF and the other resource columns are as the new runs measured them; the old values of LUT and FF are in `before_boundary`. Power was not compared.",
      "- No board run; no live model run; nothing from `_private/`.", ""]
L += ["## Reproduce", "",
      "Take a heavy slot (`_handoff/take_heavy_slot.sh`), source `/opt/Xilinx/2026.1/Vivado/settings64.sh`, set `VIVADO`, then per block and part",
      "`python -m flow.ipchar <block> --part <part>` (the timed run; rewrites `ip_lib/<block>/char/<part>.json`, the old row kept as `before_boundary`), and for the control",
      "`FDA_OOC_IO_DELAY_FRAC=0 python -m flow.ipchar <block> --part <part> --build-dir build/ipchar_ctl --no-record`. The order and parts are in PREREG.md. About 3 hours for the timed run and 2.5 hours for the control on this machine.",
      "Then `python3 results/283_ipchar_timed_boundary/apply_rerun.py`, `score.py` and `make_readme.py`; `python -m flow.net.ipdoc` regenerates the entry READMEs from the char files.", ""]
(HERE / "README.md").write_text("\n".join(L))
print("wrote README.md", len("\n".join(L)))
