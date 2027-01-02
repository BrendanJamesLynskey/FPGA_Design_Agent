"""Brief 396: the requirements record: must-have, nice-to-have, exclusions, and what nobody has accepted yet.

Read by code from the customer's ledger, the specification and the files the roles wrote. No model is called and nothing here passes or fails a
run. Three things are **open until a person accepts them**: a default the interview proposed and nobody answered, a tolerance the bench holds as a
constant although no statement gives the number, and a reading of the request that a role says it chose. A reading is settled only when the
customer's own words use the term it chose; the RTL and the model agreeing settles nothing, because they can share the reading.

The record is kept in the run folder (``<run>/requirements/``), outside the design: it quotes the bench. docs/independent_check.md."""

from __future__ import annotations

import ast
import html
import io
import json
import re
import tokenize
from pathlib import Path
from typing import Any

from flow import customer_ledger, sources
from agent.graph.interview import QUOTE_REFUSED

SCHEMA = "fpga-design-agent/requirements-record/v1"
_NICE = re.compile(r"(?i)\b(?:ideally|if possible|if you can|nice[- ]to[- ]have|would be nice|would be good|optionally|optional|preferably|if it fits|"
                   r"if there is room|as a bonus|i(?:'d| would) like)\b")
_EXCLUDED = re.compile(r"(?i)\b(?:not (?:required|needed|wanted|part of (?:this|the))|no need (?:for|to)|need not|(?:do(?:es)? not|don't|doesn't) need|"
                       r"out of scope|leave (?:it |this |that )?out)\b")
_READING = re.compile(
    r"(?i)\b(?:(?:golden |reference )?model'?s reading|(?:the|a|this|our|one|chosen) reading (?:of|chosen|taken|is)\b|reading chosen|"
    r"(?:we |i )?(?:read|take|interpret)s? (?:this|that|it|the \w+|['\"][^'\"]{1,60}['\"]) (?:as|to mean)|interpretation|interpreted as|"
    r"assum(?:e[sd]?|ing|ption)|ambigu\w+|(?:does not|doesn't|do not) (?:say|state|specify)|not (?:stated|specified)|as model\.py does|(?:we|i) chose)\b")
#: pairs a reading chooses between: the customer's words settle it only when they use the same one
_CHOICES = (("signed", "unsigned"), ("two's complement", "unsigned"), ("rising", "falling"), ("active[- ]high", "active[- ]low"),
            ("msb[- ]first", "lsb[- ]first"), ("inclusive", "exclusive"), ("saturat\\w+", "wrap\\w*"), ("big[- ]endian", "little[- ]endian"))
_TOLERANCE = re.compile(r"(?i)(?:^|_)(?:tol|tolerance|margin|slack|jitter|eps|epsilon|allow(?:ance|ed)?)(?:_|$)|_tol\b|^(?:rel|abs)_tol$")


def priority(text: str) -> str:
    """``must``, ``nice`` (hedged words) or ``excluded``."""
    return "excluded" if _EXCLUDED.search(text) else "nice" if _NICE.search(text) else "must"


def _refused(q: dict) -> dict:
    """Brief 472: the customer did answer this one; the value used is ours all the same."""
    return {"quote_refused": True} if q.get("quote_refused") else {}


def invented_defaults(spec: dict) -> list[dict]:
    """Questions whose value is the agent's own proposal that nobody answered or waived."""
    return [{"question": " ".join(str(q.get("question") or "").split())[:300], "value": " ".join(str(q.get("answer") or "").split())[:300], **_refused(q)}
            for q in spec.get("resolved_questions") or [] if isinstance(q, dict) and q.get("status") == "defaulted"]


def open_assumptions(questions: Any) -> list[dict]:
    """Brief 407: each high-risk question whose value nobody gave: the default was taken (status ``defaulted``), or the customer answered only
    part and the default stands for the rest (``unsettled``). Listed and counted; nothing passes or fails on it. ``questions`` are rows of the
    interview summary or of spec.yaml's ``resolved_questions``."""
    out = []
    for q in questions or []:
        if not isinstance(q, dict) or q.get("risk") != "high" or not (q.get("status") == "defaulted" or q.get("unsettled")):
            continue
        part = q.get("unsettled")
        out.append({"question": " ".join(str(q.get("text") or q.get("question") or "").split())[:300],
                    "value": " ".join(str((q.get("default") if part else q.get("answer")) or "").split())[:300], **({"unsettled": part} if part else {}), **_refused(q)})
    return out


def assumption_count(questions: Any) -> dict[str, Any]:
    rows = open_assumptions(questions)
    return {"high_risk": len(rows), "questions": rows}


# ---- brief 532: the points whose value nobody confirmed, counted in one place -----------------------------------------------------------------
_STATUSES = ("open", "answered", "defaulted", "waived", "unresolved")
_RANK = {"high": 2, "medium": 1, "low": 0}
#: said once, beside the list: the count never claims that nothing is missing
ONLY_ASKED = "Only points that were asked are counted: a point that nobody thought of is in no record."
NOT_KNOWN = "How many choices nobody confirmed is not known."
_TAKEN = {"limit": "defaulted: the question limit was reached", "oracle": "defaulted: the oracle did not know"}


def unconfirmed_point(q: dict) -> bool:
    """Is the value used the agent's, with nobody having accepted it: taken as the default (this includes what the short form of brief 501 chose itself), or
    answered only in part. A waiver with a name accepts it; so does any answer, "don't care" included."""
    if q.get("status") == "waived":
        return not (q.get("waiver") or {}).get("who")
    return q.get("status") == "defaulted" or bool(q.get("unsettled"))


def _how(q: dict) -> str:
    if q.get("unsettled"):
        return "answered in part; not settled: " + " ".join(str(q["unsettled"]).split())
    if q.get("quote_refused"):
        return "defaulted: the customer answered, the quote was refused"
    return _TAKEN.get(str(q.get("by")), "defaulted: nobody answered")


def _point(q: dict, text: str) -> dict:
    risk = q.get("risk")
    if risk not in _RANK:                    # a record from before brief 210: classified now by the same rules
        from agent.graph.requirements import classify
        risk = classify(text, "", str(q.get("default_reason") or q.get("reason") or "")).cls
    used = q.get("default") if q.get("unsettled") else q.get("answer")
    return {"question": text, "risk": risk, "used": str(used if used is not None else ""), "how": _how(q), "reason": str(q.get("default_reason") or q.get("reason") or "")}


def unconfirmed(questions: Any, spec_rows: Any = None, *, resumed: bool = False) -> dict[str, Any]:
    """``{known, count, high_risk, asked, points}``: the one count of brief 532, read by the run summary, the result page, the command line and the handover.

    ``questions`` are the interview's rows (the run summary); ``spec_rows`` are ``resolved_questions`` of spec.yaml, read only when the interview holds no row
    (an older or a change run) or the run was resumed (its interview holds this run's rows alone): a role rewrites spec.yaml and may reword a question, so
    the two lists are not added up otherwise. A point in both is counted once, the interview's row last; a default never replaces an answer.
    With no list at all, or a row that cannot be read, nothing is counted and ``known`` is false: never 0."""
    unknown = {"known": False, "count": None, "high_risk": None, "asked": None, "points": []}
    mine = questions if isinstance(questions, list) else None
    theirs = spec_rows if isinstance(spec_rows, list) else None
    if (questions is not None and mine is None) or (mine is None and theirs is None):
        return unknown
    rows = [*(theirs or [] if resumed or not mine else []), *(mine or [])]
    kept: dict[str, tuple[str, dict]] = {}
    for q in rows:
        if not isinstance(q, dict) or q.get("status") not in _STATUSES:
            return unknown
        text = " ".join(str(q.get("text") or q.get("question") or "").split())
        if not text:
            return unknown
        if q["status"] in ("open", "unresolved"):                  # no value was taken
            continue
        was = kept.get(text.lower())
        if was is None or not (was[1]["status"] in ("answered", "waived") and q["status"] == "defaulted"):
            kept[text.lower()] = (text, q)
    points = sorted((_point(q, t) for t, q in kept.values() if unconfirmed_point(q)), key=lambda p: -_RANK[p["risk"]])
    return {"known": True, "count": len(points), "high_risk": sum(p["risk"] == "high" for p in points), "asked": len(kept), "points": points}


def spec_rows(design: Path) -> list | None:
    """``resolved_questions`` of a design's spec.yaml; None when there is no such list to read."""
    import yaml
    try:
        got = yaml.safe_load((Path(design) / "spec.yaml").read_text())["resolved_questions"]
    except Exception:                                  # noqa: BLE001 (no file, not YAML, no such key: no record)
        return None
    return got if isinstance(got, list) else None


def of_run(summary: Any, design: Path | None = None) -> dict[str, Any]:
    """The count of an ended run: the summary's own ``unconfirmed`` field, else (an older summary) counted from its questions."""
    s = summary if isinstance(summary, dict) else {}
    got = s.get("unconfirmed")
    if isinstance(got, dict) and isinstance(got.get("points"), list) and (got.get("known") is False or isinstance(got.get("count"), int)):
        return got
    iv = s.get("questions")
    if iv is not None and not isinstance(iv, dict):
        return unconfirmed("unreadable")
    return unconfirmed((iv or {}).get("questions"), spec_rows(design) if design else None, resumed=bool(s.get("resumed_from")))


def first_line(u: dict[str, Any], done: bool = True) -> str:
    """The words a finished run is shown with first. "" when no point was asked: nothing is claimed."""
    if not u.get("known"):
        return NOT_KNOWN
    n = u["count"]
    if n:
        high = f"{u['high_risk']} of them high risk" if u["high_risk"] else "none of them high risk"
        return f"{'Built on' if done else 'Rests on'} {n} choice{'s' if n != 1 else ''} that nobody confirmed ({high}): see the list."
    return "Every point that was asked was answered or accepted." if u["asked"] else ""


def mark_invented(spec: dict) -> dict:
    """``invented: true`` on each such question, removed once it is answered or waived."""
    qs = spec.get("resolved_questions")
    if not isinstance(qs, list):
        return spec
    out = []
    for q in qs:
        if isinstance(q, dict):
            q = {k: v for k, v in q.items() if k != "invented"}
            if q.get("status") == "defaulted":
                q["invented"] = True
        out.append(q)
    return {**spec, "resolved_questions": out}


def _bench(design: Path) -> list[Path]:
    found = []
    for d in ("tests", "verif"):
        if (design / d).is_dir():
            found += [p for p in sorted((design / d).rglob("*.py")) if "__pycache__" not in p.parts and not p.name.startswith(("test_judge_", "judge_"))]
    return found + ([design / "model.py"] if (design / "model.py").is_file() else [])


def invented_tolerances(design: Path, words: str) -> list[dict]:
    """Tolerance constants of the bench whose number no statement of the customer's gives."""
    stated = set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", words.replace(",", "")))
    out = []
    for p in _bench(design):
        try:
            tree = ast.parse(p.read_text(errors="replace"))
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, (ast.Assign, ast.AnnAssign)):
                pairs = [(t.id, n.value) for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)]
            elif isinstance(n, ast.keyword) and n.arg in ("rel_tol", "abs_tol"):
                pairs = [(n.arg, n.value)]
            else:
                continue
            for name, value in pairs:
                if _TOLERANCE.search(name) and isinstance(value, ast.Constant) and type(value.value) in (int, float) and value.value != 0 \
                        and f"{value.value:g}" not in stated:
                    out.append({"file": str(p.relative_to(design)), "line": value.lineno, "name": name, "value": value.value})
    return out


def _comments(path: Path) -> list[tuple[int, str]]:
    """``(line, text)`` of the comments (and Python docstrings) of a file; every line of a note."""
    text = path.read_text(errors="replace")
    if path.suffix == ".py":
        out = []
        try:
            out += [(t.start[0], t.string.lstrip("# ")) for t in tokenize.generate_tokens(io.StringIO(text).readline) if t.type == tokenize.COMMENT]
            for n in ast.walk(ast.parse(text)):
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and ast.get_docstring(n):
                    first = n.body[0]
                    out += [(first.lineno + i, x) for i, x in enumerate(str(first.value.value).split("\n"))]
        except (SyntaxError, ValueError, tokenize.TokenError):
            pass
        return sorted(out)
    if sources.language(path):
        mark = r"--(.*)$" if sources.language(path) == "vhdl" else r"//(.*)$|/\*(.*?)(?:\*/|$)|^\s*\*(?!/)(.*)$"
        return [(i, next(g for g in m.groups() if g is not None)) for i, line in enumerate(text.split("\n"), 1) if (m := re.search(mark, line))]
    if path.suffix == ".yaml":
        return [(i, line.split("#", 1)[1]) for i, line in enumerate(text.split("\n"), 1) if "#" in line]
    return list(enumerate(text.split("\n"), 1))


def settled(reading: str, words: str) -> bool:
    """The customer's words use the term the reading chose (one term of a pair; a sentence naming both stays open)."""
    def has(term: str, text: str) -> bool:
        return bool(re.search(rf"(?i)(?<![\w-]){term}(?![\w-])", text))
    chose = []
    for pair in _CHOICES:
        found = [t for t in pair if has(t, reading)]
        if len(found) == 1:                  # a sentence that names both is weighing them, not choosing: open
            chose += found
    return bool(chose) and all(has(t, words) for t in chose)


#: a reading is taken to the end of its sentence, within this many comment lines and characters; what is left out is said
READING_LINES, READING_CHARS = 6, 600


def readings(design: Path, words: str) -> list[dict]:
    """What the roles wrote about a reading they chose, with ``settled``."""
    files = [p for p in sources.design_rtl(design)] + _bench(design) + [design / n for n in ("ARCHITECTURE.md", "BUILD_NOTE.md", "spec.yaml")]
    out, seen = [], set()
    for p in files:
        if not p.is_file():
            continue
        rows = _comments(p)
        for i, (line, text) in enumerate(rows):
            if not _READING.search(text):
                continue
            said, k = " ".join(text.split()), i
            while (not said.endswith(".") and k + 1 < len(rows) and rows[k + 1][0] == rows[k][0] + 1       # a sentence that runs on over comment lines
                   and k - i + 1 < READING_LINES):
                k += 1
                said += " " + " ".join(rows[k][1].split())
            rest = []                                                                  # brief 416: what a reading that is not ended leaves out
            while not said.endswith(".") and k + 1 < len(rows) and rows[k + 1][0] == rows[k][0] + 1:
                k += 1
                rest.append(" ".join(rows[k][1].split()))
            left = len(said[READING_CHARS:]) + len(" ".join(rest))
            if said.lower() not in seen:
                seen.add(said.lower())
                out.append({"file": str(p.relative_to(design)), "line": line, "settled": settled(said, words),
                            "text": said[:READING_CHARS] + (f" [... {left} characters cut ...]" if left else "")})
    return out


def _words(design: Path) -> tuple[list[dict], str]:
    led = customer_ledger.load_ledger(design) or {}
    entries = led.get("entries") or []
    req = (design / "spec.md").read_text(errors="replace") if (design / "spec.md").is_file() else ""
    return entries, "\n".join([req, *[str(e.get("text") or "") for e in entries]])


def build(design: Path, spec: dict) -> dict[str, Any]:
    entries, words = _words(design)
    by = {"must": [], "nice": [], "excluded": []}
    for e in entries:
        if e.get("kind") == "requirement":
            by[priority(str(e.get("text") or ""))].append(e["id"])
    return {"schema": SCHEMA, **by, "constraints": [e["id"] for e in entries if e.get("kind") == "convention"],
            "open_questions": [" ".join(str(q.get("question") or "").split())[:300] for q in spec.get("open_questions") or [] if isinstance(q, dict)],
            "open_assumptions": open_assumptions(spec.get("resolved_questions")),
            "invented_defaults": invented_defaults(spec), "invented_tolerances": invented_tolerances(design, words), "readings": readings(design, words)}


def folder(run_dir: Path) -> Path:
    return Path(run_dir) / "requirements"


def write(run_dir: Path, design: Path, spec: dict) -> dict[str, Any]:
    rec = build(design, spec)
    folder(run_dir).mkdir(parents=True, exist_ok=True)
    (folder(run_dir) / "record.json").write_text(json.dumps(rec, indent=1) + "\n")
    (folder(run_dir) / "record.html").write_text(_html(rec))
    return rec


def load(run_dir: Path) -> dict | None:
    try:
        return json.loads((folder(run_dir) / "record.json").read_text())
    except (OSError, ValueError):
        return None


def open_counts(rec: dict) -> dict[str, int]:
    return {"high_risk_assumptions": len(rec.get("open_assumptions") or []), "invented_defaults": len(rec["invented_defaults"]), "invented_tolerances": len(rec["invented_tolerances"]),
            "open_readings": sum(not r["settled"] for r in rec["readings"])}


def section_html(run_dir: Path) -> str:
    """For the review pages, which the roles can read: counts and where the record is, nothing of the bench."""
    rec = load(run_dir)
    if rec is None:
        return ""
    c = open_counts(rec)
    return (f"<h2>Open until you accept it</h2><p>{c['high_risk_assumptions']} high-risk question(s) rest on an assumption. {c['invented_defaults']} default(s) nobody answered, {c['invented_tolerances']} tolerance(s) the request "
            f"does not give, {c['open_readings']} reading(s) a role chose. {len(rec['nice'])} statement(s) read as nice-to-have, {len(rec['excluded'])} as "
            f"excluded. The list: <code>{html.escape(str(folder(run_dir) / 'record.html'))}</code></p>")


def judge_file(design: Path, words: str) -> str:
    """The open readings, for the judge's read of the design ("" when there is none)."""
    rows = [f"- {r['text']}" for r in readings(design, words) if not r["settled"]]
    if not rows:
        return ""
    return ("Points where one of the agent's own roles says it chose a reading. Each is OPEN: the RTL and the reference model agreeing does not "
            "settle it. Judge each against the customer's words.\n" + "\n".join(rows) + "\n")


def _html(rec: dict) -> str:
    def block(title: str, rows: list[str]) -> str:
        return f"<h2>{title}</h2>" + ("<ul>" + "".join(f"<li>{html.escape(r)}</li>" for r in rows) + "</ul>" if rows else "<p>None.</p>")
    return ("<!doctype html><meta charset=\"utf-8\"><title>Requirements record</title><h1>Requirements record</h1>"
            + block("High-risk questions that rest on an assumption", [f"{q['question']} Used: {q['value']}" + (f" (not settled: {q['unsettled']})" if q.get("unsettled") else "")
                                                                    + (f" ({QUOTE_REFUSED})" if q.get("quote_refused") else "")
                                                                    for q in rec.get("open_assumptions") or []])
            + block("Defaults nobody answered (the agent's own values)", [f"{q['question']} Used: {q['value']}" + (f" ({QUOTE_REFUSED})" if q.get("quote_refused") else "")
                                                                             for q in rec["invented_defaults"]])
            + block("Tolerances in the bench that the request does not give", [f"{t['name']} = {t['value']} ({t['file']} line {t['line']}): is this acceptable?"
                                                                              for t in rec["invented_tolerances"]])
            + block("Readings a role chose", [f"{r['text']} ({r['file']} line {r['line']})" + (": settled by your words" if r["settled"] else ": OPEN")
                                              for r in rec["readings"]])
            + block("Open questions", rec["open_questions"]) + block("Must-have statements", rec["must"]) + block("Nice-to-have statements", rec["nice"])
            + block("Excluded", rec["excluded"]) + block("Constraints", rec["constraints"]))
