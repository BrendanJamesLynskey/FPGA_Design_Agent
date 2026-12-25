"""Reliability beside the pooled success rate (brief 394), from a round's run records.

A pooled rate counts runs. It does not say how often one request succeeds **every** time it is asked, or at all. For each design this gives, from
its repeats, ``passed all`` and ``passed at least one``; a design run once has neither, and is listed as such rather than given a figure.

Three counts go with every rate: the **runs**, the **faults** (failed runs whose [failure kind] is the flow's own fault or a tool or
infrastructure failure), and the **scored** runs, which are the runs less the faults. The published rate stays over all runs.

    python -m flow.reliability --round LABEL RECORDS_DIR FAILURE_KINDS_JSON [--round ...]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

FAULT_KINDS = ("our_flow", "tool_infrastructure")


def read_runs(records: Path, failures: Path | None = None) -> list[dict]:
    """One row per record folder: design, run, pilot or bench, whether it passed its own gates, and whether it failed by a fault."""
    kinds = {}
    if failures:
        kinds = {(r["design"], r["run"]): r["kind"] for r in json.loads(Path(failures).read_text())["rows"]}
    rows = []
    for f in sorted(Path(records).glob("*/run_record.json")):
        r = json.loads(f.read_text())
        passed = bool(r["primary_success"])
        rows.append({"design": r["design"], "run": r["run"], "set": r["kind"], "passed": passed,
                     "fault": None if passed else (kinds.get((r["design"], r["run"])) if kinds.get((r["design"], r["run"])) in FAULT_KINDS else None)})
    return rows


def per_design(rows: list[dict]) -> list[dict]:
    out = []
    for d in sorted({r["design"] for r in rows}):
        mine = [r for r in rows if r["design"] == d]
        k, n = sum(r["passed"] for r in mine), len(mine)
        out.append({"design": d, "set": mine[0]["set"], "passed": k, "runs": n,
                    "all": k == n if n > 1 else None, "at_least_one": k > 0 if n > 1 else None,
                    "faults": sum(r["fault"] is not None for r in mine)})
    return out


def figures(rows: list[dict]) -> dict:
    """Per set (pilot, bench): the three counts, the pooled rate over all runs, and the two reliability counts over the designs run more than once."""
    out = {}
    for name in sorted({r["set"] for r in rows}):
        mine = [r for r in rows if r["set"] == name]
        designs = per_design(mine)
        repeated = [d for d in designs if d["runs"] > 1]
        faults = sum(r["fault"] is not None for r in mine)
        out[name] = {"runs": len(mine), "faults": faults, "scored": len(mine) - faults, "passed": sum(r["passed"] for r in mine),
                     "designs": len(designs), "run_once": len(designs) - len(repeated), "repeated": len(repeated),
                     "repeats": sorted({d["runs"] for d in repeated}),
                     "passed_all": sum(d["all"] for d in repeated) if repeated else None,
                     "passed_at_least_one": sum(d["at_least_one"] for d in repeated) if repeated else None}
    return out


def table(rounds: list[tuple[str, list[dict]]]) -> str:
    lines = ["| Round | Set | Runs | Faults | Scored | Passed (of all runs) | Designs that passed every time | Designs that passed at least once |",
             "|---|---|---|---|---|---|---|---|"]
    for label, rows in rounds:
        for name, f in figures(rows).items():
            every = f"{f['passed_all']} of {f['repeated']}" if f["repeated"] else f"no figure: {f['run_once']} designs, one run each"
            once = f"{f['passed_at_least_one']} of {f['repeated']}" if f["repeated"] else "no figure"
            lines.append(f"| {label} | {name} | {f['runs']} | {f['faults']} | {f['scored']} | {f['passed']} of {f['runs']} | {every} | {once} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m flow.reliability", description=__doc__.splitlines()[0])
    ap.add_argument("--round", nargs=3, action="append", required=True, metavar=("LABEL", "RECORDS", "FAILURE_KINDS"))
    ap.add_argument("--json", help="also write the figures here")
    a = ap.parse_args(argv)
    rounds = [(label, read_runs(Path(rec), Path(fk))) for label, rec, fk in a.round]
    if a.json:
        Path(a.json).write_text(json.dumps({label: {"sets": figures(r), "designs": per_design(r)} for label, r in rounds}, indent=1) + "\n")
    print(table(rounds))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
