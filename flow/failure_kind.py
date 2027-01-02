"""Brief 394: the kind of failure of a run, set by code from the run's own evidence (docs/failure_kind.md).

Kinds: ``our_flow`` (a check or a file of the flow itself was at fault), ``tool_infrastructure`` (no usable output: the harness, the tool server,
the machine or a vendor tool crashed or refused), ``missing_evidence`` (the tool ran and its output does not support the conclusion), ``design``
(a tool judged the design and failed it), ``agent_bench`` (the agent's own model or bench is short of what it must be), ``instructions`` (the
request's statements conflict), ``safe_stop`` (the run stopped on purpose to wait for a person), ``unknown`` (the evidence does not say). There
is no guessing: a line no rule reads is unknown.

A typed reason set where a stop happens (``{"kind", "message", "place", "details"}``, on a history row as ``reasons`` or as
``stop_detail["reason"]``) is read first, and then that visit's wording is not read at all. The line rules serve gates that set none.

The record holds rule ids and identifiers only, never a gate's wording (which can quote private prompt text). Pure functions, no model call.
``FDA_FAILURE_KIND=off`` leaves the field out of ``summary.json``.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Iterable, Mapping

SCHEMA = "fpga-design-agent/failure-kind/v1"
KINDS = ("our_flow", "tool_infrastructure", "missing_evidence", "design", "agent_bench", "instructions", "safe_stop", "unknown")
UNKNOWN = "unknown"

#: line rules, first match wins: (rule id, kind, pattern). Each has a planted case and a clean twin in agent/tests/test_394_failure_kind.py
_LINE_RULES: tuple[tuple[str, str, re.Pattern], ...] = tuple((r, k, re.compile(p)) for r, k, p in (
    # the flow's own constraint file: a command whose computed expression the tool rejected
    ("flow_xdc_command", "our_flow", r"EXC-XDC-(?:MSG|LINE) known_post\.xdc:\d+ .*\[expr "),
    # ... and its false path on ports that have no timing path (brief 379 E)
    ("flow_xdc_no_path", "our_flow", r"EXC-IGNORED known_post\.xdc:\d+ set_false_path -(?:from|to) \[get_ports .*Status=Non-exist"),
    ("tool_crash", "tool_infrastructure", r"Abnormal program termination|Segmentation fault|\bout of memory\b|\[Common 17-345\]"),
    ("no_usable_output", "tool_infrastructure", r"its gates record is unreadable|^no traceability record"),
    # the tool ran and what it gave does not settle the question: no result for a requirement, or a time limit that is not a mismatch
    ("inconclusive", "missing_evidence", r"did not pass \(pending\)|cross-check finished no seed within its \d+ s time limit"),
    ("model_contract", "agent_bench", r"^model contract: "),
    # brief 396: a bench in which no test can fail; a port or signal the request names that the elaborated design lacks. The omission check's
    # register and ``creates`` lines are about the specification at stage 0, which no kind here describes: they stay unknown
    ("bench_cannot_fail", "agent_bench", r"^bench cannot fail: "),
    ("omission", "design", r"^omission: \S+ names the (?:port|signal) \S+, which the elaborated design does not have"),
    ("bench_lacks_test", "agent_bench", r"^V\d \w+_test_ran: no passing test with "),
    ("tool_judged_design", "design", r"^post_(?:synth|route):(?:post_(?:synth|route)_)?(?:setup|hold|pulse_width|timing_met|bus_skew_met|drc_clean|cdc_no_critical|"
                                     r"cdc_structure_clean|async_inputs_synchronised|crossing_resets_paired|serial_reads_in_time|pins_driven_cleanly|clock_mux_clean|resets_clean|resources_in_range|methodology_no_critical|no_unconstrained_endpoints|io_timing_clean|power_junction_ok)\b"),
    ("resources", "design", r"^resources: "),
    ("report_gate", "design", r"^report gate RPT-"),
))
#: lines that restate or follow another line of the same visit: they never decide the kind on their own
_CONSEQUENCE = re.compile(r"^customer requirement .*did not pass \(fail\)|^V\d (?:failing_tests|assertions_bound_zero_failures)\b|^reviewer asked for changes$")
_BENCH_FAILING = re.compile(r"^V\d failing_tests\b|^simulate")


def line_kind(line: str, visit_lines: Iterable[str] = ()) -> tuple[str, str]:
    """(kind, rule id) of one failing line; ``visit_lines`` are all the lines of the same visit."""
    for rule, kind, rx in _LINE_RULES:
        if rx.search(line):
            if rule == "bench_lacks_test" and any(_BENCH_FAILING.match(x) for x in visit_lines):
                break                                   # tests are failing: the missing one may be one of them, the evidence does not say
            return kind, rule
    return UNKNOWN, "no_rule"


def code(line: str) -> str:
    """The identifiers of a failing line, without its wording."""
    head = re.match(r"(post_(?:synth|route):\w+|V\d \w+|customer requirement [\w, -]+? \([\w-]+\)|requirement [\w-]+|model contract|simulate|lint|resources|report gate [\w-]+)", line)
    bits = [head.group(1)] if head else []
    bits += re.findall(r"EXC-[A-Z-]+|known_post\.xdc:\d+", line)[:2]
    if not head and re.search(r"\(0x[0-9A-Fa-f]", line):
        bits.append("register-map " + ",".join(re.findall(r"0x[0-9A-Fa-f]+", line)[:6]))
    return " ".join(bits) or "other"


def visits_of_history(history: Iterable[Mapping[str, Any]]) -> list[dict]:
    """The failed, gated visits of a run state's ``history``."""
    return [{"stage": h.get("n"), "name": h.get("stage"), "visit": h.get("visit"), "fails": list(h.get("fails") or []),
             "reasons": list(h.get("reasons") or [])}
            for h in history if h.get("gated", True) and not h.get("passed", True)]


def visits_of_record(summary: Mapping[str, Any]) -> list[dict]:
    """The one failed visit a ``summary.json`` without the run's history holds (its ``stop_detail``). Truncated copies of a line are dropped."""
    d = summary.get("stop_detail") or {}
    lf = d.get("last_failed_gate") or {}
    lines: list[str] = []
    for x in sorted([*(lf.get("fails") or []), *(d.get("last_fails") or []), *([d["failing_line"]] if d.get("failing_line") else [])], key=len, reverse=True):
        if not any(y.startswith(x) for y in lines):
            lines.append(x)
    return [{"stage": lf.get("stage", d.get("failed_stage", d.get("stage"))), "visit": lf.get("visit"), "fails": lines}] if lines else []


#: stops that are not a failure of the run's own gates, read from the stop line: (prefix, kind, rule)
_STOPS = (("harness fault:", "tool_infrastructure", "harness_fault"), ("claude_code blocked", "tool_infrastructure", "arm_blocked"),
          ("permission denied", "safe_stop", "permission"), ("plan complete:", "safe_stop", "plan_only"),
          ("requirements:", "safe_stop", "requirements_wait"), ("board bring-up did not complete", "safe_stop", "bench_not_ready"))


def _record(kind: str | None, rule: str | None, also: Iterable[str], evidence: list[str], flow: list[str]) -> dict:
    return {"schema": SCHEMA, "kind": kind, "rule": rule, "also": sorted(set(also) - {kind}), "evidence": evidence[:6], "flow_faults": flow[:12],
            "unnamed_false_gates": []}


def unnamed_false_gates(gates_record: Mapping[str, Any] | None, lines: Iterable[str]) -> list[str]:
    """The gates that are false in a build's gates record (``build/base/gates.json``) and that none of ``lines`` names."""
    lines = list(lines)
    false = [g for g, ok in ((gates_record or {}).get("gates") or {}).items() if ok is False]
    return sorted(g for g in false if not any(g in x or ":" + re.sub(r"^(?:post_(?:synth|route|place)|rtl)_", "", g) in x for x in lines))


def of_run(summary: Mapping[str, Any], history: Iterable[Mapping[str, Any]] | None = None, visits: list[dict] | None = None,
           gates_record: Mapping[str, Any] | None = None) -> dict:
    """The ``failure`` block of a run. ``kind`` is None when the run did not fail (or has not ended); ``flow_faults`` lists faults of the flow seen on
    any visit, also in a run that passed. A visit may carry ``refuted``: lines a re-check showed the flow was wrong to report (hindsight only).
    ``unnamed_false_gates``: of a run that failed, the gates false in its last gates record that no line of the deciding (last failed) visit names."""
    if visits is None:
        visits = visits_of_history(history) if history is not None else visits_of_record(summary)
    out = _classify(summary, visits)
    if out["kind"] is not None and visits:
        last = (visits[-1].get("stage"), visits[-1].get("visit"))
        lines = [x for v in visits if (v.get("stage"), v.get("visit")) == last
                 for x in [*(v.get("fails") or []), *(str(t.get("place") or "") for t in v.get("reasons") or [])]]
        out["unnamed_false_gates"] = unnamed_false_gates(gates_record, lines)
    return out


def _classify(summary: Mapping[str, Any], visits: list[dict]) -> dict:
    seen: list[tuple[Any, Any, str, str, str]] = []      # stage, visit, line (or a typed reason's place), kind, rule
    for v in visits:
        typed = v.get("reasons") or []
        seen += [(v.get("stage"), v.get("visit"), str(t.get("place") or "?"), _typed_kind(t), "typed") for t in typed]
        for x in [] if typed else v.get("fails") or []:
            k, r = ("our_flow", "recheck_refuted") if x in (v.get("refuted") or ()) else line_kind(x, v.get("fails") or [])
            seen.append((v.get("stage"), v.get("visit"), x, k, r))

    def ev(rows) -> list[str]:
        return list(dict.fromkeys(f"{r}: stage {s} visit {n}: {x if r == 'typed' else code(x)}" for s, n, x, _, r in rows))
    flow = ev([row for row in seen if row[3] == "our_flow"])
    stop = str(summary.get("stop") or "")
    reason = (summary.get("stop_detail") or {}).get("reason")
    if reason:
        return _record(_typed_kind(reason), "typed", [], [f"typed: {reason.get('place') or '?'}"], flow)
    if (summary.get("harness_fault") or {}) and not stop.startswith("harness fault:"):
        stop = "harness fault:"
    for prefix, kind, rule in _STOPS:
        if stop.startswith(prefix):
            also = ["instructions"] if rule == "requirements_wait" and "conflicts with" in stop else []
            return _record(kind, rule, also, [rule], flow)
    gates = summary.get("gates_last") or {}
    ended = stop == "done" or stop.startswith("paused: awaiting the owner's approval")
    if not stop or stop.startswith("findings:") or (ended and all(gates.values())):
        return _record(None, None, [], [], flow)
    if ended:                                            # it reached its end with a gate not passing: only that stage's own failed visits say why
        bad = [g for g, ok in gates.items() if not ok]
        mine_only = {v.get("stage") for v in visits if v.get("name") in bad}
        seen = [row for row in seen if row[0] in mine_only]
        if not seen:
            return _record(UNKNOWN, "gate_not_passing_at_end", [], [f"gate_not_passing_at_end: {g}" for g in bad], flow)
    d = summary.get("stop_detail") or {}
    last = seen[-1][:2] if seen else (None, None)
    end = [row for row in seen if row[:2] == last]
    stages = {last[0], d.get("stage"), d.get("from_stage")} - {None}
    mine = [row for row in seen if row[0] in stages]      # every failed visit of the stage(s) the run stopped on: they used up its visits
    also = {k for *_, k, _ in [*end, *mine] if k != UNKNOWN}
    ours = [row for row in mine if row[3] == "our_flow"]
    decisive = [row for row in end if not _CONSEQUENCE.search(row[2])]
    if any(row[3] == UNKNOWN for row in decisive):
        also.add(UNKNOWN)
    if ours:
        return _record("our_flow", ours[-1][4], also, ev(ours), flow)
    kinds = {row[3] for row in decisive}
    if len(kinds) == 1 and UNKNOWN not in kinds:
        return _record(kinds.pop(), decisive[0][4], also, ev(decisive), flow)
    return _record(UNKNOWN, "no_rule" if len(kinds) <= 1 else "mixed", also, ev(decisive or end), flow)


def _typed_kind(reason: Mapping[str, Any]) -> str:
    return reason.get("kind") if reason.get("kind") in KINDS else UNKNOWN


def of_visit(fails: Iterable[str], reasons: Iterable[Mapping[str, Any]] = ()) -> dict:
    """The kind of one failed visit, for a caller that decides what the visit costs (the same block as :func:`of_run`)."""
    return of_run({"stop": "one failed visit"}, visits=[{"stage": None, "visit": None, "fails": list(fails), "reasons": list(reasons)}])


def attach(summary: dict, history: Iterable[Mapping[str, Any]], design: Path | None = None) -> dict:
    """``summary`` with its ``failure`` block, unless ``FDA_FAILURE_KIND=off``. Never raises: a record must not fail a run."""
    if os.environ.get("FDA_FAILURE_KIND", "on").strip().lower() == "off":
        return summary
    try:
        try:
            gates = json.loads((Path(design) / "build" / "base" / "gates.json").read_text()) if design else None
        except (OSError, ValueError):
            gates = None
        summary["failure"] = of_run(summary, history=list(history or []), gates_record=gates)
    except Exception as e:                                  # noqa: BLE001
        summary["failure"] = {**_record(UNKNOWN, "classifier_error", [], [type(e).__name__], [])}
    return summary
