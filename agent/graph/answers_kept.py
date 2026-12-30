"""Brief 440 (fault P): code owns the customer's answers.

The answers of record lived only in ``spec.yaml`` ``resolved_questions``, a file the Clarifier writes whole on each visit. A later write dropped them
(live checks r3 to r6): the register-map question was asked again and its answer recorded twice, and the Modeller, the Verifier and the Designer read a
specification without most of what the customer had said.

- :func:`keep` writes every interview's questions to ``<run>/answers_kept.json``, which no role can reach (it is outside the design directory).
- :func:`put_back` runs at the clarify gate, after every write of ``spec.yaml`` by the Clarifier: an answer that is missing or changed is put back, once.
- :func:`settled` gives the interview the questions the customer has already answered; it takes the recorded answer and does not ask again.
- :func:`note` is added to the request of the Clarifier, the Modeller, the Verifier and the Designer: the request and the answers, word for word. It is a
  change of method (the Modeller and the Verifier were never given the customer's text), so it has its own setting, ``--answers-note on``, **off by default**
  (brief 444): off, every role's request is as before brief 440.

Switch ``answers_kept`` (``--switch-off answers_kept``): off, nothing here writes, reads or adds anything. Never raises into a run."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from agent.graph import switches
from agent.graph.interview import apply_register_answer

RECORD = "answers_kept.json"
SCHEMA = "fpga-design-agent/answers-kept/v1"
#: the roles whose request carries the note. Not in it: the spec oracle (it holds the answers' source), the judge's readers and the independent check (each is
#: given one statement and nothing else on purpose) and the firmware writer of ``roles.EXTRA_ROLES`` (it reads the requirements report).
ROLES = ("clarify", "model", "tests", "rtl")
#: an answer the customer gave (or a default the user accepted on the record); a default nobody answered may be asked again
SETTLED = ("answered", "waived")
HEAD = "\n\nThe customer's request and answers, word for word, put here by the harness from its own record (not from spec.yaml).\n"


def on(cfg: Any) -> bool:
    return switches.on(cfg, "answers_kept")


def entry(q: dict[str, Any]) -> dict[str, Any]:
    """One interview question (``Interview.summary()``) in the shape ``Interview.resolve_into`` writes to ``resolved_questions``."""
    return {"question": q.get("text"), "answer": q.get("answer"), "status": q.get("status"), "by": q.get("by"), "default_reason": q.get("reason"),
            "risk": q.get("risk"), **({"unsettled": q["unsettled"], "default": q.get("default")} if q.get("unsettled") else {}),
            **({"quote_refused": True} if q.get("quote_refused") else {}),
            **{k: q[k] for k in ("means", "dont_care", "pick", "replaces") if q.get(k)},                 # brief 487
            **({"waiver": q["waiver"]} if q.get("waiver") else {})}


def merge(record: list[dict[str, Any]], questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The record with an interview's questions added, one entry per question text, in the order first asked. A later answer to the same question replaces the
    earlier one, except that a default never replaces what the customer answered. An unresolved question is not an answer."""
    out = [dict(r) for r in record]
    for q in questions:
        if q.get("status") in (None, "open", "unresolved") or not q.get("text"):
            continue
        new = entry(q)
        at = next((i for i, r in enumerate(out) if r.get("question") == new["question"]), None)
        if at is None:
            out.append(new)
        elif not (out[at].get("status") in SETTLED and new["status"] not in SETTLED):
            out[at] = new
    return out


def load(run_dir: Any) -> list[dict[str, Any]]:
    """The record of a run; [] when there is none, it cannot be read, or the caller has no run folder (a unit test's stand-in runtime)."""
    try:
        return list(json.loads((Path(run_dir) / RECORD).read_text()).get("answers") or [])
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def restore(spec: dict[str, Any], record: list[dict[str, Any]], own: set[str] = frozenset()) -> tuple[dict[str, Any], list[str]]:
    """``spec`` with every answer of the customer (``SETTLED``) in ``resolved_questions`` once, as recorded, and the questions put back (missing, changed or
    repeated). A default nobody answered is not put back, since the interview may ask it again, but for those named in ``own`` (brief 501: the choices that the
    short questions listed as the agent's own; nobody is asked again): one that is gone, and not open again, comes back. With nothing to put back the same object is returned."""
    res = list(spec.get("resolved_questions") or [])
    back: list[str] = []
    for r in record:
        text = r.get("question")
        if r.get("status") not in SETTLED:
            if text in own and r.get("status") == "defaulted" and not any(isinstance(x, dict) and x.get("question") == text for x in [*res, *(spec.get("open_questions") or [])]):
                res.append(dict(r))
                back.append(str(text))
            continue
        at = [i for i, x in enumerate(res) if isinstance(x, dict) and x.get("question") == text]
        if len(at) == 1 and (res[at[0]].get("answer"), res[at[0]].get("status")) == (r.get("answer"), r.get("status")):
            continue
        if at:
            res[at[0]] = dict(r)
            res = [x for i, x in enumerate(res) if i not in at[1:]]
        else:
            res.append(dict(r))
        back.append(str(text))
    if not back:
        return spec, []
    return {**spec, "resolved_questions": res}, back


def once(cfg: Any, spec: dict[str, Any]) -> dict[str, Any]:
    """After the interview has written its questions: one ``resolved_questions`` entry per question and answer, the latest, at the place of the first. Two
    answers to one question text both stay (``links.lost_answers`` looks for each), and an entry without a question is left as it is."""
    if not on(cfg):
        return spec
    res = spec.get("resolved_questions") or []
    keys = [(repr(x["question"]), repr(x.get("answer"))) if isinstance(x, dict) and "question" in x else None for x in res]
    last = {k: x for k, x in zip(keys, res) if k}
    out = [x if k is None else last.pop(k) for k, x in zip(keys, res) if k is None or k in last]
    return spec if len(out) == len(res) else {**spec, "resolved_questions": out}


def settled(rt: Any) -> dict[str, dict[str, Any]]:
    """Question text -> its recorded entry, for the questions the customer has answered. Empty with the switch off."""
    if not on(rt.cfg):
        return {}
    return {str(r.get("question")): r for r in load(getattr(rt, "run_dir", None)) if r.get("status") in SETTLED}


def keep(rt: Any, questions: list[dict[str, Any]]) -> None:
    """An interview has ended: its questions join the record."""
    from agent.graph.run import log_routing_event
    if not on(rt.cfg) or getattr(rt, "run_dir", None) is None:
        return
    try:
        was = load(rt.run_dir)
        now = merge(was, questions)
        if now != was:
            (Path(rt.run_dir) / RECORD).write_text(json.dumps({"schema": SCHEMA, "answers": now}, indent=1) + "\n")
            log_routing_event(rt, "answers_kept", answers=len(now), added=len(now) - len(was))
    except Exception as e:      # noqa: BLE001 - a record that cannot be written is reported, the run goes on as before the mend
        log_routing_event(rt, "answers_kept_error", error=f"{type(e).__name__}: {e}"[:300])


def put_back(rt: Any, spec: dict[str, Any]) -> dict[str, Any]:
    """The clarify gate has read a valid ``spec.yaml``: the answers the write lost are put back into the file and into the returned spec."""
    from agent.graph.run import log_routing_event
    if not on(rt.cfg):
        return spec
    try:
        from agent.graph import ask_form
        new, back = restore(spec, load(getattr(rt, "run_dir", None)), ask_form.own_lines(rt))
        if back:
            new = apply_register_answer(new)         # the write that lost the answers may have moved the map: the answered one stands, as when it was asked again
            (Path(rt.design) / "spec.yaml").write_text(yaml.safe_dump(new, sort_keys=False))
            log_routing_event(rt, "answers_put_back", count=len(back), questions=[b[:120] for b in back])
        return new
    except Exception as e:      # noqa: BLE001
        log_routing_event(rt, "answers_kept_error", error=f"{type(e).__name__}: {e}"[:300])
        return spec


def text(request: str, record: list[dict[str, Any]]) -> str:
    """The note itself: the request as written, then each answered question with its answer as given. "" with no answer on record."""
    got = [r for r in record if r.get("status") in SETTLED and r.get("answer") is not None]
    if not got:
        return ""
    lines = [HEAD, "Request:\n", request.rstrip("\n"), "\n\nAnswers:"]
    for r in got:
        lines.append(f"\nQuestion: {r.get('question')}\nAnswer ({r.get('by') or 'customer'}): {r.get('answer')}\n")
    return "".join(lines)


def note(rt: Any, role: str) -> str:
    """What ``run_role`` adds to the request of ``role``. "" unless ``--answers-note on``; "" with the switch off, for another role, or with no answer on
    record."""
    try:
        if getattr(rt.cfg, "answers_note", "off") != "on" or role not in ROLES or not on(rt.cfg):
            return ""
        record = load(getattr(rt, "run_dir", None))
        md = Path(rt.design) / "spec.md"
        return text(md.read_text(errors="replace") if md.is_file() else "", record) if record else ""
    except Exception:           # noqa: BLE001
        return ""
