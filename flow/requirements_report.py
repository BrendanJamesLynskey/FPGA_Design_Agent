#!/usr/bin/env python3
"""The requirements verification report of a design (brief 210): ``REQUIREMENTS_REPORT.md`` at the design root.

One row per requirement of ``spec.yaml``: its id and text, **where it came from** (a line of the user's request, an answered question,
a default with its risk class, a waiver, or "unrecorded": the request or the Clarifier's reading of it, which spec.yaml does not tell apart), the method(s) that verify it, the evidence as links
(test, formal job, gate or bring-up step) and the result: ``pass``, ``fail``, ``pending`` (the evidence is not produced yet, for example a
board check before the visit) or ``not shown`` (brief 420: only a gate passed, and it does not look at the statement; ``flow/gate_scope.py``). Brief 467: ``result: pass`` is
what the gates read; the page prints the row's ``word`` (``flow/requirement_words.py``), which says "shown" only where a test failed when the requirement was broken.

A requirement that rests on a default the user did not confirm is marked, so a pass is never read as confirming a guess. A requirement
that a gate's fix broke at ``loose`` (``build/requirements/state.json`` ``conflicts``) is marked ``fail`` with the reason.

The matrix underneath is brief 53's (``flow/traceability.py``); this report is its readable form plus the origin and the conflicts.

    python -m flow.requirements_report <design> [--hw <bring-up JSON>] [--json out.json] [--md out.md]

With no flag it rebuilds the matrix from the evidence the design's ``build/`` holds (the same files the agent's trace step reads), so after a
board run, ``python -m flow.requirements_report <design>`` turns the ``pending`` hardware rows into ``pass`` or ``fail`` from the bring-up
JSON (``build/bringup/<design>_bringup.json``, or ``--hw``) with no other edit.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

try:
    from flow import customer_ledger, gate_scope
    from flow import requirement_words as rw
    from flow import traceability as tr
except ImportError:                                  # run as a script: flow/ itself is on sys.path
    import customer_ledger                           # type: ignore[no-redef]
    import gate_scope                                # type: ignore[no-redef]
    import requirement_words as rw                   # type: ignore[no-redef]
    import traceability as tr                        # type: ignore[no-redef]

ROOT = tr.ROOT
SCHEMA = "fpga-force/requirements-report/v1"
REPORT = "REQUIREMENTS_REPORT.md"
JSON_REL = ("build", "requirements", "report.json")
NOT_SHOWN = "not shown"
STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "is", "are", "be", "it", "its", "for", "with", "at", "by", "as", "that", "this",
        "must", "shall", "should", "never", "no", "not", "one", "each", "every", "any", "when", "then", "than", "from", "into", "over"}
_TOK = re.compile(r"[a-z0-9_]+(?:\.[0-9]+)?")


def _tokens(s: str) -> set[str]:
    """Content words, cut to five letters so that "debounced" and "debounce", or "press" and "presses", meet."""
    return {t if t.isdigit() else t[:5] for t in _TOK.findall(str(s).lower()) if t not in STOP and (len(t) > 2 or t.isdigit())}


def _coverage(req: set[str], other: set[str]) -> float:
    return len(req & other) / len(req) if req else 0.0


# ---- where a requirement came from ---------------------------------------------------------------------------------------------------
def origin_of(req: dict[str, Any], spec: dict[str, Any], request: str) -> dict[str, Any]:
    """``{kind, detail, risk, unconfirmed}``. ``kind`` is spec | answered | default | waiver | unrecorded | agent.

    1. An explicit ``origin`` on the requirement (``{kind, detail}`` or a string) is used as written; ``agent`` and ``default`` count as
       unconfirmed.
    2. A resolved question (spec.yaml ``resolved_questions``) whose question and answer hold at least half of the requirement's words:
       ``answered`` (by a person, the oracle or a package fact), ``default`` (nobody answered; with the question's risk class) or ``waiver``.
    3. A line, or two lines together, of the request (spec.md) that holds at least 40 % of its words: ``spec``, with the line number. The
       match is by words, and the Clarifier rewrites each requirement as one checkable statement, so it is a pointer to the likely line, not proof.
    4. Otherwise ``unrecorded``: the requirement comes from the request or from the Clarifier's reading of it, and spec.yaml does not say which.
       It is not marked unconfirmed: nothing says it is a guess either."""
    given = req.get("origin")
    if isinstance(given, dict) and given.get("kind"):
        return {"kind": str(given["kind"]), "detail": str(given.get("detail", "")), "risk": given.get("risk"),
                "unconfirmed": str(given["kind"]) in ("default", "agent", "waiver")}
    if isinstance(given, str) and given.strip():
        return {"kind": "spec", "detail": given.strip(), "risk": None, "unconfirmed": False}
    want = _tokens(req.get("text", ""))
    from agent.graph import requirements as RQ
    top: tuple[float, dict] = (0.0, {})
    for q in spec.get("resolved_questions") or []:
        if isinstance(q, dict) and q.get("status") != "unresolved":
            c = _coverage(want, _tokens(f"{q.get('question', '')} {q.get('answer', '')}"))
            if c > top[0]:
                top = (c, q)
    if top[0] >= 0.5:
        q = top[1]
        risk = q.get("risk") if q.get("risk") in RQ.RANK else RQ.classify(str(q.get("question", ""))).cls
        what = str(q.get("question", ""))[:90]
        if q.get("status") == "waived":
            w = q.get("waiver") or {}
            return {"kind": "waiver", "detail": f"waived by {w.get('who', '?')} on {w.get('when', '?')}: {what}", "risk": risk, "unconfirmed": True}
        if q.get("status") == "defaulted":
            return {"kind": "default", "detail": f"a default (nobody answered): {what}", "risk": risk, "unconfirmed": True}
        return {"kind": "answered", "detail": f"answered by {q.get('by', '?')}: {what}", "risk": risk, "unconfirmed": False}
    lines = request.splitlines()
    best, at = 0.0, 0
    for pair in (False, True):                                   # a single line first: two lines together win only by holding more of the words
        for i, line in enumerate(lines):
            c = _coverage(want, _tokens(line + " " + lines[i + 1] if pair and i + 1 < len(lines) else line))
            if c > best:
                best, at = c, i + 1
    if best >= 0.4:
        return {"kind": "spec", "detail": f"your request, near line {at}", "risk": None, "unconfirmed": False}
    return {"kind": "unrecorded", "detail": "the request or the Clarifier's reading of it (spec.yaml does not record which)", "risk": None, "unconfirmed": False}


def _figures_of(text: Any, guess: str, said: str) -> list[str]:
    """The figures of a requirement that a default holds and the customer's own words do not (0 and 1 tell nothing)."""
    figs = lambda t: set(re.findall(r"(?<![\w.\-])\d+(?:\.\d+)?(?![\w\-]*\()", re.sub(r"CUST-\d+|line \d+|question \S+", " ", str(t))))     # noqa: E731
    return sorted((figs(text) & figs(guess)) - figs(said) - {"0", "1"})


#: a statement of the customer's that settles nothing: a requirement that is linked to nothing else rests on a guess
LEFT_OPEN = re.compile(r"(?i)\bnot\s+(?:specified|stated|confirmed|settled)\b|\b(?:does\s+not|doesn't)\s+(?:say|mention|specify|state)\b|\bsays\s+nothing\b|\bno\s+preference\b")


def linked_origin(req: dict[str, Any], entries: dict[str, dict[str, Any]], request: str) -> dict[str, Any] | None:
    """Brief 420: the origin from the requirement's own link (``from: [CUST-nn]``) to the customer's statements; None when it has none that is on record.
    Where all that those statements say is that the point is open, it is a default, and unconfirmed (brief 485)."""
    f = req.get("from")
    mine = [entries[str(i)] for i in (f if isinstance(f, list) else [f]) if str(i) in entries]
    if not mine:
        return None
    lines = [" ".join(x.split()) for x in request.splitlines()]
    out = []
    for e in mine:
        words = " ".join(str(e["text"]).split())
        quote = words if len(words) <= 90 else words[:90].rsplit(" ", 1)[0] + " ..."
        if e.get("source") == "request":
            at = next((n for n, x in enumerate(lines, 1) if " ".join(str(e.get("sentence", words)).split())[:40] in x), 0)
            out.append(f'your request{f", line {at}" if at else ""} ({e["id"]}): "{quote}"')
        else:
            out.append(f'the {str(e.get("source")).replace("answer ", "answer to question ")} ({e["id"]}): "{quote}"')
    if all(LEFT_OPEN.search(str(e["text"])) for e in mine):
        return {"kind": "default", "detail": "a default, left open by " + "; ".join(out), "risk": None, "unconfirmed": True}
    asked = all(e.get("source") != "request" for e in mine)
    return {"kind": "answered" if asked else "spec", "detail": "; ".join(out), "risk": None, "unconfirmed": False}


# ---- the evidence as links ------------------------------------------------------------------------------------------------------------
def _link(design: Path, file: str | None, line: int | None = None) -> str:
    """A path as a Markdown-relative target from the design root (the report lives there)."""
    import os
    if not file:
        return ""
    p = Path(file)
    p = p if p.is_absolute() else ROOT / p
    try:
        rel = os.path.relpath(p, design)
    except ValueError:
        rel = str(p)
    return rel + (f"#L{line}" if line else "")


def _evidence(design: Path, t: dict[str, Any], m: dict[str, Any]) -> list[dict[str, str]]:
    arts = {(a["kind"], a["name"]): a for a in t.get("artefacts") or []}
    src = t.get("evidence_sources") or {}
    out = []
    for v in m["verifications"]:
        a = arts.get(("test", v["artefact"])) or arts.get(("formal", v["artefact"]))
        if a:
            tgt = _link(design, a.get("file"), a.get("line") if a["kind"] == "test" else None)
        elif m["method"] == "hardware":
            tgt = _link(design, src.get("hw"))
        elif m["method"] == "analysis":
            tgt = _link(design, src.get("gates"))
        else:
            tgt = ""
        out.append({"name": v["artefact"], "link": tgt, "result": v["result"], "how": v.get("via", ""), "detail": v.get("detail", "")})
    return out


def _shown(m: dict[str, Any], text: str, names: dict[str, Any] | None) -> dict[str, Any]:
    """Brief 420: a method row of the report whose passing evidence is gates that do not look at the statement reads "not shown", and each says what it looks at. Where the
    statement only names things and the elaborated design has them, that is the evidence. The trace keeps the gates' own results."""
    if m["method"] != "analysis" or m["status"] != "pass":
        return m
    for e in m["evidence"]:
        if looks := gate_scope.not_about(e["name"], text):
            e["looks_at"] = looks
    if m["evidence"] and all(e.get("looks_at") for e in m["evidence"]):
        if gate_scope.names_shown(names, text):
            m["evidence"].append({"name": "names in the elaborated design", "link": "/".join(gate_scope.NAMES), "result": "pass", "how": "omission check", "detail": ""})
        else:
            m["status"] = NOT_SHOWN
    return m


def _result(row: dict[str, Any], conflict: dict[str, Any] | None) -> tuple[str, str]:
    """(result, reason). pass | fail | pending. A requirement whose methods have no verification is ``fail`` (nothing verifies it)."""
    if conflict:
        return "fail", (f"the fix for {conflict.get('code')} ({conflict.get('fix_kind')}) was taken although it conflicts with this requirement"
                        + (f" (waived by {conflict['waiver'].get('who')}: {conflict['waiver'].get('why')})" if conflict.get("waiver") else
                           f" (level {conflict.get('level')}: the run went ahead)"))
    st = row.get("status")
    if st == "pass":
        return "pass", ""
    if st == "pending":
        why = [f"{m['method']} evidence not produced yet" for m in row["methods"] if tr.effective(m) == "pending"]
        return "pending", "; ".join(why)
    if st == "stale":
        return "fail", "the requirement text changed since its evidence was made"
    why = [f"{m['method']}: " + ("nothing cites it" if not m["verifications"] else "a verification failed") for m in row["methods"] if tr.effective(m) in ("fail", "missing")]
    if not row["methods"]:
        why = ["no proof method"]
    return "fail", "; ".join(why)


# ---- the lab (brief 221) --------------------------------------------------------------------------------------------------------------
def lab_rows(design: Path) -> dict[str, dict[str, Any]]:
    """``{requirement id: {...}}`` from ``build/lab/plan.json`` (the method chosen by stage 9) and ``build/lab/results.json`` (a run of the instrument
    steps). ``status`` is ``none`` (on-chip only), ``pending`` (an instrument check is planned and has not run), ``pass``, ``fail``, or ``dry_run`` (the
    agent's own run against mock instruments: it shows the plumbing works and is never evidence). Empty when the design has no lab plan."""
    pj, rj = Path(design).joinpath("build", "lab", "plan.json"), Path(design).joinpath("build", "lab", "results.json")
    if not pj.is_file():
        return {}
    plan = json.loads(pj.read_text())
    res = json.loads(rj.read_text()) if rj.is_file() else {}
    out: dict[str, dict[str, Any]] = {}
    for r in plan.get("requirements") or []:
        m = r["chosen"]
        row = {"method": m["method"], "instrument": m.get("instrument"), "channel": m.get("channel"), "probes": m.get("probes"),
               "left_out": r.get("left_out") or [], "status": "none" if m["method"] == "on_chip" else "pending", "value": None, "unit": None, "expected": r.get("expected")}
        got = [x for x in res.get("rows") or [] if x.get("requirement") == r["requirement"] and x.get("kind") == "measure"]
        if got and row["status"] != "none":
            g = got[-1]
            row.update(status=g["result"] if g["result"] in ("pass", "fail", "dry_run") else "fail", value=g.get("value"), unit=g.get("unit"), error_ppm=g.get("error_ppm"),
                       typed=g.get("typed"), detail=g.get("detail"))
            if res.get("mode") == "dry_run" or g.get("mock"):             # a mock reading is never evidence, whichever way it was run
                row["status"] = "dry_run"
        out[r["requirement"]] = row
    return out


def lab_text(lab: dict[str, Any]) -> str:
    """The Method-column line of a requirement's instrument check."""
    if lab["status"] == "none":
        why = "; ".join(f"{x['instrument']}: {x['reason']}" for x in lab["left_out"])
        return "instrument: none, on-chip only" + (f" ({why})" if why else "")
    if lab["status"] == "dry_run":                                  # a mock reading is shown as a dry run and no value: it is never evidence
        return f"instrument ({lab['instrument']} {lab['channel']} on {lab['probes']}, {lab['method']}): dry run against a mock, not evidence; to be run by the owner"
    v, u = lab.get("value"), lab.get("unit")
    val = "" if v is None else (f" read {v / 1e6:.7g} MHz" if u == "Hz" and abs(v) >= 1e6 else f" read {v:.7g} {u}")
    return f"instrument ({lab['instrument']} {lab['channel']} on {lab['probes']}, {lab['method']}): {lab['status']}{val}"


# ---- what an independent reader doubted and nothing tested (brief 416) ------------------------------------------------------------------
DOUBTS_REL = ("build", "requirements", "doubted.json")


def doubts(design: Path) -> list[dict[str, Any]]:
    """``[{id, statement, status}]``: the findings of the second read (``--judge``) that no test judged. Empty when there is no record."""
    try:
        return list(json.loads(design.joinpath(*DOUBTS_REL).read_text()))
    except (OSError, ValueError):
        return []


def record_doubts(design: Path, rows: list[dict[str, Any]]) -> None:
    """Write the record, and bring a report already written up to it (a finding's status can change after the report was made). No result changes."""
    design = Path(design)
    p = design.joinpath(*DOUBTS_REL)
    if not rows and not p.is_file():
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rows, indent=1) + "\n")
    jp = design.joinpath(*JSON_REL)
    if not jp.is_file():
        return
    rep = json.loads(jp.read_text())
    spec = yaml.safe_load((design / "spec.yaml").read_text()) if (design / "spec.yaml").is_file() else {}
    _mark_doubts(design, rep, spec or {})
    jp.write_text(json.dumps(rep, indent=1, default=str) + "\n")
    (design / REPORT).write_text(to_markdown(rep))


def _mark_doubts(design: Path, rep: dict[str, Any], spec: dict[str, Any]) -> None:
    """Each row of the report that comes from a doubted statement (its ``from``, or its own id) names it."""
    found = doubts(design)
    froms: dict[str, list[str]] = {}
    pieces = customer_ledger.pieces(customer_ledger.load_ledger(design))
    for r in spec.get("requirements") or []:
        if isinstance(r, dict):
            f = r.get("from")
            mine_ = [str(x) for x in (f if isinstance(f, list) else [f] if f else [])]
            froms[str(r.get("id"))] = mine_ + [i for x in mine_ if x in pieces for i in pieces[x]["of"]]      # brief 492: a doubt names the sentence, a link its piece
    for row in rep["requirements"]:
        for key, tested in (("doubted", False), ("failing", True)):
            ids = [d["id"] for d in found if bool(d.get("tested")) is tested]
            row.pop(key, None)
            if mine := [i for i in dict.fromkeys(ids) if i == row["id"] or i in froms.get(row["id"], [])]:
                row[key] = mine
    rep["doubted"] = found


# ---- the report -----------------------------------------------------------------------------------------------------------------------
def build_report(design: Path, t: dict[str, Any], spec: dict[str, Any], request: str, state: dict[str, Any] | None = None) -> dict[str, Any]:
    """The report as data (``report.json``). ``t`` is ``flow.traceability.build``'s record."""
    state = state or {}
    conflicts = {c["requirement"]: c for c in state.get("conflicts") or []}
    by_id = {str(r.get("id")): r for r in spec.get("requirements") or [] if isinstance(r, dict)}
    rows = []
    labs = lab_rows(design)
    names = gate_scope.load_names(design)
    try:
        ledger = json.loads(Path(design).joinpath("build", "trace", "customer_ledger.json").read_text())
        entries = {**{str(e.get("id")): e for e in ledger.get("entries") or []}, **customer_ledger.pieces(ledger)}
    except (OSError, ValueError):
        entries = {}
    for r in t.get("requirements") or []:
        src = by_id.get(r["id"], {"id": r["id"], "text": r["text"]})
        og = origin_of(src, spec, request)
        if not src.get("origin") and og["kind"] != "waiver":                 # brief 485: the link first; a default is found by likeness of words, and only where there is no link
            guess, og = og, linked_origin(src, entries, request) or og
            taken = " ".join(str(q.get("answer")) for q in (spec or {}).get("resolved_questions") or [] if isinstance(q, dict) and str(q.get("question") or "-")[:60] in guess["detail"])
            if guess["unconfirmed"] and not og["unconfirmed"] and (only := _figures_of(src.get("text"), taken, " ".join([request, *(str(e.get("text")) for e in entries.values())]))):
                og = {**og, "detail": og["detail"] + f"; {', '.join(only)} is not in the customer's words but in a default that nobody confirmed: {taken[:160]}", "unconfirmed": True}
        res, why = _result(r, conflicts.get(r["id"]))
        lab = labs.get(r["id"])
        if lab and lab["status"] == "fail" and res != "fail":                  # an independent instrument check that fails fails the requirement
            res, why = "fail", f"the independent instrument check failed ({lab['instrument']} read {lab.get('value')} {lab.get('unit')}, "\
                               f"{lab.get('error_ppm', 0):+.0f} ppm from the expected value)" if lab.get("error_ppm") is not None else "the independent instrument check failed"
        methods = [_shown({"method": m["method"], "status": m["status"], **({"replacement": m["replacement"]} if "replacement" in m else {}),
                           "evidence": _evidence(design, t, m)}, r["text"], names) for m in r["methods"]]
        if res == "pass" and methods and all(m["status"] == NOT_SHOWN for m in methods) and (lab or {}).get("status") != "pass":
            res, why = NOT_SHOWN, "no check that ran looks at this statement"
        rows.append({"id": r["id"], "text": r["text"], "origin": og, "result": res, "reason": why, "methods": methods,
                     **({"lab": lab} if lab else {}),
                     "rests_on_unconfirmed": res == "pass" and og["unconfirmed"],
                     "high_risk_default": og["kind"] in ("default", "waiver") and og.get("risk") == "high"})
    sva = _sva_rows(design)                                # brief 218: the assertion written from each requirement, with what became of it
    for r in rows:
        r["assertion"] = sva.get(r["id"])
    n = {k: sum(r["result"] == k for r in rows) for k in ("pass", "pending", "fail", NOT_SHOWN)}
    from agent.graph import requirements as RQ
    rep = {"schema": SCHEMA, "design": design.name, "vcrm": None, "generated": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "level": state.get("level"), "level_source": state.get("source"),
            "total": len(rows), "passed": n["pass"], "pending": n["pending"], "failed": n["fail"],
            "not_shown": [r["id"] for r in rows if r["result"] == NOT_SHOWN],
            "unconfirmed_passes": sum(r["rests_on_unconfirmed"] for r in rows),
            "headline": "", "words": {},
            "assertions": _sva_summary(rows, sva),
            "unverified": [r["id"] for r in rows if not any(m["evidence"] for m in r["methods"])],
            "requirements": rows, "conflicts": list(conflicts.values()),
            "assumptions": RQ.assumptions_of(spec),
            "evidence_sources": t.get("evidence_sources"), "trace_pass": t.get("pass")}
    _say(design, rep, spec)
    _mark_doubts(design, rep, spec)
    return rep


def _say(design: Path, rep: dict[str, Any], spec: dict[str, Any]) -> None:
    """The words of the page (brief 467), worked out again from the records as they are now: each row's, the first line's and the cross-reference matrix's."""
    from flow import readiness as RDY
    rows = rep["requirements"]
    rep["words"] = rw.mark(design, rows, spec)
    rep["headline"] = rw.headline(len(rows), rep["words"])
    rep["lines_broken"] = rw.lines_broken(design)
    empty, unread = rw.empty_names(design)
    rep["empty_names"] = [{k: r.get(k) for k in ("requirement", "kind", "name", "state", "why")} for r in empty]
    rep["names_not_read"] = unread
    if any(k in r for r in RDY.reqs_of(spec) for k in ("modal", "l2", "method", "validated_by_user", "derived", "compliance", "formalised_by")) \
            or design.joinpath(*RDY.STATE_DIR, RDY.READINESS_FILE).is_file():
        rep["vcrm"] = RDY.vcrm_markdown(spec, {"requirements": rows}, independent={r["id"]: RDY.independence_of(r) for r in rows})     # brief 227: the report as a VCRM


def reword(design: Path) -> None:
    """Bring a report already written up to the records of the run (a line was broken on purpose, a changed bench was read). No result changes. A report from before
    brief 467 is left as it is."""
    design = Path(design)
    jp = design.joinpath(*JSON_REL)
    if not jp.is_file():
        return
    rep = json.loads(jp.read_text())
    if "words" not in rep:
        return
    spec = yaml.safe_load((design / "spec.yaml").read_text()) if (design / "spec.yaml").is_file() else {}
    _say(design, rep, spec or {})
    jp.write_text(json.dumps(rep, indent=1, default=str) + "\n")
    (design / REPORT).write_text(to_markdown(rep))


def _sva_rows(design: Path) -> dict[str, dict[str, Any]]:
    """The requirement-to-assertion record (``flow/sva_req.py``) by requirement id, reduced to what the report shows; empty when none was made."""
    try:
        rec = json.loads(design.joinpath("build", "verif", "sva", "evidence.json").read_text())
    except (OSError, ValueError):
        return {}
    out = {}
    for rid, r in (rec.get("requirements") or {}).items():
        p = r.get("property") or {}
        out[rid] = {"status": r.get("status"), "evidence": r.get("status") in ("proved", "bounded"), "why": r.get("why", ""),
                    "property": (f"{p.get('kind')}: when `{p.get('ante')}` then `{p.get('cons')}`" if p else ""),
                    "back_translation": r.get("back_translation", ""), "partial": bool((r.get("comparison") or {}).get("partial")),
                    "cover_trace": r.get("cover_trace"), "job": r.get("installed")}
    for sk in rec.get("skipped") or []:
        out.setdefault(sk["id"], {"status": "skipped", "evidence": False, "why": sk["reason"], "property": "", "back_translation": "",
                                  "partial": False, "cover_trace": None, "job": None})
    return out


def _sva_summary(rows: list[dict[str, Any]], sva: dict[str, dict[str, Any]]) -> dict[str, Any]:
    c: dict[str, int] = {}
    for a in sva.values():
        c[a["status"]] = c.get(a["status"], 0) + 1
    ev = [r["id"] for r in rows if (r.get("assertion") or {}).get("evidence")]
    return {"tried": sum(1 for a in sva.values() if a["status"] != "skipped"), "with_evidence": len(ev), "ids_with_evidence": ev, "by_status": c}


def _but(e: dict[str, Any]) -> str:
    return f", but it looks at {e['looks_at']}: it does not show this statement by itself" if e.get("looks_at") else ""


def _method(m: dict[str, Any]) -> str:
    """How a method stands on the page: for a simulation that passed, its word."""
    return m["word"] if m.get("word") and m["status"] == "pass" else tr.method_text(m) + (f": {m['word']}" if m.get("word") else "")


def _c(x: Any) -> str:
    return str(x if x is not None else "").replace("|", "\\|").replace("\n", " ")


def to_markdown(rep: dict[str, Any]) -> str:
    out = [f"# Requirements report: {rep['design']}", "",
           f"Generated {rep['generated']} by `python -m flow.requirements_report`. Requirements level: "
           f"**{rep.get('level') or 'not recorded'}**" + (f" ({rep['level_source']})" if rep.get("level_source") else "") + ". "
           "The matrix underneath is `build/trace/trace.md`.", "",
           f"**{rep['headline']}.**"
           + (f" {rep['unconfirmed_passes']} of the requirements whose checks passed rest on a default or an assumption you did not confirm (marked below): "
              "the test passing shows the design matches that guess, not that the guess is what you want." if rep["unconfirmed_passes"] else ""), ""]
    if (rep.get("words") or {}).get(rw.UNSHOWN):
        out += [f"\"{rw.UNSHOWN}\": a test that names the requirement passed, and no record shows that it fails when just this requirement is broken. "
                + ("In this run the customer's lines were broken on purpose, one by one (`customer_pages/page2.md`); the reason beside each row says what that showed." if rep.get("lines_broken") else
                   "A run with `--customer-pages on` can show it: it breaks the customer's lines on purpose, one by one, and runs the bench on each broken copy. "
                   "docs/customer_pages.md says which designs it takes and how long it needs."), ""]
    if rep.get("names_not_read"):
        out += [f"The names that requirements create were not read ({rep['names_not_read']}): nothing is said of them here.", ""]
    if rep.get("empty_names"):
        out += ["Names that a requirement creates and that do not count as its evidence:", ""]
        unread = [r for r in rep["empty_names"] if r.get("state") == "unread"]
        out += [f"- {r['requirement']}, {r['kind']} `{r['name']}`: {r['why']}" for r in rep["empty_names"] if r not in unread]
        out += [f"- not checked, because what drives them could not be read (for example a vendor's block): {', '.join(dict.fromkeys(r['name'] for r in unread))}"] if unread else []
        out += [""]
    if rep["unverified"]:
        out += [f"No test or check cites: {', '.join(rep['unverified'])}.", ""]
    out += ["| Id | Requirement | Where it came from | Method | Evidence | Result |", "|---|---|---|---|---|---|"]
    for r in rep["requirements"]:
        og = r["origin"]
        came = f"{og['kind']}: {og['detail']}" + (f" ({og['risk']} risk)" if og.get("risk") and og["kind"] in ("default", "waiver", "answered") else "")
        if og["unconfirmed"]:
            came += " **[not confirmed" + (", high risk" if r["high_risk_default"] else "") + "]**"
        meth = "<br>".join([f"{m['method']}: {_c(_method(m))}" for m in r["methods"]] + ([lab_text(r["lab"])] if r.get("lab") else [])) or "none"
        ev = "<br>".join((", ".join((f"[{_c(e['name'])}]({e['link']}) {e['result']}" if e["link"] else f"{_c(e['name'])} {e['result']}") + _but(e) for e in m["evidence"]) or "none")
                         for m in r["methods"]) or "none"
        word, why = r.get("word", r["result"]), r.get("word_why", r["reason"])
        res = word + (f" ({_c(why)})" if why else "") + (" **[on an unconfirmed default]**" if r["rests_on_unconfirmed"] else "")
        if r.get("doubted"):
            res += f" **[an independent reader doubted {', '.join(r['doubted'])}; it was not tested]**"
        if r.get("failing"):
            res += f" **[an independent reader doubted {', '.join(r['failing'])}; the test written for it still fails]**"
        out.append(f"| {r['id']} | {_c(r['text'])} | {_c(came)} | {_c(meth)} | {ev} | {res} |")
    for tested, title, says in ((False, " and not tested", "No test judged the doubt, so it is open: a result above does not settle it."),
                                (True, ", with a test that still fails", "The test written for the doubt fails and was taken out of the gate: "
                                                                       "the test or the design is wrong, and a result above does not settle which.")):
        if mine := [d for d in rep.get("doubted") or [] if bool(d.get("tested")) is tested]:
            out += ["", f"## Doubted by an independent reader{title}", "",
                    f"A second read of your request read the design as not following these statements. {says}", "",
                    "| Statement | Your words | What became of the doubt |", "|---|---|---|"]
            out += [f"| {d['id']} | {_c(d['statement'])} | {_c(d['status'])} |" for d in mine]
    sv = rep.get("assertions") or {}
    if sv.get("by_status"):
        out += ["", "## Assertions written from the requirements", "",
                f"{sv['with_evidence']} of {len(rep['requirements'])} requirements have a property that was written from the requirement, "
                "read back in English by a second reader, and proved or bounded-checked with its trigger shown reachable "
                "(a proof whose trigger can never happen is vacuous and is not counted). The property is a check of part of the row at most: "
                "what you confirm is still the requirement's own words.", "",
                "| Id | What became of it | The property | Read back in English |", "|---|---|---|---|"]
        for r in rep["requirements"]:
            a = r.get("assertion")
            if not a or a["status"] == "skipped":
                continue
            what = a["status"] + (" (part of the requirement)" if a.get("partial") and a["evidence"] else "") + (f": {a['why']}" if a["why"] else "")
            out.append(f"| {r['id']} | {_c(what)} | {_c(a['property'])} | {_c(a['back_translation'])} |")
    if rep.get("vcrm"):
        out += ["", "## Verification cross-reference matrix", "",
                "Each requirement with its SHALL, SHOULD or WILL, the verification method (Test, Analysis, Inspection or Demonstration), the evidence named, whether **you validated it** "
                "(the right design) apart from whether it is **verified** (built right), the reviewer's early compliance judgement (analysis, not evidence) and which checks were independent of "
                "the RTL's author. The agent's own testbench is never counted as independent.", "", rep["vcrm"].rstrip()]
    if rep["conflicts"]:
        out += ["", "## A fix that conflicts with a requirement", ""]
        out += [f"- {c['requirement']} ({_c(c.get('requirement_text'))}): the fix for {c['code']} ({c['fix_kind']}) {c['why']}. "
                f"Level {c.get('level')}, action: {c.get('action')}." for c in rep["conflicts"]]
    if rep["assumptions"]:
        out += ["", "## Assumptions you did not confirm", "", "| Risk | Question | Taken by the specification | How it was settled |", "|---|---|---|---|"]
        out += [f"| {a['risk']} | {_c(a['question'])} | {_c(a['used'])} | {_c(a['how'])} |" for a in rep["assumptions"]]
    return "\n".join(out) + "\n"


# ---- from the design directory --------------------------------------------------------------------------------------------------------
def _real(p: str | None) -> Path | None:
    """An ``evidence_sources`` path (repo-relative) as a path; None for none or '<outside repo>'."""
    if not p or str(p).startswith("<"):
        return None
    q = Path(p)
    return q if q.is_absolute() else ROOT / q


def refresh(design: Path, *, hw: Path | None = None, runs: Path | None = None, formal: Path | None = None, gates: Path | None = None,
            root: Path | None = None) -> dict[str, Any]:
    """Rebuild the matrix from the design's ``build/`` evidence (the files the agent's trace step reads), write ``build/trace/trace.{json,md}``,
    ``build/requirements/report.json`` and ``REQUIREMENTS_REPORT.md``. Evidence a later stage makes (analysis, hardware, coverage) is
    ``pending`` while its file is absent. Returns the report data."""
    design = Path(design).resolve()
    root = Path(root).resolve() if root else design
    b = design / "build"
    gates = gates or b / "base" / "gates.json"
    hw = hw or b / "bringup" / f"{design.name}_bringup.json"
    runs = runs or b / "verif" / "sim"
    formal = formal or root / "build" / "verif" / "formal"
    defer = tuple(m for m, f in (("analysis", gates), ("hardware", hw)) if not Path(f).is_file())
    if not list(Path(runs).glob("seed*/coverage*")):
        defer += ("coverage",)
    base = b / "trace" / "baseline.json"
    t = tr.build(design, runs, coverage=runs, formal=formal, gates=gates if Path(gates).is_file() else None,
                 hw=hw if Path(hw).is_file() else None, baseline=base if base.is_file() else None, defer=defer)
    return write(design, t)


def write(design: Path, t: dict[str, Any]) -> dict[str, Any]:
    """Write the trace and the report for a built matrix; the data is returned."""
    from agent.graph import requirements as RQ
    design = Path(design)
    b = design / "build"
    (b / "trace").mkdir(parents=True, exist_ok=True)
    (b / "trace" / "trace.json").write_text(json.dumps(t, indent=1, default=str) + "\n")
    (b / "trace" / "trace.md").write_text(tr.to_markdown(t))
    spec = yaml.safe_load((design / "spec.yaml").read_text()) if (design / "spec.yaml").is_file() else {}
    request = (design / "spec.md").read_text(errors="replace") if (design / "spec.md").is_file() else ""
    rep = build_report(design, t, spec or {}, request, RQ.read_state(design))
    jp = design.joinpath(*JSON_REL)
    jp.parent.mkdir(parents=True, exist_ok=True)
    jp.write_text(json.dumps(rep, indent=1, default=str) + "\n")
    (design / REPORT).write_text(to_markdown(rep))
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("design")
    ap.add_argument("--hw", help="the bring-up JSON (default build/bringup/<design>_bringup.json): pending hardware rows become pass or fail from it")
    ap.add_argument("--runs", help="directory of seed*/results.xml (default build/verif/sim)")
    ap.add_argument("--formal", help="SymbiYosys output directory (default build/verif/formal)")
    ap.add_argument("--gates", help="the build's gates.json (default build/base/gates.json)")
    a = ap.parse_args(argv)
    p = lambda x: None if not x else Path(x)
    rep = refresh(Path(a.design), hw=p(a.hw), runs=p(a.runs), formal=p(a.formal), gates=p(a.gates))
    print(rep["headline"])
    for r in rep["requirements"]:
        print(f"  {r['id']:8} {r['word']:30} {r['origin']['kind']}")
    print(f"wrote {Path(a.design) / REPORT}")
    return 0 if rep["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
