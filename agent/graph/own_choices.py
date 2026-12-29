"""``--claims choices`` (brief 492, docs/customer_pages.md, "The agent's own choices"): does something the agent chose for itself undercut something the customer said?

When the interview has ended and the specification stands, each choice of the agent's own (a default that nobody answered, also where the reply was "not specified"; a value of
the second round; an assumption of the specification) is held against the request and every answer: is there a situation in which both cannot hold? A finding quotes the
customer and names the situation; code checks that the quote is his, and a second, fresh reader must agree. Then:

- a value that fits all of his words takes the place of the old one in the records, and the writer of the specification is told, once in a run;
- with no such value, or where code reads the answer to that question, or when too few visits are left to carry it through, the point goes to page 1 under "Needs your decision".

An answer of the customer's is never changed, and nothing here stops a run: the one failing line it can cause is given only while two further visits are left. What the writer of
page 1 assumes on its own is held against the words in the same way, and can only become a decision."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

import yaml

from agent.core.prompts import load as _p
from agent.graph import answers_kept, claims
from agent.graph.fault_step import sha

FIND, CONFIRM = claims.PROMPTS["choices"]
PREFIX = "own choice: "
Ask = Callable[[str, str, str], str]


def _flat(s: Any) -> str:
    return " ".join(str(s if s is not None else "").split())


def choices_of(rt: Any, spec: dict[str, Any]) -> list[dict[str, Any]]:
    """What the agent settled itself: ``{"question", "value", "kind", "code"}`` (``code``: code reads the answer, so its value is not ours to reword). How a requirement is
    proven is left out: it is no behaviour of the design."""
    from agent.graph import ask_form
    proof = _p("graph/run/interview_4").split("{")[0]
    record = answers_kept.load(rt.run_dir)
    record += [q for q in spec.get("resolved_questions") or [] if isinstance(q, dict) and q.get("question") not in {r.get("question") for r in record}]
    out = []
    for q in record:
        text, settled = str(q.get("question") or ""), q.get("status") in answers_kept.SETTLED
        value = q.get("default") if settled and q.get("unsettled") else None if settled else q.get("answer")
        if not text or not _flat(value) or (proof and text.startswith(proof)):
            continue
        out.append({"question": text, "value": _flat(value), "kind": "open part" if settled else "default",
                    "code": ask_form.code_form({"question": text, "default": q.get("default") or q.get("answer"), "reason": q.get("default_reason")}, spec) is not None})
    for a in spec.get("assumptions") or []:
        t = _flat(a.get("assumption") if isinstance(a, dict) else a)
        if t:
            out.append({"question": "", "value": t, "kind": "assumption", "code": False})
    return out


def _say(c: dict[str, Any]) -> str:
    return f"{_flat(c['question'])} -> {c['value']}" if c["question"] else c["value"]


def compare(choices: list[dict[str, Any]], ws: list[dict], ask: Ask, tag: str) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """``(findings, what became of the proposed ones)``. A finding: ``{"choice": index, "quote", "ref", "situation", "value" (a value that fits, or None)}``, at most one for a choice."""
    from agent.graph.customer_pages import where, words_text
    said = {"proposed": 0, "quote not the customer's": 0, "not confirmed": 0, "found": 0}
    if not choices:
        return [], said
    words = "# THE CUSTOMER'S WORDS\n\n" + words_text(ws)
    rows = claims.twice(ask, FIND, words + "\n\n# THE ENGINEER'S CHOICES\n\n" + "\n".join(f"{n}. {_say(c)}" for n, c in enumerate(choices, 1)), tag, "findings")
    said["proposed"] = len(rows)
    good = []
    for r in rows:
        n, quote = r.get("choice"), _flat(r.get("quote"))
        if type(n) is int and 1 <= n <= len(choices) and _flat(r.get("situation")) and (refs := where(ws, quote)):
            good.append({"choice": n - 1, "quote": quote, "ref": refs[0], "situation": _flat(r["situation"]), "value": _flat(r.get("value")) or None})
    said["quote not the customer's"] = len(rows) - len(good)
    if not good:
        return [], said
    listed = "\n\n".join(f"Claim {n}\n  choice: {_say(choices[g['choice']])}\n  the customer ({g['ref']}): \"{g['quote']}\"\n  situation: {g['situation']}\n  new value: {g['value'] or '(none)'}"
                         for n, g in enumerate(good, 1))
    checks = {x.get("claim"): x for x in claims.twice(ask, CONFIRM, words + "\n\n# CLAIMS\n\n" + listed, tag + "_confirm", "checks")}
    out: dict[int, dict[str, Any]] = {}
    for n, g in enumerate(good, 1):
        c = checks.get(n) or {}
        if c.get("both") != "no":
            said["not confirmed"] += 1
            continue
        g["value"] = g["value"] if c.get("fits") == "yes" else None
        old = out.get(g["choice"])
        if old is None or (old["value"] is None and g["value"]):
            out[g["choice"]] = g
    said["found"] = len(out)
    return list(out.values()), said


def _put(rt: Any, spec: dict[str, Any], c: dict[str, Any], f: dict[str, Any]) -> dict[str, Any]:
    """The new value in the place of the agent's old one, in the harness's record and in the specification. An entry that the customer answered keeps his answer."""
    note = {"was": c["value"], "quote": f["quote"], "ref": f["ref"], "situation": f["situation"]}

    def changed(q: Any) -> Any:
        if not isinstance(q, dict) or q.get("question") != c["question"]:
            return q
        if q.get("status") in answers_kept.SETTLED:
            return {**q, "default": f["value"], "changed": note} if q.get("unsettled") else q
        return {**q, "answer": f["value"], "changed": note}
    if c["kind"] == "assumption":
        rows = [({**a, "assumption": f["value"], "reason": f"It fits the customer's words: \"{f['quote']}\" ({f['ref']})."} if isinstance(a, dict) else f["value"])
                if _flat(a.get("assumption") if isinstance(a, dict) else a) == c["value"] else a for a in spec.get("assumptions") or []]
        return {**spec, "assumptions": rows}
    if kept := answers_kept.load(rt.run_dir):
        (Path(rt.run_dir) / answers_kept.RECORD).write_text(json.dumps({"schema": answers_kept.SCHEMA, "answers": [changed(q) for q in kept]}, indent=1) + "\n")
    return {**spec, "resolved_questions": [changed(q) for q in spec.get("resolved_questions") or []]}


def at_gate(rt: Any, spec: dict[str, Any], room: bool, ask: Ask) -> tuple[dict[str, Any], list[str]]:
    """The clarify gate, on a specification that would pass: ``(the specification as it now stands on disk, the failing lines)``. ``room``: two further visits are left, one to carry the value through and
    one should that go wrong.
    A choice is asked about once for the same customer's words, so a visit that changes nothing costs nothing."""
    from agent.graph.customer_pages import words
    from agent.graph.run import log_routing_event
    try:
        rec = claims.record_of(rt)
        mine = rec.setdefault("choices", {"asked": [], "rows": [], "told": False})
        ws = words(rt)
        base = sha(json.dumps([[w["ref"], w["text"]] for w in ws]))
        key = lambda c: sha(f"{base}|{c['question']}|{c['value']}")     # noqa: E731
        all_ = choices_of(rt, spec)
        now = {key(c) for c in all_}
        for r in mine["rows"]:
            if r["done"] == "value taken" and r["key"] in now:       # a later write put the old value back: the writer was told once, so it is the customer's to decide
                r["done"] = "decision"
        mine["rows"] = [r for r in mine["rows"] if r["done"] == "value taken" or r["key"] in now]           # a choice that is gone needs no decision
        new = [c for c in all_ if key(c) not in mine["asked"]]
        if not new:
            claims.keep_record(rt, rec)
            return spec, []
        found, counts = compare(new, ws, ask, f"own_choices_v{getattr(rt, 'visit', 0)}")
        lines = []
        for f in found:
            c = new[f["choice"]]
            take = bool(f["value"]) and not c["code"] and room and not mine["told"]
            row = {"key": key(c), "question": c["question"], "was": c["value"], **{k: f[k] for k in ("quote", "ref", "situation", "value")}, "done": "value taken" if take else "decision"}
            mine["rows"].append(row)
            if take:
                spec = _put(rt, spec, c, f)
                lines.append(f"{PREFIX}{_flat(c['question']) or 'an assumption'}: \"{c['value']}\" cannot hold together with the customer's words \"{f['quote']}\" ({f['ref']}). {f['situation']} "
                             f"The value is now: \"{f['value']}\" (already written into spec.yaml). Bring every requirement, assumption and example that rests on the old value into line with it.")
        mine["asked"] = sorted({*mine["asked"], *map(key, new)})
        if lines:
            mine["told"] = True
            (Path(rt.design) / "spec.yaml").write_text(yaml.safe_dump(spec, sort_keys=False))
        claims.keep_record(rt, rec)
        log_routing_event(rt, "own_choices", compared=len(new), **{k.replace(" ", "_").replace("'", ""): v for k, v in counts.items()}, changed=len(lines))
        return spec, lines
    except Exception as e:                                       # noqa: BLE001 (nothing here stops a run)
        log_routing_event(rt, "own_choices_error", error=f"{type(e).__name__}: {e}"[:300])
        return spec, []


def _decision(question: str, was: str, f: dict[str, Any]) -> dict[str, Any]:
    end = lambda s: _flat(s).rstrip(".")     # noqa: E731
    return {"kind": "decision", "source": "record", "quotes": [], "line": f"{end(question) + ('' if end(question).endswith('?') else '.') + ' ' if question else ''}The engineer took: {end(was)}. "
            f"But you said: \"{f['quote']}\" ({f['ref']}). {end(f['situation'])}.",
            "choices": [f"keep to your words: {end(f['value'])}" if f.get("value") else "keep to your words", f"keep what the engineer took: {end(was)}"]}


def on_page(rt: Any, rows: list[dict], ws: list[dict], ask: Ask, tag: str) -> list[dict]:
    """The rows of page 1 with the open findings among the decisions, and with what the page's own writer assumed held against the customer's words as well. An assumed row about
    a point that is now a decision goes; one whose value was changed says so."""
    from agent.graph.run import log_routing_event
    rec = claims.record_of(rt).get("choices") or {}
    open_ = [r for r in rec.get("rows") or [] if r["done"] == "decision"]
    taken = [r for r in rec.get("rows") or [] if r["done"] == "value taken" and r["question"]]
    out = [_decision(r["question"], r["was"], r) for r in open_]
    asked = {" ".join(str(r["question"]).split()) for r in open_ if r["question"]}
    mine = [x for x in rows if x["kind"] == "assumed" and x.get("source") == "writer"]
    clash: dict[int, dict] = {}
    try:
        got, _ = compare([{"question": x["line"], "value": _flat(x["value"])} for x in mine], ws, ask, tag)
        clash = {id(mine[f["choice"]]): f for f in got}
    except Exception as e:                                       # noqa: BLE001
        log_routing_event(rt, "own_choices_error", error=f"{type(e).__name__}: {e}"[:300])
    for x in rows:
        if f := clash.get(id(x)):
            out.append(_decision(x["line"], str(x["value"]), f))
        elif x["kind"] == "assumed" and x.get("source") == "record" and any(q.startswith(_flat(x["line"])) for q in asked):
            continue
        else:
            if x["kind"] == "assumed" and (r := next((r for r in taken if _flat(r["question"]).startswith(_flat(x["line"])) and _flat(x["value"]).startswith(_flat(r["value"]))), None)):
                x = {**x, "value": f"{x['value']} (Changed: \"{r['was'].rstrip('.')}\" did not fit your words \"{r['quote']}\", {r['ref']}.)"}
            out.append(x)
    return out
