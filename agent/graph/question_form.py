"""Brief 464: a second form for an interview question, easier for a person to answer. Switch ``--question-form on`` (``Config.question_form``),
**off by default**: off, nothing here runs and every prompt, question and record is as before (docs/question_form.md).

On, one model call a question (:func:`make`) rewrites what the Clarifier asked: one point, short; the choices where they can be listed, one of them
suggested; where each stated fact comes from; and a small drawing for a question of timing, sequence or place. Code owns the rest:

- :func:`check` refuses a form that breaks a rule. A refused form is not repaired: the question is put as it was written.
- :func:`sourced` decides the sources. "you said" stands only on words that are in the request; anything else becomes "our guess".
- the last line, "none of these: write what you want", is added here and cannot be left out.
- :func:`svg` draws from a small description (:mod:`agent.graph.question_drawing`); no model writes SVG.

The question of record keeps the Clarifier's text (the harness finds its questions by it); the form shown and the answer are recorded beside it."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Callable

from agent.core.prompts import load as _p
from agent.graph import question_drawing as D
from agent.graph.interview import (ASYNC_RESET_SEEN, CLOCK_RELATION_SEEN, DMA_QUESTIONS, MTBF_SEEN, NOT_SPECIFIED, PROTOCOL_QUESTIONS, PULSE_SEEN,
                                   RESET_MODEL_SEEN, RESET_STYLE_SEEN, TARGET_SEEN, Question, is_register_question)
from flow.shell_params import SHELL_PARAMETERS

PROMPT = "graph/interview/question_form"
RECORD = "question_forms.json"
NONE = "none of these: write what you want"
LETTERS = "ABCDE"
MAX_ASK, MAX_CHOICE, MAX_REASON, MAX_POINTS = 25, 30, 14, 2
YOU, STANDARD, GUESS = "you said", "standard", "our guess"
_TOKEN = re.compile(r"(?<![\w.])(?:0x[0-9a-fA-F]+|\d[\d_]*(?:\.\d+)?|[A-Za-z]\w*_\w+|[A-Z]{3,}[A-Z0-9]*)(?![\w])")
_UNIT = re.compile(r"(?i)(?<![\w.])(\d[\d_.]*)(?=(?:[munp]?s|[kmg]?hz|m?v|bits?|bytes?)\b)")


def on(cfg: Any) -> bool:
    return getattr(cfg, "question_form", "off") == "on"


def _words(t: str) -> int:
    return len(str(t or "").split())


def _flat(t: Any) -> str:
    return " ".join(re.findall(r"\w+|[^\w\s]", _UNIT.sub(r"\1 ", str(t or "")).lower().replace("\u2019", "'")))


#: a reason that only says the request is silent is no reason to prefer a choice
_SILENT = re.compile(r"(?i)^\W*(?:the |your )?(?:request|you|it|not)\b[^,;.]*?\b(?:not|no|n't|only|nothing|silent|never|stated|given)\b[^,;]*$")


def rewritable(text: str) -> bool:
    """A question the harness does not read back by its words. The register map is a table, not a choice; the standing questions about resets, clocks,
    targets, protocols, data movement, the lab and the shell's own parameters have answers that code reads (``apply_*_answer``,
    ``flow.shell_params.asked_for``), so they are put as they are."""
    return not (is_register_question(text) or any(re.search(p, text) for p in (RESET_MODEL_SEEN, ASYNC_RESET_SEEN, RESET_STYLE_SEEN, TARGET_SEEN, MTBF_SEEN,
                                                                             PULSE_SEEN, CLOCK_RELATION_SEEN))
                or "[lab:" in text or any(p in text for p in SHELL_PARAMETERS)
                or text in {q.text for q in (*PROTOCOL_QUESTIONS, *DMA_QUESTIONS)})


# ---- the two standing questions that every run asks: a fixed form, no model call ----------------------------------------------------------------
_PROFILES = {"prototype": "the quickest answer: directed tests only, no coverage and no proofs", "standard": "random tests, coverage and bounded proofs",
             "thorough": "the same, plus checks of the built netlist and more random runs", "ip_release": "what a library 'verified' label needs",
             "high_dependability": "protection structures, tested by injected faults", "low_latency": "the usual checks, plus a latency budget"}


def fixed(text: str, default: str) -> dict[str, Any] | None:
    """The short form of the verification-profile and production-build questions; ``value`` is the word their readers look for."""
    from agent.graph.assurance import SECURITY_QUESTION
    if text.startswith("Which verification profile"):
        names = [default, *(n for n in ("standard", "prototype", "thorough") if n != default)] if default in _PROFILES else ["standard", "prototype", "thorough"]
        ask, rows, why = "How thoroughly should this design be checked?", [(n, n, _PROFILES[n]) for n in names], "it suits what the request describes"
    elif text.startswith(SECURITY_QUESTION):
        rows = [("no", "No", "the design can be read back and debugged"), ("yes", "Yes", "read-back and the debug port are off; you alone hold any key")]
        rows = rows if default != "yes" else rows[::-1]
        ask, why = "Must this build be hard to copy, read back or debug?", "nothing in the request asks for it" if default != "yes" else "the request points to it"
    else:
        return None
    return {"points": [{"ask": ask, "kind": "choices", "choices": [{"text": t, "see": s, "value": v} for v, t, s in rows], "suggested": 0, "reason": why, "basis": {"source": GUESS},
                        "states": [], "drawing": None}], "fixed": True}


# ---- the model's reply: checked, then its sources settled by code --------------------------------------------------------------------------------
def check(form: Any) -> list[str]:
    """What is wrong with the reply; [] when it may be shown."""
    pts = form.get("points") if isinstance(form, dict) else None
    if not isinstance(pts, list) or not 1 <= len(pts) <= MAX_POINTS or not all(isinstance(p, dict) for p in pts):
        return [f"points must be a list of 1 to {MAX_POINTS}"]
    bad: list[str] = []
    for n, p in enumerate(pts, 1):
        ask = p.get("ask")
        if not isinstance(ask, str) or not ask.strip().endswith("?") or ask.count("?") != 1 or "\n" in ask:
            bad.append(f"point {n}: ask is one question that ends with a question mark")
            continue
        if _words(ask) > MAX_ASK:
            bad.append(f"point {n}: ask has {_words(ask)} words, at most {MAX_ASK}")
        ch, kind = p.get("choices") or [], p.get("kind")
        if kind == "choices":
            if not isinstance(ch, list) or not 2 <= len(ch) <= 4 or not all(isinstance(c, dict) and all(isinstance(c.get(k), str) and c[k].strip() and "\n" not in c[k]
                                                                                                         for k in ("text", "see")) for c in ch):
                bad.append(f"point {n}: 2 to 4 choices, each with one line of text and of what is seen")
                continue
            if any(_words(c["text"]) + _words(c["see"]) > MAX_CHOICE for c in ch):
                bad.append(f"point {n}: a choice has more than {MAX_CHOICE} words")
            if len({_flat(c["text"]) for c in ch}) < len(ch):
                bad.append(f"point {n}: two choices are the same")
            if any(re.match(r"(?i)\W*(none of (these|the above)|other|something else)\b", c["text"]) for c in ch):
                bad.append(f"point {n}: 'none of these' is added by code")
            s = p.get("suggested")
            if s is None:
                pass
            elif type(s) is not int or not 0 <= s < len(ch):
                bad.append(f"point {n}: suggested is the position of one choice, or null")
            elif not isinstance(p.get("reason"), str) or not p["reason"].strip() or _words(p["reason"]) > MAX_REASON:
                bad.append(f"point {n}: a reason of at most {MAX_REASON} words")
        elif kind == "open":
            if ch:
                bad.append(f"point {n}: an open question has no choices")
            if not isinstance(p.get("why"), str) or not p["why"].strip():
                bad.append(f"point {n}: say why the choices cannot be listed")
        else:
            bad.append(f"point {n}: kind is choices or open")
        st = p.get("states") or []
        if not isinstance(st, list) or not all(isinstance(x, dict) and isinstance(x.get("fact"), str) and x["fact"].strip() for x in st):
            bad.append(f"point {n}: states is a list of facts with a source")
    return bad


def _named(t: str) -> list[str]:
    """The numbers and the signal or register names in a text."""
    return list(dict.fromkeys(_TOKEN.findall(_UNIT.sub(r"\1 ", t))))


def sourced(point: dict[str, Any], request: str) -> list[dict[str, str]]:
    """The facts the point rests on, each with the source code allows it: "you said" only with a quote of three words or more that is in the request
    and holds every number and name of the fact; a standard only by name, and marked as not looked up; everything else, and every number or name in the question or
    in the reason for the suggestion that is neither in the request nor
    covered by a listed fact, is "our guess"."""
    req, out = f" {_flat(request)} ", []
    for x in point.get("states") or []:
        src, quote, name = x.get("source"), _flat(x.get("quote")), " ".join(str(x.get("name") or "").split())[:80]
        if src == YOU and _words(re.sub(r"[^\w ]", " ", quote)) >= 3 and f" {quote} " in req and all(f" {_flat(t)} " in f" {quote} " for t in _named(x["fact"])):
            out.append({"fact": x["fact"].strip(), "source": YOU, "quote": " ".join(str(x["quote"]).split())})
        elif src == STANDARD and re.search(r"[A-Za-z0-9]{2}", name):
            out.append({"fact": x["fact"].strip(), "source": STANDARD, "name": name})
        else:
            out.append({"fact": x["fact"].strip(), "source": GUESS})
    offered = " ".join(f"{c['text']} {c['see']}" for c in point.get("choices") or [])      # a number of a choice is a proposal, not something taken as given
    covered = f" {_flat(' '.join(o['fact'] for o in out))} "
    for t in _named(f"{point['ask']} {' '.join(x for x in _named(point.get('reason') or '') if f' {_flat(x)} ' not in f' {_flat(offered)} ')}"):
        if f" {_flat(t)} " not in req and f" {_flat(t)} " not in covered:
            out.append({"fact": t, "source": GUESS})
    return out


def suggestion(p: dict[str, Any], request: str) -> dict[str, Any]:
    """The suggested choice with its reason and where that comes from, by the rules of :func:`sourced`; none at all when the only reason is that the
    request is silent. A suggestion never looks like a fact."""
    why = " ".join(str(p.get("reason") or "").split())
    if p.get("suggested") is None or not why or _SILENT.search(why):
        return {"suggested": None, "reason": "", "basis": None}
    b = p.get("basis") if isinstance(p.get("basis"), dict) else {}
    src = sourced({"ask": "", "states": [{**b, "fact": why}]}, request)[0]
    return {"suggested": p["suggested"], "reason": why, "basis": {k: v for k, v in src.items() if k != "fact"}}


def settle(form: dict[str, Any], request: str) -> dict[str, Any]:
    """A checked reply in the shape that is shown and recorded: only the known fields, the sources by :func:`sourced`, a drawing only if it can be drawn."""
    pts = []
    for p in form["points"]:
        q: dict[str, Any] = {"ask": " ".join(p["ask"].split()), "kind": p["kind"], "states": sourced(p, request)}
        if p["kind"] == "choices":
            q |= {"choices": [{k: " ".join(c[k].split()) for k in ("text", "see")} for c in p["choices"]], **suggestion(p, request)}
        else:
            q["why"] = " ".join(p["why"].split())
        d = p.get("drawing")
        q["drawing"] = d if d and not D.problems(d) else None
        pts.append(q)
    left = form.get("left_out")
    return {"points": pts, **({"left_out": " ".join(left.split())[:200]} if isinstance(left, str) and left.strip() else {})}


def make(q: Question, request: str, llm: Callable[[str, str], str]) -> tuple[dict[str, Any] | None, list[str]]:
    """(the form, []) or (None, why the question is put as it was written). One call at most."""
    if (f := fixed(q.text, q.default)) is not None:
        return {**f, "default": q.default}, []
    if not rewritable(q.text):
        return None, ["not rewritten: the harness reads this answer, or it is a table"]
    try:
        reply = llm(_p(PROMPT), json.dumps({"request": request, "question": q.text, "default": q.default, "reason": q.reason}))
        m = re.search(r"\{.*\}", reply, re.S)
        form = json.loads(m.group()) if m else None
    except ValueError as e:
        return None, [f"no usable reply: {type(e).__name__} {str(e)[:60]}"]
    bad = check(form)
    return (None, bad) if bad else ({**settle(form, request), "default": q.default}, [])


def cached(run_dir: Path, q: Question, request: str, llm: Callable[[str, str], str]) -> dict[str, Any] | None:
    """:func:`make`, once per question in a run. An interview with a person is replayed from its start after every answer, so the form shown must be the
    one on file, not a new one."""
    f = Path(run_dir) / RECORD
    try:
        rec = json.loads(f.read_text())
    except (OSError, ValueError):
        rec = {}
    key = hashlib.sha256(json.dumps([q.text, q.default]).encode()).hexdigest()[:16]
    if key not in rec:
        form, why = make(q, request, llm)
        rec[key] = {"question": q.text, "form": form, **({"kept_as_written": why} if why else {})}
        f.write_text(json.dumps(rec, indent=1) + "\n")
    return rec[key]["form"]


# ---- shown, answered ------------------------------------------------------------------------------------------------------------------------------
def source_text(s: dict[str, str]) -> str:
    if s["source"] == YOU:
        return f'{s["fact"]} (you said: "{s["quote"]}")'
    return f"{s['fact']} ({'from ' + s['name'] + ', as we remember it: not looked up' if s['source'] == STANDARD else GUESS})"


def suggested_text(p: dict[str, Any]) -> str:
    b, why = p.get("basis") or {"source": GUESS}, p["reason"].rstrip(".")
    if b["source"] == YOU:
        return f'suggested, because you said "{b["quote"]}": {why}'
    return f"suggested from {b['name']}, as we remember it, not looked up: {why}" if b["source"] == STANDARD else f"{GUESS}: {why}"


def shown(p: dict[str, Any], left_out: str | None = None) -> str:
    """The point as plain text; ``left_out`` names what the question also held and is not asked."""
    out = [p["ask"]]
    out += [f"  Taken as given: {source_text(s)}" for s in p["states"]]
    for i, c in enumerate(p.get("choices") or []):
        out.append(f"  {LETTERS[i]}. {c['text'].rstrip('.')}. You would see: {c['see'].rstrip('.')}." + (f" ({suggested_text(p)})" if i == p["suggested"] else ""))
    if p["kind"] == "choices":
        out.append(f"  {LETTERS[len(p['choices'])]}. {NONE}")
    if left_out:
        out.append(f"  Not asked here, the agent will assume it: {left_out}")
    return "\n".join(out)


def _default(form: dict[str, Any], p: dict[str, Any]) -> str:
    """What stands if the point is not answered: the suggested choice, else the default the Clarifier proposed (for the whole question)."""
    if p["kind"] == "choices" and p["suggested"] is not None:
        c = p["choices"][p["suggested"]]
        return c.get("value") or c["text"]
    return form["default"] if len(form["points"]) == 1 else f"as proposed for the whole question ({form['default']})"


def standing(form: dict[str, Any]) -> str:
    """The default of the whole question as the form showed it: what is recorded when nobody answers or the default is accepted."""
    pts = form["points"]
    text = _default(form, pts[0]) if len(pts) == 1 else "\n".join(f"{p['ask']} {_default(form, p)}" for p in pts)
    return text + (f"\nNot asked, assumed: {form['left_out']}" if form.get("left_out") else "")


def resolve(p: dict[str, Any], answer: str) -> str:
    """The reply in full words. A letter counts only alone, before a mark or before a note in brackets (``B``, ``(b)``, ``B: ...``, ``B, but ...``):
    "A write is ignored" is not choice A."""
    a = " ".join(str(answer).split())
    if p["kind"] != "choices" or a.lower() == NOT_SPECIFIED:
        return a
    n = len(p["choices"])
    several = re.fullmatch(r"\(?[A-Ea-e]\)?(?:\s*(?:,|/|and|or|\+|&)\s*\(?[A-Ea-e]\)?)+", a)
    if several:
        ids = [LETTERS.index(x.upper()) for x in re.findall(r"\b[A-Ea-e]\b", a)]
        return "; also: ".join(p["choices"][i]["text"].rstrip(".") for i in ids) if all(i < n for i in ids) else f"Unclear reply: {a}"
    m = re.match(r"^\(?([A-Ea-e])(?:\)|[.:,;](?=\s|$)|\s*[-\u2013\u2014](?=\s)|\s+(?=\([^()]*\)$)|$)\s*(.*)$", a)
    i = LETTERS.index(m.group(1).upper()) if m else -1
    if not m or i > n:
        return a
    rest = m.group(2).strip()
    if i == n:
        said = re.sub(r"(?i)^none of these\s*(?::|\.|,|$)?\s*(?:write what you want\s*[:.]?)?\s*", "", rest)
        if said and said.lower().rstrip(".") != NOT_SPECIFIED:
            return said
        named = "" if "value" in p["choices"][0] else " (" + "; ".join(c["text"].rstrip(".") for c in p["choices"]) + ")"      # a reader of values must not find one here
        return f"None of the choices offered{named}. What is wanted instead was not said."
    c = p["choices"][i]
    if "value" in c:
        return c["value"]
    text = c["text"].rstrip(".")
    rest = re.sub(rf"(?i)^{re.escape(text)}\s*[.:;,]?\s*", "", rest)            # a reply often repeats the choice after its letter
    if m2 := re.fullmatch(r"\(([^()]*)\)", rest):
        rest = m2.group(1)
    repeats = f" {_flat(rest).rstrip(' .')} " in f" {_flat('You would see: ' + c['see'])} "
    return c["text"] + ("" if not rest or repeats else f" ({rest})")


def _offered(form: dict[str, Any], p: dict[str, Any]) -> str:
    """The default told to whoever answers: "" where the form suggests nothing."""
    return "" if p["kind"] == "choices" and p["suggested"] is None else _default(form, p)


def ask_points(form: dict[str, Any], put: Callable[[dict[str, Any], str, str], str]) -> tuple[str, str | None]:
    """Put each point with ``put(point, text, its default) -> reply``. (the answer of record, what was left to a default or not asked, or None);
    the answer is ``not specified`` when no point was answered."""
    pts, left = form["points"], form.get("left_out")
    got = []
    for k, p in enumerate(pts, 1):
        d = _default(form, p)
        got.append((p, d, resolve(p, put(p, shown(p, left if k == len(pts) else None), _offered(form, p)))))
    open_ = [p["ask"] for p, _d, a in got if a.lower() == NOT_SPECIFIED]
    if len(open_) == len(got):
        return NOT_SPECIFIED, None
    if len(got) == 1:                                    # the question of record says what was asked
        lines = [got[0][2]]
    else:
        lines = [f"{p['ask']} {a}" if a.lower() != NOT_SPECIFIED else f"{p['ask']} Not answered; still an assumption: {d}" for p, d, a in got]
    if left:
        lines.append(f"Not asked, still an assumption: {left}")
        open_.append(left)
    return "\n".join(lines), " ".join(open_) or None


def for_run(rt: Any, q: Question) -> dict[str, Any] | None:
    """The form of one question in a run, on file in the run folder. A model call that fails leaves the question as it was written and says so on
    file; a prompt that is not in the pinned set stops the run, as every missing prompt does."""
    from agent.core.prompts import PromptUnavailable
    md = Path(rt.design) / "spec.md"

    def llm(system: str, user: str) -> str:
        try:
            ask = getattr(rt, "question_form_llm", None) or rt.resolver.text("interpret", label="question_form", on_reply=rt.meter.add)
            return ask(system, user)
        except PromptUnavailable:
            raise
        except Exception as e:      # noqa: BLE001 - a timeout, no login, a budget: the question can still be asked
            raise ValueError(type(e).__name__) from e
    return cached(rt.run_dir, q, md.read_text(errors="replace") if md.is_file() else "", llm)


def ask_person(q: Question, put: Callable[..., Any]) -> tuple[Any, str | None]:
    """Put each point to a person with ``put(q, text, default, form=..., drawing=...)``. (their answers in one reply, or their waiver when they waive
    every point; the points they left open or None)."""
    from agent.graph.requirements import waiver_from_human
    raw: list[Any] = []

    def one(p: dict[str, Any], text: str, default: str) -> str:
        a = put(q, text, default, form=p, **({"drawing": D.svg(p["drawing"])} if p.get("drawing") else {}))
        raw.append(a)
        if waiver_from_human(a, q) is not None:
            if not default and not (isinstance(a, dict) and a.get("value")):       # nothing was suggested, so nothing was accepted
                raw[-1] = NOT_SPECIFIED
                return NOT_SPECIFIED
            return f"{(a.get('value') if isinstance(a, dict) else None) or default} (default accepted)"
        return str((a.get("answer") if isinstance(a, dict) else a) or NOT_SPECIFIED)
    answer, open_ = ask_points(q.form or {}, one)
    return (raw[0], None) if all(waiver_from_human(a, q) is not None for a in raw) else (answer, open_)


class Formed:
    """An answerer that is shown the form in place of the question."""

    def __init__(self, who: Any, form: dict[str, Any]):
        self._who, self._form, self.name = who, form, who.name
        self.unsettled: str | None = None

    def answer(self, q: Question) -> tuple[str, str | None]:
        quotes: list[str] = []
        parts: list[str] = []

        def put(_p: dict[str, Any], text: str, default: str) -> str:
            a, ev = self._who.answer(Question(id=q.id, text=text, default=default, reason=q.reason))
            quotes.extend([ev] if ev else [])
            parts.extend([u] if (u := getattr(self._who, "unsettled", None)) else [])      # brief 407: the part the customer said is not settled
            return a
        a, open_ = ask_points(self._form, put)
        self.unsettled = " ".join([*parts, *([open_] if open_ else [])]) or None
        return a, "\n".join(quotes) or None
