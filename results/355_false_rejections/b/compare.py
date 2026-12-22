"""Brief 355 B: compare the post-synthesis reports of the builds of the switch debouncer (before, after, and the two seeded negatives), and judge the exception reports of
runs that had passed. usage: compare.py <folder holding 355b_before, 355b_after, ...> <out.json> [<runs folder of passed runs, read only>]"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from flow import exceptions_check as EC                        # noqa: E402

runs, out = Path(sys.argv[1]), Path(sys.argv[2])


def body(f: Path) -> list[str]:
    """A report without its header table (date, host, command) and rules and with the run folder's name removed."""
    return [re.sub(r"355b_\w+?/", "<run>/", x.rstrip()) for x in f.read_text(errors="replace").splitlines() if not x.startswith(("| ", "Copyright")) and x.strip("- ")]


def build(v: str) -> dict:
    d = next((runs / f"355b_{v}").glob("*/build/base"))
    g = json.loads((d / "gates.json").read_text())
    s, t = g["stages"]["post_synth"], (d / "timing_summary_synth.rpt").read_text()
    log = (d / "vivado.log").read_text(errors="replace")
    ev = EC.evaluate(d, "synth")
    return {"post_synth_pass": s["pass"], "gates": s["gates"], "first_failed_stage": g.get("first_failed_stage"),
            "exception_failures": [{"rule": f["rule"], "position": f["position"], "status": (f.get("vivado") or {}).get("Status")} for f in ev["failures"]],
            "timing": {k: s["timing"].get(k) for k in ("wns_ns", "tns_total_endpoints", "whs_ns", "ths_total_endpoints")},
            "check_timing": {m.group(1): int(m.group(2)) for m in re.finditer(r"(?m)^\d+\. checking (\w+) \((\d+)\)", (d / "check_timing_synth.rpt").read_text())},
            "xpm_cdc_line": next((x[:60] + " ... " + x[-110:] for x in log.splitlines() if x.startswith("xpm_cdc: false path to")), None),
            "flow_false_from": next((x for x in (d / "inputs.tcl").read_text().splitlines() if x.startswith("set flow_false_from")), None),
            "_dir": d, "_timing": t}


vs = {v: build(v) for v in ("before", "after", "neg_ports", "neg_var") if (runs / f"355b_{v}").is_dir()}
res: dict = {"builds": {v: {k: x for k, x in b.items() if not k.startswith("_")} for v, b in vs.items()}, "before_against_after": {}}
for r in ("check_timing_synth.rpt", "cdc_synth.rpt", "cdc_paths_synth.rpt", "methodology_synth.rpt", "drc_synth.rpt", "exceptions_synth.rpt", "exceptions_ignored_synth.rpt",
          "utilization_synth.rpt", "clock_interaction_synth.rpt"):
    a, b = (body(vs[v]["_dir"] / r) for v in ("before", "after"))
    res["before_against_after"][r] = "identical" if a == b else {"lines_only_before": len([x for x in a if x not in b]), "lines_only_after": [x[:200] for x in b if x not in a][:12]}
if len(sys.argv) > 3:
    rows = []
    for f in sorted(Path(sys.argv[3]).glob("*/*/build/*/exceptions_ignored_*.rpt")):
        d, st = f.parent, f.stem.rsplit("_", 1)[1]
        if d.name.endswith(".prev") or not (d / "gates.json").is_file():
            continue
        g = json.loads((d / "gates.json").read_text()).get("gates") or {}
        rec = g.get("post_synth_exceptions_clean" if st == "synth" else "exceptions_clean", g.get(f"post_{st}_exceptions_clean"))
        if rec is None:
            continue
        # the files of a run resolve from its own checkout, which prepare.json names relative to
        xdc = [p for p in [d.parents[1] / "design.xdc"] if p.is_file()]
        try:
            now = EC.evaluate(d, st, xdc)["pass"]
        except (OSError, ValueError) as e:
            now = f"not judged: {type(e).__name__}"
        rows.append({"run": f"{d.parents[2].name}/{d.parents[1].name}", "variant": d.name, "stage": st, "recorded": rec, "now": now})
    res["kept_runs"] = {"reports": len(rows), "same_verdict": sum(r["recorded"] == r["now"] for r in rows), "different": [r for r in rows if r["recorded"] != r["now"]],
                        "designs": sorted({r["run"].split("/")[1] for r in rows if r["recorded"] is True})}
out.write_text(json.dumps(res, indent=1) + "\n")
print(json.dumps(res, indent=1)[:6000])
