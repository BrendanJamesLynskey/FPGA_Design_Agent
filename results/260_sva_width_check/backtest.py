#!/usr/bin/env python3
"""Brief 260 back-test: run the width rules of flow/sva_width.py over every committed SVA generation and record which properties they flag.

    python3 results/260_sva_width_check/backtest.py

The rules were written first (flow/sva_width.py, committed before the checker was wired into flow/sva_req.py), so this count is not tuned to them.
Corpus: the 12 evidence files of brief 218 (``as_run`` and ``post_hoc_replay`` for six pipeline runs on three pilot designs) and the recorded model
replies of the brief 227 freqmeter fixture. The port widths of each property are the RTL's, read as ``flow.sva_req.effective_spec`` reads them, from the
pilot design the 218 runs used (``pilots/209/<design>/<run>/design``). Writes ``backtest_rows.csv`` (one row per generation and property) and
``backtest_summary.md``."""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from flow import sva_req as S  # noqa: E402
from flow import sva_width as W  # noqa: E402

PILOT = {"p1_clkmeter": "run1", "p2_bram_rom": "run1", "p3_crc_engine": "run2"}
OK = ("proved", "bounded")


def widths_of(design: str) -> dict[str, int | None]:
    d = ROOT / "pilots" / "209" / design / PILOT[design] / "design"
    spec, _how = S.effective_spec(d, S.spec_of(d))
    return {p["name"]: p["width"] for p in S.ports_of(spec)}


def main() -> None:
    rows = []
    for f in sorted((ROOT / "results" / "218_coverage_sva" / "partA").glob("*/*_evidence.json")):
        design = f.name.rsplit("_", 2)[0]
        widths = widths_of(design)
        for rid, r in json.loads(f.read_text())["requirements"].items():
            p = r.get("property")
            if not p:
                continue
            probs, skips = [], []
            for e in (p["ante"], p["cons"]):
                a, b = W.width_check(e, widths)
                probs += a
                skips += b
            rows.append({"source": str(f.relative_to(ROOT)), "design": design, "id": rid, "status": r["status"], "ante": p["ante"], "cons": p["cons"],
                         "flagged": int(bool(probs)), "rules": "+".join(sorted({W.rule_of(x) for x in probs})), "problems": " | ".join(probs),
                         "skipped": " | ".join(dict.fromkeys(skips))})
    fx = json.loads((ROOT / "flow" / "tests" / "fixtures" / "readiness" / "freqmeter" / "replies.json").read_text())
    fxdir = ROOT / "flow" / "tests" / "fixtures" / "readiness" / "freqmeter"
    widths = {p["name"]: p["width"] for p in S.ports_of(S.spec_of(fxdir))}      # the fixture's own spec (its ports are not the pilots')
    for rid, rep in fx["replies"].items():
        try:
            g = json.loads(S._JSON.search(rep["generator"]).group(0))
        except (AttributeError, ValueError):
            continue
        if g.get("kind") == "none":
            continue
        ante, cons = str(g.get("ante", "1")), str(g.get("cons", ""))
        probs, skips = [], []
        for e in (ante, cons):
            a, b = W.width_check(e, widths)
            probs += a
            skips += b
        rows.append({"source": "flow/tests/fixtures/readiness/freqmeter/replies.json", "design": "freqmeter fixture", "id": rid, "status": "not recorded in the fixture",
                     "ante": ante, "cons": cons, "flagged": int(bool(probs)), "rules": "+".join(sorted({W.rule_of(x) for x in probs})), "problems": " | ".join(probs),
                     "skipped": " | ".join(dict.fromkeys(skips))})
    with (HERE / "backtest_rows.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    by_rule = Counter()
    for r in rows:
        for x in filter(None, r["rules"].split("+")):
            by_rule[x] += 1
    flagged = [r for r in rows if r["flagged"]]
    ok = [r for r in rows if r["status"] in OK]
    lines = ["# Back-test of the width rules (brief 260)", "",
             f"- generations read: {len(set(r['source'] for r in rows))} files; property records: {len(rows)} ({sum(1 for r in rows if r['source'].startswith('results/'))} in brief 218's evidence files, "
             f"{sum(1 for r in rows if not r['source'].startswith('results/'))} in the brief 227 fixture)",
             f"- properties flagged by any rule: {len(flagged)}",
             f"- flagged, by rule: select {by_rule['select']}, literal does not fit its size {by_rule['literal']}, bare port against a literal {by_rule['compare']}",
             f"- proved-OK records (status proved or bounded): {len(ok)}; flagged among them: {sum(1 for r in ok if r['flagged'])}",
             f"- records with at least one construct the rules skip: {sum(1 for r in rows if r['skipped'])}", ""]
    for r in flagged:
        lines.append(f"- FLAGGED {r['source']} {r['id']} ({r['status']}): `{r['ante']}` => `{r['cons']}`: {r['problems']}")
    (HERE / "backtest_summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
