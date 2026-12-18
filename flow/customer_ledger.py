"""Brief 332: the customer ledger, the link from spec.yaml to it, and the gate that no customer requirement is dropped unseen.

The gates elsewhere check a design against the spec the agent wrote. This module keeps what the customer said and checks the spec
against it:

* ``build_ledger`` / ``write_ledger``: every statement the customer made (the request, and each answer the customer gave to an
  interview question) gets an id ``CUST-nn``, its text, its source (``request`` or ``answer <question id>``) and its kind:
  ``requirement``, ``context`` (a fact about the board or the situation, kept but never counted as lost) or ``question``. The ids
  are stable: the request statements come first, in order; answers are appended in question order, so a ledger written from the
  request alone and the same ledger later extended with answers agree on every id both have. The statements are split by the
  splitter of brief 327 (``tools.requirement_trace.trace.split_atoms``); there is no second splitter.
* ``link_problems``: a ``spec.yaml`` requirement may carry ``from: [CUST-nn, ...]``. Every ``requirement``-kind ledger entry must be
  named by one, or be listed in ``declined_customer_requirements: [{id, reason}]`` with a reason. A ``from`` that names an id the
  ledger does not have is a problem too (a typo).
* ``gate``: the stage-exit gate (stages 2 and 9). It fails when a requirement-kind entry is neither linked nor declined; when a spec
  requirement has no test, proof or analysis (a requirement whose proof is only ``hardware`` is listed for the owner, not failed);
  or when a method linked to a customer requirement did not pass. A method whose evidence a later stage makes (the trace's ``defer``
  list) is not a failure before that stage. It does not apply (``applies: False``, passes) when no ledger exists, as with a given
  specification and no interview.

Every message names the ids, so the role that owns them can fix them: ``customer requirement CUST-nn has no spec requirement ...``
goes back to the spec (stage 0); the other two lines are the stage's own repair.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "fpga-design-agent/customer-ledger/v1"
LEDGER = Path("build") / "trace" / "customer_ledger.json"
MIN_REASON = 10

#: a sentence that states a fact about the board or the situation, or is the oracle's own commentary, not behaviour the design must show
_CONTEXT = re.compile(
    r"(?ix)^\s*(?:"
    r"there\s+(?:is|are)\s+(?:no|only|not)\b"
    r"|no\s+\w+(?:\s+\w+){0,3}\s+(?:is|are)\s+(?:fitted|present|available|connected|used)\b"
    r"|(?:this|the)\s+(?:board|design|device|part|kit|card)\s+(?:is|has|uses|provides|carries|runs)\b"
    r"|the\s+(?:clock|oscillator|crystal)\s+(?:is|runs)\b"
    r"|(?:note|background|context|fyi)\b"
    r")"
    r"|(?:the\s+)?(?:spec(?:ification)?|request)\s+(?:does\s+not|doesn't|says\s+nothing|gives\s+no)\b"
    r"|\bnot\s+(?:specified|stated|defined)\b|\bno\s+(?:preference|requirement)\b"
)


def _split(text: str) -> list[str]:
    from tools.requirement_trace import trace as T
    return [a for a in T.split_atoms(text) if a]


def classify_statement(text: str) -> str:
    """``question``, ``context`` or ``requirement`` (deterministic: a trailing ``?``; the context cues above; a sentence with no named item and no
    requirement verb is context)."""
    t = text.strip()
    if t.endswith("?"):
        return "question"
    if _CONTEXT.search(t):
        return "context"
    from tools.requirement_trace import trace as T
    return "requirement" if T._checkable(t) else "context"


def build_ledger(request: str, answers: list[dict] | None = None) -> dict[str, Any]:
    """The ledger of ``request`` (the text of spec.md) plus the answers the customer gave: interview questions with status ``answered`` and
    ``by`` oracle or human. A defaulted question is the agent's own default, not something the customer said."""
    entries: list[dict[str, str]] = []

    def add(text: str, source: str) -> None:
        entries.append({"id": f"CUST-{len(entries) + 1:02d}", "text": text, "source": source, "kind": classify_statement(text)})

    for a in _split(request):
        add(a, "request")
    for q in answers or []:
        if q.get("status") == "answered" and q.get("by") in ("oracle", "human") and q.get("answer"):
            for a in _split(str(q["answer"])) or [str(q["answer"]).strip()]:
                add(a, f"answer {q.get('id', '?')}")
    return {"schema": SCHEMA, "entries": entries}


def write_ledger(design: Path, request: str, answers: list[dict] | None = None) -> Path:
    p = Path(design) / LEDGER
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(build_ledger(request, answers), indent=1) + "\n")
    return p


def extend_ledger(design: Path, answers: list[dict] | None) -> Path:
    """The ledger on disk with the customer's answers (re)appended. The request entries already on disk keep their ids and text even if spec.md has
    changed since (a change request, a data-files note); with no ledger on disk yet, it is built from spec.md. The answers are rebuilt each time, so a
    later interview round adds its answers and nothing is counted twice."""
    design = Path(design)
    cur = load_ledger(design)
    if not cur:
        sm = design / "spec.md"
        return write_ledger(design, sm.read_text(errors="replace") if sm.is_file() else "", answers)
    keep = [e for e in cur["entries"] if e["source"] == "request"]
    entries = list(keep)
    for e in build_ledger("", answers)["entries"]:
        entries.append({**e, "id": f"CUST-{len(entries) + 1:02d}"})
    p = design / LEDGER
    p.write_text(json.dumps({"schema": SCHEMA, "entries": entries}, indent=1) + "\n")
    return p


def load_ledger(design: Path) -> dict[str, Any] | None:
    try:
        return json.loads((Path(design) / LEDGER).read_text())
    except (OSError, ValueError):
        return None


def _reqs(spec: dict) -> list[dict]:
    return [r for r in (spec.get("requirements") or []) if isinstance(r, dict) and r.get("id")]


def _froms(r: dict) -> list[str]:
    f = r.get("from")
    if f is None:
        return []
    return [str(x) for x in (f if isinstance(f, list) else [f])]


def _declined(spec: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for d in spec.get("declined_customer_requirements") or []:
        if isinstance(d, dict) and d.get("id"):
            out[str(d["id"])] = str(d.get("reason") or "").strip()
    return out


def link_problems(ledger: dict | None, spec: dict) -> list[str]:
    """The ledger entries the spec does not account for, and the ids it names that do not exist. One line each."""
    if not ledger:
        return []
    ids = {e["id"] for e in ledger["entries"]}
    named: set[str] = set()
    probs: list[str] = []
    for r in _reqs(spec):
        for c in _froms(r):
            if c in ids:
                named.add(c)
            else:
                probs.append(f"spec requirement {r['id']} names {c} in 'from', which is not in the customer ledger")
    declined = _declined(spec)
    for e in ledger["entries"]:
        if e["kind"] != "requirement" or e["id"] in named:
            continue
        if e["id"] in declined:
            if len(declined[e["id"]]) < MIN_REASON:
                probs.append(f"customer requirement {e['id']} is declined without a reason (declined_customer_requirements needs a reason of at least a sentence)")
            continue
        probs.append(f"customer requirement {e['id']} has no spec requirement and is not declined: \"{e['text'][:140]}\" "
                     "(add a requirement with from: [" + e["id"] + "], or list it in declined_customer_requirements with a reason)")
    return probs


def gate(ledger: dict | None, spec: dict, trace: dict | None) -> dict[str, Any]:
    """The stage-exit gate. ``trace`` is the traceability matrix (``flow.traceability.build``); without one only the link check runs."""
    if not ledger:
        return {"ok": True, "applies": False, "problems": [], "hardware": [], "note": "no customer ledger (a given specification, or no request)"}
    probs = link_problems(ledger, spec)
    hardware: list[str] = []
    linked = {r["id"]: _froms(r) for r in _reqs(spec)}
    if trace is None:
        note = "no traceability record: the test and pass checks did not run"
    else:
        note = ""
        defer = set(trace.get("defer") or [])
        for row in trace.get("requirements") or []:
            rid, ms = row["id"], row.get("methods") or []
            hw_only = bool(ms) and all(m["method"] == "hardware" for m in ms)
            if hw_only:
                hardware.append(rid)
                continue
            if not ms:
                probs.append(f"customer requirement {rid} has no test, proof or analysis (it lists no proof method)")
                continue
            for m in ms:
                if m["method"] == "hardware":
                    continue
                if m["status"] == "missing":
                    probs.append(f"customer requirement {rid} has no test, proof or analysis for {m['method']}")
                elif linked.get(rid) and m["status"] in ("fail", "pending") and not (m["status"] == "pending" and m["method"] in defer):
                    probs.append(f"customer requirement {', '.join(linked[rid])} ({rid}): {m['method']} did not pass ({m['status']})")
    return {"ok": not probs, "applies": True, "problems": probs, "hardware": hardware, "note": note}


def gate_for_design(design: Path) -> dict[str, Any]:
    """``gate`` on the files of a design: the ledger, spec.yaml and ``build/trace/trace.json``. Never raises."""
    design = Path(design)
    try:
        import yaml
        spec = yaml.safe_load((design / "spec.yaml").read_text()) or {}
    except Exception as e:                                         # noqa: BLE001 (a gate record must never stop the run)
        return {"ok": True, "applies": False, "problems": [], "hardware": [], "note": f"spec.yaml unreadable: {type(e).__name__}"}
    try:
        trace = json.loads((design / "build" / "trace" / "trace.json").read_text())
    except (OSError, ValueError):
        trace = None
    return gate(load_ledger(design), spec, trace)
