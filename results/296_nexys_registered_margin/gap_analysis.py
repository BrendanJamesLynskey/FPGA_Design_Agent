"""(oooooo) analysis only, no new run: why the adc_histogram (dist_ram) quoted clock did not close inside brief 293's harness.

    python3 results/296_nexys_registered_margin/gap_analysis.py       # writes records/adc_gap.json and records/adc_gap.md

Inputs, all committed: the library's char row (ip_lib/adc_histogram/char/xc7a100tcsg324-1.json, dist_ram SAMP_W 12 BIN_W 6 CNT_W 16), brief 293's builds
(records/builds.json, records/builds/<point>/timing_worst_setup.rpt). Per harness build: the effective period T - WNS (the period
the build would just meet), the worst path's data-path delay, clock-path skew and clock uncertainty, and the gap to the quoted period split into the clock-related
part (uncertainty plus the skew's magnitude, which an out-of-context run with the clock on a port does not show in the same way; the char flow's own figures are not
recorded in the row) and the rest (placement and routing of one run).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R293 = ROOT / "results/293_nexys_fmax_validation"


def main() -> int:
    char = json.loads((ROOT / "ip_lib/adc_histogram/char/xc7a100tcsg324-1.json").read_text())
    row = next(r for r in char["results"] if r["variant"] == "dist_ram" and r["params"] == {"SAMP_W": 12, "BIN_W": 6, "CNT_W": 16})
    quote_mhz, t_char = row["fmax_mhz"], char["clock_ns"]
    quote_ns = 1000.0 / quote_mhz
    builds = json.loads((R293 / "records/builds.json").read_text())
    out = {"char_row": {"clock_ns": t_char, "wns_ns": row["wns_ns"], "fmax_mhz": quote_mhz, "quoted_period_ns": round(quote_ns, 3), "worst_path_port": row["worst_path_port"],
                        "boundary": char["boundary"], "boundary_budget_ns": round(0.25 * t_char, 3), "before_boundary_fmax_mhz": row["before_boundary"]["fmax_mhz"],
                        "change_from_boundary_pct": round((row["fmax_mhz"] / row["before_boundary"]["fmax_mhz"] - 1) * 100, 2)},
           "builds": {}}
    for name, b in sorted(builds.items()):
        if "adcd" not in name:
            continue
        txt = (R293 / "records/builds" / name / "timing_worst_setup.rpt").read_text()
        g = lambda pat: float(re.search(pat, txt).group(1))  # noqa: E731
        t = g(r"Requirement:\s+(-?\d+\.\d+)ns")
        wns = b["test_clock"]["wns_ns"]
        teff = t - wns
        skew, unc = g(r"Clock Path Skew:\s+(-?\d+\.\d+)ns"), g(r"Clock Uncertainty:\s+(-?\d+\.\d+)ns")
        data = g(r"Data Path Delay:\s+(-?\d+\.\d+)ns")
        logic = float(re.search(r"logic (\d+\.\d+)ns", txt).group(1))
        clockside = unc + abs(skew)
        gap = teff - quote_ns
        out["builds"][name] = {"target_ns": t, "wns_ns": wns, "fmax_estimate_mhz": round(1000.0 / teff, 1), "against_quote_pct": round((1000.0 / teff / quote_mhz - 1) * 100, 1),
                               "effective_period_ns": round(teff, 3), "gap_to_quoted_period_ns": round(gap, 3), "data_path_ns": data, "data_path_logic_ns": logic,
                               "data_path_route_ns": round(data - logic, 3), "clock_path_skew_ns": skew, "clock_uncertainty_ns": unc, "clock_related_ns": round(clockside, 3),
                               "rest_ns": round(gap - clockside, 3),
                               "worst_path": re.search(r"Source:\s+(\S+)", txt).group(1).split("/")[-2] + " -> " + re.search(r"Destination:\s+(\S+)", txt).group(1).split("/")[-3]}
    rows = ["| Point | Target (ns) | WNS (ns) | Fmax estimate (MHz) | Against quote | Effective period (ns) | Gap to the quoted period (5.513 ns) | Clock uncertainty + skew | Rest (placement and routing) | Data path: logic + route (ns) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for n, v in out["builds"].items():
        rows.append(f"| {n.split('_')[-1]} | {v['target_ns']} | {v['wns_ns']} | {v['fmax_estimate_mhz']} | {v['against_quote_pct']} % | {v['effective_period_ns']} | {v['gap_to_quoted_period_ns']} | {v['clock_related_ns']} | {v['rest_ns']} | {v['data_path_logic_ns']} + {v['data_path_route_ns']} |")
    (HERE / "records/adc_gap.json").write_text(json.dumps(out, indent=1) + "\n")
    (HERE / "records/adc_gap.md").write_text("\n".join(rows) + "\n")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
