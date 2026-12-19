"""Brief 332, item 6: feed brief 327's five run folders through the customer ledger and the link check, offline (no agent run, no model call).

    python3 results/332_requirements_gate/replay.py

For each run folder in results/327_requirement_trace (the *_loose ones) it builds the ledger from the run's spec.md and its interview answers
(summary.json), then reports two things:

* ``literal``: the link check run on the run's real spec.yaml. 327's runs predate the ``from`` field, so no requirement names any ledger id and
  every requirement-kind entry is unlinked. This is true but says only that the field did not exist.
* ``proxy``: what the gate would have stopped on if the Clarifier had linked every ledger entry that its spec.yaml actually carries. A ledger entry counts
  as linked when brief 327's matcher found it at the spec stage (carried or changed there); it is unlinked when 327's matcher found it lost at the spec
  stage. This is the figure that shows whether the gate catches 327's losses. ``lost_after_spec`` lists entries that reached the spec but were lost or
  changed at the build stage: the link check cannot stop those, the gate's test and pass checks do, and they need the run's test results, which the kept
  records do not hold, so they are listed, not replayed.

The matcher is 327's (a string and item matcher). A "lost" entry may be a matcher miss; the judged column (results/332_requirements_gate/judged.json) says which.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import customer_ledger as CL  # noqa: E402

SRC = ROOT / "results" / "327_requirement_trace"


def replay_one(run: Path) -> dict:
    summ = json.loads((run / "summary.json").read_text())
    qs = ((summ.get("questions") or {}).get("questions")) or []
    req = (run / "design" / "spec.md").read_text(errors="replace")
    led = CL.build_ledger(req, qs)
    import yaml
    spec = yaml.safe_load((run / "design" / "spec.yaml").read_text()) or {}
    tr = json.loads((run / "trace.json").read_text())
    by_text = {a["text"]: a for a in tr["atoms"]}
    kinds = {}
    for e in led["entries"]:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
    reqs = [e for e in led["entries"] if e["kind"] == "requirement"]
    literal = [p for p in CL.link_problems(led, spec) if p.startswith("customer requirement")]
    unlinked, changed_spec, lost_after, unmatched = [], [], [], []
    for e in reqs:
        a = by_text.get(e["text"])
        if a is None:
            unmatched.append(e["id"])
            continue
        sp, bd = a["stages"]["spec"]["status"], a["stages"]["build"]["status"]
        if sp == "lost":
            unlinked.append(e["id"])
        else:
            if sp == "changed":
                changed_spec.append(e["id"])
            if bd in ("lost", "changed"):
                lost_after.append(e["id"])
    return {"ledger_entries": len(led["entries"]), "by_kind": kinds, "requirement_entries": len(reqs),
            "literal_unlinked": len(literal), "proxy_unlinked_ids": unlinked, "proxy_stopped": bool(unlinked),
            "changed_at_spec_ids": changed_spec, "lost_or_changed_after_spec_ids": lost_after,
            "requirement_entries_not_matched_to_a_327_statement": unmatched}


def main() -> int:
    out = {"note": __doc__.strip().split("\n\n")[0], "runs": {}}
    for run in sorted(SRC.glob("p*_loose")):
        out["runs"][run.name] = replay_one(run)
    r = out["runs"]
    out["totals"] = {"runs": len(r), "runs_the_link_check_would_stop_by_proxy": sum(v["proxy_stopped"] for v in r.values()),
                     "proxy_unlinked_ids": sum(len(v["proxy_unlinked_ids"]) for v in r.values()),
                     "lost_or_changed_after_spec_ids": sum(len(v["lost_or_changed_after_spec_ids"]) for v in r.values()),
                     "requirement_entries": sum(v["requirement_entries"] for v in r.values())}
    (Path(__file__).parent / "replay.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["totals"]))
    for k, v in r.items():
        print(k, v["ledger_entries"], v["by_kind"], "unlinked", v["proxy_unlinked_ids"], "after-spec", len(v["lost_or_changed_after_spec_ids"]), "unmatched", len(v["requirement_entries_not_matched_to_a_327_statement"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
