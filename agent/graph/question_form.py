"""Brief 464: a second form for an interview question, easier for a person to answer. Switch ``--question-form on`` (``Config.question_form``),
**off by default**: off, nothing here runs and every prompt, question and record is as before (docs/question_form.md).

On, one model call an interview (:func:`prepare`) breaks what the Clarifier asked into small, definite statements that a person confirms or denies
("At level 16, one LED is lit." Yes / No, instead: ... / Not sure: you decide). Choices are for a point with several live answers; an open question is
the last resort. Code owns the rest:

- :func:`check` refuses a form that breaks a rule or leaves a part of the question without a point. A refused form is not repaired: the question is put
  as it was written.
- :func:`rank` orders all points of the interview by harm if wrong and by how unsure the agent is. At most :data:`PAGE` are put; the rest are recorded
  as the agent's assumptions.
- the drawing test: each point says in one line what simple picture would show it, drawn or not. One that has no such picture is ``demanding``, and so is a statement with a word that leaves something to interpret: at most
  :data:`DEMANDING` of these are put, and they come first, while the person is fresh.
- :func:`words_of` puts the customer's own words beside each point that rests on them, only if they are in the request.
- :func:`sourced` decides the sources. "you said" stands only on words that are in the request; anything else becomes "our guess".
- the ways to answer are added here and cannot be left out. "Not sure: you decide" is never recorded as the customer's word.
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
MAX_ASK, MAX_CHOICE, MAX_REASON, MAX_POINTS, MAX_STATEMENT, PAGE, DEMANDING = 25, 30, 14, 8, 22, 10, 2
REPLIES = "Yes / No, instead: ... / Not sure: you decide"
YOU, STANDARD, GUESS = "you said", "standard", "our guess"
READING = "our reading of your words"      # a statement says more than its quote, however exact the quote is: it is never "you said"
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


#: words that leave the reader to decide what is meant
_VAGUE = re.compile(r"(?i)\b(?:sensibl[ey]|appropriate(?:ly)?|suitabl[ey]|proper(?:ly)?|correctly|normal(?:ly)?|usual(?:ly)?|reasonabl[ey]|as expected|as needed|if needed|etc|and/or|"
                    r"should|may|might|could|or so|about|roughly|unless|except)\b|[;?()]")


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
    parts, left = form.get("parts"), form.get("left_out")
    if not isinstance(parts, list) or not parts or not all(isinstance(x, str) and x.strip() for x in parts):
        return ["parts must list what the question asks"]
    bad: list[str] = []
    lost = [x for k, x in enumerate(parts) if k not in {p.get("part") for p in pts if type(p.get("part")) is int}]
    if lost and not (isinstance(left, str) and left.strip()):
        bad.append("a part of the question has no point and is not named as left out: " + "; ".join(lost)[:120])
    for n, p in enumerate(pts, 1):
        ask = p.get("ask")
        if any(type(p.get(k)) is not int or not 1 <= p[k] <= 3 for k in ("harm", "unsure")):
            bad.append(f"point {n}: harm and unsure are 1, 2 or 3")
        if not any(isinstance(p.get(k), str) and p[k].strip() for k in ("picture", "demanding")):
            bad.append(f"point {n}: say what simple picture shows it, or why none does")
        if p.get("kind") == "statement":
            if not isinstance(ask, str) or not ask.strip().endswith(".") or "\n" in ask or re.search(r"[.!]\s+[A-Z]", ask.strip()):
                bad.append(f"point {n}: a statement is one sentence that ends with a full stop")
            elif _words(ask) > MAX_STATEMENT:
                bad.append(f"point {n}: the statement has {_words(ask)} words, at most {MAX_STATEMENT}")
            continue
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
            bad.append(f"point {n}: kind is statement, choices or open")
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


def words_of(p: dict[str, Any], request: str) -> str | None:
    """The customer's words the point rests on, when they are three words or more, at most 25, and in the request."""
    w = " ".join(str(p.get("words") or "").split()).strip('"')
    return w if 3 <= _words(w) <= 25 and f" {_flat(w)} " in f" {_flat(request)} " else None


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
        extra = {"part": p.get("part"), "harm": p["harm"], "unsure": p["unsure"], "words": words_of(p, request),
                 **{k: " ".join(p[k].split()) if isinstance(p.get(k), str) and p[k].strip() else None for k in ("picture", "demanding")}}
        d = p.get("drawing")
        if p["kind"] == "statement":
            if (m := _VAGUE.search(p["ask"])) and not extra["demanding"]:
                extra["demanding"] = f"the wording leaves something to interpret: {m.group()}"
            b = p.get("basis") if isinstance(p.get("basis"), dict) else {}
            fact = " ".join(p["ask"].split())
            src = sourced({"ask": "", "states": [{**b, "fact": fact}]}, request)[0]
            pts.append({"ask": fact, "kind": "statement", "states": [], "basis": {k: v for k, v in src.items() if k != "fact"},
                        "drawing": d if d and not D.problems(d) else None, **extra})
            continue
        q: dict[str, Any] = {"ask": " ".join(p["ask"].split()), "kind": p["kind"], "states": sourced(p, request)}
        if p["kind"] == "choices":
            q |= {"choices": [{k: " ".join(c[k].split()) for k in ("text", "see")} for c in p["choices"]], **suggestion(p, request)}
        else:
            q["why"] = " ".join(p["why"].split())
        q["drawing"] = d if d and not D.problems(d) else None
        pts.append(q | extra)
    left = form.get("left_out")
    return {"points": pts, **({"left_out": " ".join(left.split())[:200]} if isinstance(left, str) and left.strip() else {})}


def _brackets(text: str) -> str:
    """The text with brackets that cannot be there put right: a "}" too many inside a list is dropped, a missing one before "]" is added. Nothing in a
    string is touched, and no word changes: a form that is still not JSON is refused."""
    out, stack, quoted, skip = [], [], False, False
    for c in text:
        if quoted:
            quoted, skip = (c != '"' or skip), (c == "\\" and not skip)
        elif c == '"':
            quoted = True
        elif c in "{[":
            stack.append(c)
        elif c == "}" and stack and stack[-1] == "[":
            continue
        elif c == "]" and stack and stack[-1] == "{" and "[" in stack:
            while stack[-1] == "{":
                out.append("}")
                stack.pop()
            stack.pop()
        elif c in "}]" and stack:
            stack.pop()
        out.append(c)
    return "".join(out)


def _reply(text: str) -> dict[str, Any]:
    """The forms by id. A slip in one form (a stray quote) costs only that form: the others are read one by one."""
    m = re.search(r"\{.*\}", text, re.S)
    for t in ((m.group(), _brackets(m.group())) if m else ()):
        try:
            whole = json.loads(t)
            return whole if isinstance(whole, dict) else {}
        except ValueError:
            pass
    out: dict[str, Any] = {}
    for k in re.finditer(r'"(Q\d+)"\s*:\s*(?=\{)', text):
        try:
            out.setdefault(k.group(1), json.JSONDecoder().raw_decode(_brackets(text[k.end():]))[0])
        except ValueError:
            pass
    if not out:
        raise ValueError("the reply is not JSON")
    return out


def make_all(qs: list[Question], request: str, llm: Callable[[str, str], str]) -> list[tuple[dict[str, Any] | None, list[str]]]:
    """For each question (the form, []) or (None, why it is put as it was written). One call at most for all of them; one bad form costs only its own
    question. The points are ranked over all questions together."""
    out: list[tuple[dict[str, Any] | None, list[str]]] = []
    ask = [q for q in qs if fixed(q.text, q.default) is None and rewritable(q.text)]
    reply: Any = {}
    why = "no form in the reply"
    if ask:
        try:
            reply = _reply(llm(_p(PROMPT), json.dumps({"request": request, "questions": [
                {"id": f"Q{i}", "question": q.text, "default": q.default, "reason": q.reason} for i, q in enumerate(ask, 1)]})))
        except ValueError as e:
            why = f"no usable reply: {type(e).__name__} {str(e)[:60]}"
    for q in qs:
        if (f := fixed(q.text, q.default)) is not None:
            out.append(({**f, "default": q.default}, []))
        elif q not in ask:
            out.append((None, ["not rewritten: the harness reads this answer, or it is a table"]))
        else:
            form = reply.get(f"Q{ask.index(q) + 1}")
            bad = check(form) if form is not None else [why]
            out.append((None, bad) if bad else ({**settle(form, request), "default": q.default}, []))
    rank([f for f, _ in out if f])
    return out


def rank(forms: list[dict[str, Any]]) -> None:
    """Marks the points that are put: the most harmful if wrong and the least sure first, at most :data:`PAGE` over all questions, the standing questions
    of fixed form counted first. The others keep ``put: False`` and are assumptions that nobody has to read."""
    room = max(0, PAGE - sum(bool(f.get("fixed")) for f in forms))
    pts = [p for f in forms if not f.get("fixed") for p in f["points"]]
    order = sorted(range(len(pts)), key=lambda i: (-pts[i]["harm"] * pts[i]["unsure"], -pts[i]["harm"], i))
    hard = [i for i in order if pts[i].get("demanding")]
    order = [*hard[:DEMANDING], *(i for i in order if i not in hard), *hard[DEMANDING:]]
    for n, i in enumerate(order):
        pts[i]["put"], pts[i]["rank"] = n < room and i not in hard[DEMANDING:], n + 1
    for f in forms:
        if not f.get("fixed"):
            f["points"].sort(key=lambda p: p["rank"])


def ordered(run_dir: Path, qs: list[Question]) -> list[Question]:
    """The questions in the order they are put: those with a form by their most important point, then the ones put as written, then the fixed ones."""
    rec = _record(run_dir)

    def place(q: Question) -> tuple[int, int]:
        f = (rec.get(_key(q)) or {}).get("form")
        return (1, 0) if not f else (2, 0) if f.get("fixed") else (0, min(p["rank"] for p in f["points"]))
    return sorted(qs, key=place)


def _key(q: Question) -> str:
    return hashlib.sha256(json.dumps([q.text, q.default]).encode()).hexdigest()[:16]


def _record(run_dir: Path) -> dict[str, Any]:
    try:
        return json.loads((Path(run_dir) / RECORD).read_text())
    except (OSError, ValueError):
        return {}


def cached(run_dir: Path, qs: list[Question], request: str, llm: Callable[[str, str], str]) -> None:
    """:func:`make_all`, once in a run. An interview with a person is replayed from its start after every answer, so the form shown must be the one on
    file, not a new one."""
    rec = _record(run_dir)
    if new := [q for q in qs if _key(q) not in rec]:
        for q, (form, why) in zip(new, make_all(new, request, llm)):
            rec[_key(q)] = {"question": q.text, "form": form, **({"kept_as_written": why} if why else {})}
        (Path(run_dir) / RECORD).write_text(json.dumps(rec, indent=1) + "\n")


def of(run_dir: Path, q: Question) -> dict[str, Any] | None:
    return (_record(run_dir).get(_key(q)) or {}).get("form")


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


def _wrote(p: dict[str, Any]) -> list[str]:
    b = p.get("basis") or {}
    w = b["quote"] if p["kind"] == "statement" and b.get("source") == YOU else p.get("words") if b.get("source") != YOU else None
    return [f'  You wrote: "{w}"'] if w else []


def shown(p: dict[str, Any], left_out: str | None = None) -> str:
    """The point as plain text; ``left_out`` names what the question also held and is not asked."""
    if p["kind"] == "statement":
        b = p["basis"]
        said = {YOU: READING, STANDARD: f"from {b.get('name')}, as we remember it: not looked up"}.get(b["source"], GUESS)
        return "\n".join([f"{p['ask']} ({said})", *_wrote(p), f"  {REPLIES}", *([f"  Not asked here, the agent will assume it: {left_out}"] if left_out else [])])
    out = [p["ask"], *_wrote(p)]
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
    if p["kind"] == "statement":
        return p["ask"]
    if p["kind"] == "choices" and p["suggested"] is not None:
        c = p["choices"][p["suggested"]]
        return c.get("value") or c["text"]
    return form["default"] if len(form["points"]) == 1 else f"as proposed for the whole question ({form['default']})"


def standing(form: dict[str, Any]) -> str:
    """The default of the whole question as the form showed it: what is recorded when nobody answers or the default is accepted."""
    pts = form["points"]
    text = _default(form, pts[0]) if len(pts) == 1 else "\n".join(_default(form, p) if p["kind"] == "statement" else f"{p['ask']} {_default(form, p)}" for p in pts)
    return text + (f"\nNot asked, assumed: {form['left_out']}" if form.get("left_out") else "")


def resolve(p: dict[str, Any], answer: str) -> str:
    """The reply in full words. A letter counts only alone, before a mark or before a note in brackets (``B``, ``(b)``, ``B: ...``, ``B, but ...``):
    "A write is ignored" is not choice A."""
    a = " ".join(str(answer).split())
    if re.fullmatch(r"(?i)not sure\b.{0,20}|you decide\W*", a):
        return NOT_SPECIFIED                               # the agent's assumption, never the customer's word
    if p["kind"] == "statement" and a.lower().rstrip(".") != NOT_SPECIFIED:
        m = re.match(r"(?i)^(yes|no)\b\s*(.*)$", a)
        if not m:
            return f'On "{p["ask"]}": {a}'
        rest = re.sub(r"(?i)^[\s,.:;\u2013\u2014-]*(?:instead\b[\s:,]*)?[\s.]*", "", m.group(2))
        if m.group(1).lower() == "yes":
            repeats = not rest or _flat(rest).rstrip(" .") == _flat(p["ask"]).rstrip(" .")
            return p["ask"] + ("" if repeats else f" ({rest})")
        return f'Not so: "{p["ask"]}" ' + (f"Instead: {rest}" if rest else "What is wanted instead was not said.")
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
    put_ = [k for k, p in enumerate(pts, 1) if p.get("put", True)]
    for k, p in enumerate(pts, 1):
        d = _default(form, p)
        if k not in put_:
            got.append((p, d, NOT_SPECIFIED))
            continue
        got.append((p, d, resolve(p, put(p, shown(p, left if k == put_[-1] else None), _offered(form, p)))))
    open_ = [p["ask"] for p, _d, a in got if a.lower() == NOT_SPECIFIED]
    if len(open_) == len(got):
        return NOT_SPECIFIED, None
    if len(got) == 1:                                    # the question of record says what was asked
        lines = [got[0][2]]
    else:
        lines = [(a if p["kind"] == "statement" else f"{p['ask']} {a}") if a.lower() != NOT_SPECIFIED else
                 f"Not answered; still an assumption: {d}" if p["kind"] == "statement" else f"{p['ask']} Not answered; still an assumption: {d}" for p, d, a in got]
    if left:
        lines.append(f"Not asked, still an assumption: {left}")
        open_.append(left)
    return "\n".join(lines), " ".join(open_) or None


def prepare(rt: Any, qs: list[Question]) -> None:
    """The forms of all questions the interview is about to put, on file in the run folder. A model call that fails leaves the questions as they were
    written and says so on file; a prompt that is not in the pinned set stops the run, as every missing prompt does."""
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
    cached(rt.run_dir, qs, md.read_text(errors="replace") if md.is_file() else "", llm)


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
    return (raw[0], None) if raw and all(waiver_from_human(a, q) is not None for a in raw) else (answer, open_)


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
