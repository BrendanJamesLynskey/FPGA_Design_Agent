"""Summarise brief 299: per build, the tool's Fmax and the sweeps' first-failure frequencies; per variant, the placements counted (PREREG.md), the ranges, the
medians, the pre-registered decision and the Mann-Whitney U test (exact, two-sided, midranks); per placement, the matched pair.

    python3 results/299_regpair_more_placements/summarise.py

Reads records/builds.json (collect.py), the board results of the new builds in results/board_v2/<design>.json (flow/board_check.py), and for a reproduced build
of brief 297 (r1 to r3: both fingerprint hashes equal to 297's records) the board result of brief 297 (results/297_regpair_placement_spread/records/board). Copies the
board results used into records/board/ and writes records/summary.json and records/summary.md. Fmax estimate: 1000 / (T - WNS) of the build's test clock.
"""
from __future__ import annotations

import itertools
import json
import shutil
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import builds as points  # noqa: E402

R297 = ROOT / "results/297_regpair_placement_spread/records"
ORDER = list(points.PLACEMENTS)                     # r1, r2, r3, n1, n2, ...
NEED = 6


def mann_whitney(x: list[float], y: list[float]) -> dict:
    """U of y (the `reg_in` values) against x (`base`) with midranks for ties, and the exact two-sided p value over all assignments of the pooled
    midranks to the two groups: the share whose |U - n1 n2 / 2| is at least the observed one (PREREG.md)."""
    n1, n2 = len(x), len(y)
    pooled = sorted(x + y)
    rank = {v: statistics.mean([i + 1 for i, w in enumerate(pooled) if w == v]) for v in set(pooled)}
    r = [rank[v] for v in x + y]
    u_of = lambda idx: sum(r[i] for i in idx) - n2 * (n2 + 1) / 2          # noqa: E731  (U of the group whose indices are idx, size n2)
    obs = u_of(range(n1, n1 + n2))
    mid = n1 * n2 / 2
    total = hits = 0
    for c in itertools.combinations(range(n1 + n2), n2):
        total += 1
        if abs(u_of(c) - mid) >= abs(obs - mid) - 1e-9:
            hits += 1
    return {"n_base": n1, "n_reg": n2, "u_reg": obs, "u_max": n1 * n2, "assignments": total, "p_two_sided": round(hits / total, 4), "p_below_0_05": hits / total < 0.05}


def main() -> int:
    builds = json.loads((HERE / "records/builds.json").read_text())
    b297 = json.loads((R297 / "builds.json").read_text())
    (HERE / "records/board").mkdir(exist_ok=True)
    per: dict = {}
    for bid, (row, pl) in points.BUILDS.items():
        n = points.name(bid)
        if n not in builds:
            continue
        b = builds[n]
        repro = None
        if pl in points.REPRODUCED:
            o = b297[f"b297_pt_{row}_{points.REPRODUCED[pl]}"]
            repro = {"placement_after_place_equal": b["fingerprint_after_place"] == o["fingerprint_after_place"],
                     "placement_after_route_equal": b["fingerprint"]["placement_sha256"] == o["fingerprint"]["placement_sha256"],
                     "routing_equal": b["fingerprint"]["routing_sha256"] == o["fingerprint"]["routing_sha256"],
                     "wns_equal": b["test_clock"]["wns_ns"] == o["test_clock"]["wns_ns"]}
            repro["reproduced"] = repro["placement_after_place_equal"] and repro["placement_after_route_equal"] and repro["routing_equal"]
        if repro and repro["reproduced"]:                # a reproduced build of brief 297 counts with 297's board result for it (PREREG.md)
            src, origin = R297 / "board" / f"{n}.json", "brief 297 (reproduced)"
        else:
            src, origin = ROOT / "results/board_v2" / f"{n}.json", "this brief"
        if src.is_file():
            dst = HERE / "records/board" / src.name
            if src.resolve() != dst.resolve():
                shutil.copyfile(src, dst)
            board = json.loads(src.read_text())
        else:
            board, origin = {"results": []}, None
        t = 1000.0 / b["build_clock_mhz"]
        wns = b["test_clock"]["wns_ns"]
        fmax = 1000.0 / (t - wns)
        loads = []
        for run in board["results"]:
            sc = run.get("steps", {}).get("selfcheck", {})
            s = sc.get("summary", {})
            steps = sc.get("up", []) + sc.get("down", [])
            temps = [x["xadc_before"]["temp_c"] for x in steps if "xadc_before" in x]
            vint = [x["xadc_before"]["vccint_v"] for x in steps if "xadc_before" in x]
            up = s.get("up", {})
            fails = [x for x in sc.get("up", []) if x.get("nfail")]
            loads.append({"pass": run.get("pass"), "f_clean_mhz": up.get("f_clean_mhz"), "f_first_mhz": up.get("f_first_mhz"), "f_all_mhz": up.get("f_all_mhz"),
                          "up_stop": sc.get("up_stop"), "void_steps": up.get("void_steps"), "temp_c_min": min(temps) if temps else None, "temp_c_max": max(temps) if temps else None,
                          "vccint_v_min": min(vint) if vint else None, "vccint_v_max": max(vint) if vint else None,
                          "first_fail_groups_wrong": fails[0].get("groups_wrong_union") if fails else None})
        firsts = [x["f_first_mhz"] for x in loads if x["f_first_mhz"] is not None]
        alls = [x["f_all_mhz"] for x in loads if x["f_all_mhz"] is not None]
        med = lambda v: statistics.median(v) if v and len(v) == len(loads) else None   # noqa: E731
        f_first, f_all = med(firsts), med(alls)
        per[bid] = {"design": n, "row": row, "placement": pl, "place_directive": b["place_directive"], "timing_margin_ns": b["timing_margin_ns"],
                    "placement_sha256": b["fingerprint"]["placement_sha256"], "routing_sha256": b["fingerprint"]["routing_sha256"],
                    "wns_ns": wns, "fmax_tool_mhz": round(fmax, 1), "worst_path": b["worst_setup_path"]["source"] + " -> " + b["worst_setup_path"]["destination"],
                    "worst_levels": b["worst_setup_path"]["levels"], "gates_pass": b["gates_pass"],
                    "reproduction_of_297": repro, "board_origin": origin, "loads": loads,
                    "f_first_median_mhz": f_first, "f_all_median_mhz": f_all, "ratio_first": round(f_first / fmax, 3) if f_first else None,
                    "bitstream_sha256": b["bitstream_sha256"], "build_id": b["build_id"]}
    # the placements counted per variant (PREREG.md): in the order r1, r2, r3, n1, ..., a build counts when it has a valid board result, is not a duplicate of an
    # earlier counted build of the same variant (placement hash after routing), and, for r1 to r3, either reproduced 297's fingerprints or is swept itself
    counted: dict[str, list[str]] = {"igmp_base": [], "igmp_reg": []}
    notes: list[str] = []
    for pl in ORDER:
        for row in counted:
            bid = f"{row}_{pl}"
            r = per.get(bid)
            if r is None or len(counted[row]) >= NEED:
                continue
            if r["f_first_median_mhz"] is None:
                notes.append(f"{bid}: no board first failure (not swept or no valid sweep)")
                continue
            dup = next((c for c in counted[row] if per[c]["placement_sha256"] == r["placement_sha256"]), None)
            if dup:
                notes.append(f"{bid}: duplicate placement of {dup} (same placement hash after routing)")
                continue
            counted[row].append(bid)
    fb = {row: [per[b]["f_first_median_mhz"] for b in counted[row]] for row in counted}
    ft = {row: [per[b]["fmax_tool_mhz"] for b in counted[row]] for row in counted}
    fa = {row: [per[b]["f_all_median_mhz"] for b in counted[row] if per[b]["f_all_median_mhz"] is not None] for row in counted}
    rng = lambda v: {"n": len(v), "lowest": min(v), "highest": max(v), "spread_pct": round((max(v) / min(v) - 1) * 100, 1), "median": round(statistics.median(v), 3)} if v else None   # noqa: E731
    ranges = {row: {"board_first_mhz": rng(fb[row]), "board_all_mhz": rng(fa[row]), "tool_fmax_mhz": rng(ft[row])} for row in counted}
    def decide(key: str) -> str:
        b, r = ranges["igmp_base"][key], ranges["igmp_reg"][key]
        if not b or not r:
            return "not decided"
        return "seen beyond placement" if r["lowest"] > b["highest"] else "not separable"
    mb, mr = ranges["igmp_base"]["board_first_mhz"], ranges["igmp_reg"]["board_first_mhz"]
    tb, tr = ranges["igmp_base"]["tool_fmax_mhz"], ranges["igmp_reg"]["tool_fmax_mhz"]
    decision = {"board_first_failure": decide("board_first_mhz"), "tool_fmax": decide("tool_fmax_mhz"),
                "median_difference_mhz": round(mr["median"] - mb["median"], 3) if mb and mr else None,
                "median_ratio": round(mr["median"] / mb["median"], 3) if mb and mr else None,
                "tool_median_ratio": round(tr["median"] / tb["median"], 3) if tb and tr else None,
                "mann_whitney_board_first": mann_whitney(fb["igmp_base"], fb["igmp_reg"]) if mb and mr else None,
                "mann_whitney_tool_fmax": mann_whitney(ft["igmp_base"], ft["igmp_reg"]) if tb and tr else None,
                "counted": counted, "distinct_placements": {row: len({per[b]["placement_sha256"] for b in counted[row]}) for row in counted}, "notes": notes}
    pairs = {}
    for pl in ORDER:
        b, r = per.get(f"igmp_base_{pl}"), per.get(f"igmp_reg_{pl}")
        if b and r and b["f_first_median_mhz"] and r["f_first_median_mhz"]:
            pairs[pl] = {"place_directive": b["place_directive"], "timing_margin_ns": b["timing_margin_ns"], "tool_ratio": round(r["fmax_tool_mhz"] / b["fmax_tool_mhz"], 3),
                         "board_ratio_first": round(r["f_first_median_mhz"] / b["f_first_median_mhz"], 3)}
    (HERE / "records/summary.json").write_text(json.dumps({"builds": per, "ranges": ranges, "pairs": pairs, "decision": decision}, indent=1) + "\n")
    rows = ["| Build | Variant | Directive | Margin (ns) | Placement hash (12) | Routing hash (12) | WNS (ns) | Tool Fmax (MHz) | First failure per load (MHz) | Median (MHz) | Board result from |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for bid, r in per.items():
        rows.append(f"| {r['design']} | {r['row']} | {r['place_directive'] or 'none'} | {r['timing_margin_ns']:g} | `{r['placement_sha256'][:12]}` | `{r['routing_sha256'][:12]}` | {r['wns_ns']} | {r['fmax_tool_mhz']} | "
                    f"{', '.join(str(l['f_first_mhz']) for l in r['loads'])} | {r['f_first_median_mhz']} | {r['board_origin']} |")
    (HERE / "records/summary.md").write_text("\n".join(rows) + "\n")
    print("\n".join(rows))
    print(json.dumps({"ranges": ranges, "decision": decision, "pairs": pairs}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
