#!/usr/bin/env python3
"""Brief 440: the kept answers over kept runs, offline. ``python -m tools.answers_kept_replay <run folder> [<run folder> ...]``

For each run: the customer's answers on record (``oracle_calls.jsonl``; an answer counts when the customer ledger holds a statement of it, or the run has no
ledger) against the answers in the final ``spec.yaml``, before and after ``answers_kept.restore``; and the clarify gate's checks that read the specification
(shape, requirement quality, register map, customer links) on both, each changed line named. Only ``oracle_calls.jsonl``, ``spec.yaml``, ``spec.md`` and the
ledger are read. Nothing is written into a run and no model is called."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import yaml

from agent.graph import answers_kept
from agent.graph.interview import NOT_SPECIFIED, apply_register_answer, register_map_errors
from agent.graph.spec_schema import requirement_quality_errors, validate
from flow import customer_ledger


def record_of(run: Path, ledger: dict | None) -> list[dict]:
    """The answers the customer gave, in the order asked, one per question text (the latest), in the record's shape."""
    said = [e["text"] for e in (ledger or {}).get("entries", []) if str(e.get("source", "")).startswith("answer")]
    qs = []
    for line in (run / "oracle_calls.jsonl").read_text().splitlines():
        try:
            call = json.loads(line)
            text = json.loads(call["question"])["question"]
            reply = call["reply"] if isinstance(call["reply"], dict) else ast.literal_eval(call["reply"])
            answer = str(reply.get("answer") or "")
        except (ValueError, KeyError, SyntaxError, TypeError, AttributeError):
            continue
        if not answer or answer.strip().lower() == NOT_SPECIFIED or (ledger and not any(s in answer for s in said)):
            continue
        qs.append({"text": text, "answer": answer, "status": "answered", "by": "oracle"})
    return answers_kept.merge([], qs)


def checks(request: str, spec: dict, ledger: dict | None) -> list[str]:
    return [*validate(spec), *requirement_quality_errors(spec), *register_map_errors(request, spec), *customer_ledger.link_problems(ledger, spec)]


def replay_one(run: Path) -> dict | None:
    specs = [p for p in run.glob("*/spec.yaml")]
    if not specs or not (run / "oracle_calls.jsonl").is_file():
        return None
    design = specs[0].parent
    spec = yaml.safe_load(specs[0].read_text()) or {}
    request = (design / "spec.md").read_text(errors="replace") if (design / "spec.md").is_file() else ""
    ledger = customer_ledger.load_ledger(design)
    record = record_of(run, ledger)
    have = {(r.get("question"), r.get("answer")) for r in spec.get("resolved_questions") or [] if isinstance(r, dict)}
    new, back = answers_kept.restore(spec, record)
    have2 = {(r.get("question"), r.get("answer")) for r in new.get("resolved_questions") or [] if isinstance(r, dict)}
    b, a = checks(request, spec, ledger), checks(request, new, ledger)
    said = [e for e in (ledger or {}).get("entries", []) if str(e.get("source", "")).startswith("answer")]
    twice = len(said) - len({e["text"] for e in said})
    return {"run": run.name, "design": design.name, "on_record": len(record), "in_spec_before": sum((r["question"], r["answer"]) in have for r in record),
            "in_spec_after": sum((r["question"], r["answer"]) in have2 for r in record), "put_back": len(back),
            "ledger_statements_twice": twice, "checks_failing_before": len(b), "checks_failing_after": len(a),
            "checks_new": [x for x in a if x not in b], "checks_gone": [x for x in b if x not in a],
            "register_map_changes": apply_register_answer(new).get("registers") != new.get("registers"),
            "note_chars": len(answers_kept.text(request, record))}


def replay(runs: list[str]) -> list[dict]:
    rows = []
    for r in runs:
        try:
            row = replay_one(Path(r))
        except Exception as e:      # noqa: BLE001 - one unreadable run does not stop the table
            row = {"run": Path(r).name, "error": f"{type(e).__name__}: {e}"[:200]}
        if row:
            rows.append(row)
    return rows


def main(argv: list[str]) -> None:
    from agent.access import require_or_exit
    require_or_exit('tools/answers_kept_replay.py')
    print(json.dumps(replay(argv), indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
