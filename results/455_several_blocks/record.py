#!/usr/bin/env python3
"""Reads one finished `--hier on` run folder and writes what a reader needs to follow it: the contracts, who holds which requirement, every gate visit with its block
results, every failure with the role it was sent to, and what each model call used and wrote. No model and no judgement: every field is copied from the run's files.

    python results/455_several_blocks/record.py <run folder> <design name> <out.json>"""
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import contracts  # noqa: E402
from flow.gate_replay import recorded_events  # noqa: E402


def lines(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []


def short(x, n=700):
    x = re.sub(r"/[^\s'\"]*?/runs/[^/\s]+/", "", " ".join(str(x).split()))          # a path inside the run folder, without the machine it ran on
    return x if len(x) <= n else x[:n] + " ..."


def main(run: Path, name: str) -> dict:
    d = run / name
    data = contracts.load(d)
    spec = yaml.safe_load((d / "spec.yaml").read_text()) if (d / "spec.yaml").is_file() else {}
    s = json.loads((run / "summary.json").read_text()) if (run / "summary.json").is_file() else {}
    ok = bool(data) and not contracts.check_contracts(data)
    calls = [{k: u.get(k) for k in ("stage", "visit", "role", "model", "repair", "turns", "tokens", "wall_s", "ended", "files_written", "files_changed", "refused")}
             for u in lines(run / "role_usage.jsonl")]
    for c in calls:                                     # one bench call is one block's; the Designer writes all blocks in one call
        if c["role"] == "blocktests":
            c["block"] = next((Path(f).name.removesuffix("_bench.py") for f in c["files_written"] or [] if f.endswith("_bench.py")), None)
    told = [{"stage": m.get("stage"), "visit": m.get("visit"), "role": m.get("role"), "text": [short(p.get("text", "")) for p in m.get("parts") or []]}
            for m in lines(run / "role_messages.jsonl")]
    entered = {(e.get("n"), e.get("visit")) for e in lines(run / "trace.jsonl") if e.get("event") == "stage_start"}
    visits = []
    for e in recorded_events(run):
        ev = e["evidence"]
        if (e["stage"], e["visit"]) not in entered:              # the visit limit refused this entry: no gate ran, the evidence is the last visit's
            continue
        b = ev.get("blocks") if e["stage"] == 2 else None
        visits.append({"stage": e["stage"], "visit": e["visit"], "passed": not e["fails"], "failed_gates": e["fail_gates"], "failures": [short(f) for f in e["fails"][:12]], "failures_in_all": len(e["fails"]),
                       "contract_errors": (ev.get("contracts") or {}).get("errors") if e["stage"] == 1 else None,
                       "blocks": {k: {"ok": v["ok"], "run_again": not v.get("cached"), "owner": v.get("owner"), "why": short(v.get("why") or "")} for k, v in b["blocks"].items()} if b else None,
                       "whole_simulated": bool(b and b["ok"]) and (ev.get("simulate") or {}).get("sim") != "none",
                       "whole_ok": (ev.get("simulate") or {}).get("ok") if e["stage"] == 2 else None,
                       "broken_interface_rules": [v["why"] for v in ev.get("contract_violations") or []] if e["stage"] == 2 else None})
    return {"design": name, "stop": s.get("stop"), "sim_only": s.get("sim_only"), "tokens": s.get("tokens"), "token_split": s.get("token_split"), "turns": s.get("turns"),
            "wall_s": s.get("wall_s"), "harness_fault": s.get("harness_fault"), "contract_accepted": ok,
            "blocks": [{k: b.get(k) for k in ("name", "module", "requirements")} for b in data.get("blocks") or []],
            "interfaces": [{k: f.get(k) for k in ("name", "from", "to", "handshake", "stall", "ordering", "errors", "signals")} for f in data.get("interfaces") or []],
            "requirements": {str(r.get("id")): r.get("text") for r in (spec or {}).get("requirements") or []},
            "whole_requirements": [str(x) for x in data.get("whole_requirements") or []],
            "requirement_map": contracts.requirement_map(data, spec) if ok else None, "visits": visits, "calls": calls, "told": told}


if __name__ == "__main__":
    out = main(Path(sys.argv[1]), sys.argv[2])
    Path(sys.argv[3]).write_text(json.dumps(out, indent=1) + "\n")
    print(out["stop"], len(out["visits"]), "gate visits,", len(out["calls"]), "calls")
