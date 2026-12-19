"""Brief 340, item 5: replay the stage-2 customer gate with the new deferral rule on the run folders that kept their design directory, offline (no agent run, no model
call, no Vivado). Read-only on every run folder: each design is copied to a scratch directory first.

    python3 results/340_gate_defer_sim_cap/replay.py

Per run: the problems the run's own ``build/trace/customer_gate.json`` listed (the moment the gate ran), the gate rebuilt from the kept design files with no stage
(nothing deferred: the old rule, apart from the status word), at stage 2 (the new rule) and at stage 9 (nothing deferred). The kept files are the run's end state, which
can differ from the moment the gate ran (338: the gate was written at 12:35 and the trace at 12:38), so ``recorded`` and ``no_stage`` can differ; the comparison that
isolates the rule is ``no_stage`` against ``stage_2``. Then 332's five-run replay is re-run and compared with its recorded file.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent.graph import run as gr  # noqa: E402
from flow import customer_ledger as CL  # noqa: E402

W = Path.home() / "Claude_sandbox" / "_worktrees"
RUNS = {
    "338_p6_r7": W / "338-rerun/runs/20261219-084830-01b4/p6_glitchfree_mux_r7",
    "333a_p1_clkmeter_r1": W / "333-attempt1-runs/20261219-103014-820f/p1_clkmeter_r1",
    "333a_p2_bram_rom_r1": W / "333-attempt1-runs/20261219-112843-76c0/p2_bram_rom_r1",
    "333a_p4_fir_dsp_r1": W / "333-attempt1-runs/20261219-114952-caef/p4_fir_dsp_r1",
}
for d in sorted((W / "333-rate" / "runs").glob("2026*/*_r[0-9]*")):         # the restart's records so far (read-only)
    if (d / "build").is_dir():
        RUNS[f"333b_{d.parent.name[-4:]}_{d.name}"] = d


def problems(d: Path, root: Path, stage) -> dict:
    r = gr.trace_record(d, root, stage)
    if "error" in r:                                                     # never read a stale trace.json as the replayed one
        raise RuntimeError(r["error"])
    g = CL.gate_for_design(d, stage)
    t = json.loads((d / "build" / "trace" / "trace.json").read_text())
    return {"ok": g["ok"], "problems": len(g["problems"]), "lines": g["problems"], "defer": t["defer"], "applies": g.get("applies")}


def replay_one(src: Path) -> dict:
    out: dict = {"folder": str(src)}
    rec = src / "build" / "trace" / "customer_gate.json"
    out["recorded"] = ({"ok": json.loads(rec.read_text())["ok"], "problems": len(json.loads(rec.read_text())["problems"])} if rec.is_file() else None)
    import re
    plan = src / "verif" / "testplan.yaml"
    m = re.search(r"^spec:\s*(\S+)", plan.read_text(), re.M) if plan.is_file() else None
    rel = Path(m.group(1)).parent if m and not Path(m.group(1)).is_absolute() else Path(src.name)   # the testplan names the spec relative to the repo root
    rel = rel if str(rel) != "." else Path(src.name)
    d = ROOT / rel                                                       # the testplan names its files relative to the repo root: the copy goes where it says
    assert not d.exists(), f"{d} exists: not overwritten"
    d.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, d, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    try:
        for key, stage in (("no_stage", None), ("stage_2", 2), ("stage_9", 9)):
            try:
                out[key] = problems(d, ROOT, stage)
            except Exception as e:                                       # noqa: BLE001
                out[key] = {"error": f"{type(e).__name__}: {e}"[:200]}
    finally:
        shutil.rmtree(d)                                                 # the copy this script made (runs/ in the worktree is never committed)
    a, b = out.get("no_stage", {}), out.get("stage_2", {})
    if "lines" in a and "lines" in b:
        out["changed_by_rule"] = sorted(set(a["lines"]) - set(b["lines"]))
        out["rule_changes_gate_result"] = a["ok"] != b["ok"]
    return out


if __name__ == "__main__":
    res = {"runs": {k: replay_one(v) for k, v in RUNS.items() if v.is_dir()}}
    res["runs_changed_by_rule"] = [k for k, v in res["runs"].items() if v.get("rule_changes_gate_result")]
    old = json.loads((ROOT / "results" / "332_requirements_gate" / "replay.json").read_text())
    p = subprocess.run([sys.executable, str(ROOT / "results" / "332_requirements_gate" / "replay.py")], capture_output=True, text=True, cwd=ROOT)
    new = json.loads((ROOT / "results" / "332_requirements_gate" / "replay.json").read_text())
    res["332_five_run_replay_unchanged"] = old == new
    subprocess.run(["git", "checkout", "--", "results/332_requirements_gate/replay.json"], cwd=ROOT)
    (Path(__file__).parent / "replay.json").write_text(json.dumps(res, indent=1) + "\n")
    for k, v in res["runs"].items():
        print(k, "recorded", v["recorded"], "| no_stage", v.get("no_stage", {}).get("problems"), "| stage_2", v.get("stage_2", {}).get("problems"),
              "| stage_9", v.get("stage_9", {}).get("problems"), "| gate result changed:", v.get("rule_changes_gate_result"))
    print("332 five-run replay unchanged:", res["332_five_run_replay_unchanged"])
