"""Brief 332: the customer ledger, the link from spec.yaml to it, and the gate that no customer requirement is dropped unseen.

The gates elsewhere check a design against the spec the agent wrote. This module keeps what the customer said and checks the spec
against it:

* ``build_ledger`` / ``write_ledger``: every statement the customer made (the request, and each answer the customer gave to an
  interview question) gets an id ``CUST-nn``, its text, its source (``request`` or ``answer <question id>``) and its kind:
  ``requirement``, ``convention`` (brief 339: a naming or language statement such as the top module's name, a file name or "the files are
  SystemVerilog"; checked against the spec's naming fields, never given a test), ``context`` (a fact about the board or the situation, kept but
  never counted as lost) or ``question``. The ids are stable: the request statements come first, in order; answers are appended as they arrive
  (brief 339: an answer keeps its id when the ledger is refreshed, and a later answer takes the next free id), so a ledger written from the
  request alone and the same ledger later extended with answers agree on every id both have. The statements are split by the
  splitter of brief 327 (``tools.requirement_trace.trace.split_atoms``); there is no second splitter.
* ``link_problems``: a ``spec.yaml`` requirement may carry ``from: [CUST-nn, ...]``. Every ``requirement``-kind ledger entry must be
  named by one, or be listed in ``declined_customer_requirements: [{id, reason}]`` with a reason. A ``from`` that names an id the
  ledger does not have is a problem too (a typo). A ``convention``-kind entry is accounted for the same way, or by the spec itself: every
  name it quotes is in the spec, the top module's name is the spec's ``top``, and the language it names is the spec's ``language``.
  ``link_gaps`` is the same check as records (id, kind, source, text, line).
* ``gate``: the stage-exit gate (stages 2 and 9). It fails when a requirement-kind entry is neither linked nor declined; when a spec
  requirement has no test, proof or analysis (a requirement whose proof is only ``hardware`` is listed for the owner, not failed);
  or when a method linked to a customer requirement did not pass. A method whose evidence a later stage makes (the trace's ``defer``
  list) is not a failure before that stage. It does not apply (``applies: False``, passes) when no ledger exists, as with a given
  specification and no interview.

* ``sentences`` / ``check_cut`` / ``with_cuts`` (brief 492, only with ``--claims``): a sentence that holds several claims is cut into linked statements
  (``CUST-19a``, ``CUST-19b``), each with the exact words it rests on. The entries and their ids stay as they are; the cuts stand beside them under ``cuts``. Whoever
  proposes a cut, :func:`check_cut` decides whether it holds, and a sentence whose cut does not hold stays whole and says why.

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


#: brief 339: a naming or language statement: it is about the top module, a core or module, or the files, and it quotes a source-file path, says "named" or "called", or names
#: the language; and none of the words that make a sentence behaviour (a read, a write, a count, a clock, an error). A sentence about how the design is reached, a data file
#: (`.hex`) or a register value is not a convention.
_CONV_SUBJECT = re.compile(r"(?ix)^\s*(?:the\s+|all\s+(?:the\s+)?|our\s+)?(?:top(?:[-\s]level)?(?:\s+module)?|(?:[\w-]+\s+){0,3}(?:core|module|entity|wrapper)|(?:\w+\s+)?files?"
                           r"|file\s+names?|sources?|rtl|language|code)\b")
_CONV_BODY = re.compile(r"(?i)`[\w./-]*\.(?:sv|svh|v|vh|vhd|vhdl)`|\b(?:named|called)\b|\b(?:system\s*verilog|verilog|vhdl)\b")
_BEHAVIOUR = re.compile(r"(?i)\b(?:reads?|writes?|written\s+(?:to|when)|returns?|ignored|injects?|injected|counts?|cycles?|clocks?|resets?|when|while|after|before|within|"
                        r"set\s+to|drives?|driven|asserts?|pulses?|errors?|fault|ends?|stored|treated)\b")


def _split(text: str) -> list[str]:
    from tools.requirement_trace import trace as T
    return [a for a in T.split_atoms(text) if a]


def classify_statement(text: str) -> str:
    """``question``, ``convention``, ``context`` or ``requirement`` (deterministic: a trailing ``?``; the naming and language rules above; the context cues
    above; a sentence with no named item and no requirement verb is context)."""
    t = text.strip()
    if t.endswith("?"):
        return "question"
    if _CONTEXT.search(t):
        return "context"
    if _CONV_SUBJECT.match(t) and _CONV_BODY.search(t) and not _BEHAVIOUR.search(t):
        return "convention"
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
    """The ledger on disk with the customer's answers added. The request entries already on disk keep their ids and text even if spec.md has changed since (a
    change request, a data-files note); with no ledger on disk yet, it is built from spec.md. Brief 339: an answer already on disk keeps its id (the Clarifier may have
    linked it), an answer that is new takes the next free id, and an answer no longer given (a later round changed it) is dropped. With nothing new the file is
    written again byte for byte, so the stage-2 refresh after the stage-0 one changes nothing."""
    design = Path(design)
    cur = load_ledger(design)
    if not cur:
        sm = design / "spec.md"
        return write_ledger(design, sm.read_text(errors="replace") if sm.is_file() else "", answers)
    want = build_ledger("", answers)["entries"]
    keys = {(e["source"], e["text"]) for e in want}
    entries = [e for e in cur["entries"] if e["source"] == "request" or (e["source"], e["text"]) in keys]
    have = {(e["source"], e["text"]) for e in entries}
    top = max([int(str(e["id"])[5:]) for e in cur["entries"] if str(e["id"])[5:].isdigit()] or [0])
    for e in want:
        if (e["source"], e["text"]) not in have:
            top += 1
            entries.append({**e, "id": f"CUST-{top:02d}"})
            have.add((e["source"], e["text"]))
    p = design / LEDGER
    texts = {x["text"] for x in sentences(entries)} if cur.get("cuts") else set()
    cuts = [c for c in cur.get("cuts") or [] if c["text"] in texts]
    p.write_text(json.dumps({"schema": SCHEMA, "entries": entries, **({"cuts": cuts} if cuts else {})}, indent=1) + "\n")
    return p


# ---- one sentence, several claims (brief 492) ------------------------------------------------------------------------------------------

#: words a cut may leave out, because they only join
JOINERS = {"and", "but", "also"}
_CONDITION = r"(?:if|when|whenever|while|after|until|till|unless|before|during|(?<!at\s)once(?!\s+(?:an?|every|each|per|more|only)\b)|as\s+long\s+as|as\s+soon\s+as|even\s+if|even\s+when)"
#: a time, a rate or a place that hangs on what stands before it: "runs the fan | for 5 minutes | every hour"
_HANGS = re.compile(r"(?i)(?:for|every|each|within|at|on|in|by|to|with|without|via|over|from|alternating)\b")
#: an opening that sets the case for what follows: "In manual mode, ...", "With the lid open, ..."
_OPENING = re.compile(r"(?i)(?:in|with|without|except|at|under|for|upon|given|besides|apart|on(?=\s+(?:the|an?|each|every|any|reset|power)))\b[^,;:]*,(?!\d)")
_NEGATION = re.compile(r"(?i)\b(?:never|not|no|neither|cannot|\w+n['\u2019]t)\b")
_TOGETHER = re.compile(r"(?i)\b(?:together|respectively|simultaneously|at the same time|in (?:that|this) order)\b")
_WORD = re.compile(r"[^\s,;:.!?()\"“”]+(?:[.:,][^\s,;:.!?()\"“”]+)*")
MAX_PIECES = 16


def sentences(entries: list[dict]) -> list[dict[str, Any]]:
    """``[{"of": [entry ids], "text"}]``: the statements as sentences. A line break of the customer's can leave half a sentence in one entry and the rest in the next; the halves
    are read together here, and the entries stay as they are."""
    out: list[dict[str, Any]] = []
    last = None
    for e in entries:
        t = " ".join(str(e["text"]).split())
        runs_on = last is not None and e["source"] == last["source"] and not re.search(r"[.!?:;)]$", " ".join(str(last["text"]).split())) and re.match(r"[a-z]", t)
        if runs_on:
            out[-1]["of"].append(e["id"])
            out[-1]["text"] += " " + t
            out[-1]["starts"].append(len(out[-1]["text"]) - len(t))
        else:
            out.append({"of": [e["id"]], "text": t, "starts": [0]})
        last = e
    return out


def _spans(text: str, piece: list[str]) -> list[tuple[int, int]] | None:
    """Where the fragments of a piece stand in the sentence, in order and apart; None when one does not stand there, whole words only."""
    out, at = [], 0
    for f in piece:
        f = " ".join(str(f).split()).strip(" ,;")
        m = re.compile(r"(?<!\w)" + re.escape(f) + r"(?!\w)").search(text, at) if f else None
        if m is None:
            return None
        out.append(m.span())
        at = m.end()
    return out


def _conditions(text: str) -> list[tuple[int, int, bool]]:
    """``(start, end, does it lead?)`` of each condition: from its word to the next comma or stop. It leads when it opens the sentence or what stands after a stop."""
    out = [(0, m.end() - 1, True)] if (m := _OPENING.match(text)) else []
    for m in re.finditer(r"(?i)(?<![\w-])" + _CONDITION + r"\b", text):
        if out and m.start() < out[-1][1]:
            continue
        if out and out[0][0] == 0 and m.start() == 0:
            continue
        stop = re.compile(r",(?!\d)|;|\.(?=\s|$)|:(?=\s)").search(text, m.end())
        out.append((m.start(), stop.start() if stop else len(text), not text[:m.start()].strip() or bool(re.search(r"[;:.,]\s*(?:(?:and|but)\s+)?$", text[:m.start()]))))
    return out


def check_cut(text: str, pieces: list[list[str]]) -> list[str]:
    """What is wrong with a proposed cut of one sentence, each piece a list of fragments copied from it (empty: it holds). Every piece stands in the customer's words;
    no word but a joining one is left out; every piece says something that no other does; a cut falls only where the sentence has a joint; and a condition stays with all
    that it governs, so that no figure loses the case it is for."""
    text = " ".join(str(text).split())
    if not 2 <= len(pieces) <= MAX_PIECES:
        return [f"{len(pieces)} piece(s); a cut gives 2 to {MAX_PIECES}"]
    at = [_spans(text, p) for p in pieces]
    bad = [f"piece {i}: not in the sentence word for word, or not in its order: {' / '.join(map(str, p))!r}" for i, (p, a) in enumerate(zip(pieces, at), 1) if not a]
    if bad:
        return bad
    words = [(m.start(), m.end()) for m in _WORD.finditer(text)]
    has = lambda n, w: any(s <= w[0] and w[1] <= e for s, e in at[n])     # noqa: E731
    who = {w: [n for n in range(len(pieces)) if has(n, w)] for w in words}
    lost = [text[a:b] for (a, b), n in who.items() if not n and text[a:b].lower() not in JOINERS]
    if lost:
        bad.append("words of the sentence are in no piece: " + " ".join(lost))
    own = [any(n == [i] for w, n in who.items() if text[w[0]:w[1]].lower() not in JOINERS) for i in range(len(pieces))]
    bad += [f"piece {i + 1} says nothing that another piece does not say" for i, o in enumerate(own) if not o]
    for i, spans in enumerate(at):
        for k, (s, e) in enumerate(spans):
            before, after = text[:s].rstrip(), text[e:].lstrip()
            shared = lambda pos, side: sum(any(x[side] == pos for x in a) for a in at) > 1     # noqa: E731
            joint = lambda t: bool(re.search(r"(?:[,;:.()!?]|\b(?:and|but|also))$", t, re.I))     # noqa: E731
            if before and not joint(before) and not (k and (shared(spans[k - 1][1], 1) or _HANGS.match(text[s:]))):
                bad.append(f"piece {i + 1} starts in the middle of a phrase: ...{before[-20:]} | {text[s:s + 20]}...")
            last = next((w for w in reversed(words) if s <= w[0] and w[1] <= e), None)
            head = shared(e, 1) or (k + 1 < len(spans) and last is not None and len(who[last]) > 1)      # the beginning that this piece shares with another
            if after and not joint(text[s:e]) and not re.match(r"(?i)[,;:.()!?]|(?:and|but|also)\b", after) and not head and not _HANGS.match(after):
                bad.append(f"piece {i + 1} stops in the middle of a phrase: ...{text[max(s, e - 20):e]} | {after[:20]}...")
    for m in re.finditer(r"(?i)\b(?:or|nor|than)\b", text):                                # two sides of one choice, or a limit and its figure
        w = next((w for w in words if w[0] == m.start()), None)
        n = words.index(w) if w in words else 0
        if 0 < n < len(words) - 1 and not who[words[n - 1]] == who[w] == who[words[n + 1]]:
            bad.append(f"the cut parts the two sides of \"{text[m.start():m.end()]}\"")
    if m := _TOGETHER.search(text):
        bad.append(f"\"{m.group(0)}\" joins the claims: they are one")
    for m in re.finditer(r"(?i)\band\b", text):                                            # a bare "and": what stands before it may reach over it
        clause = max((x.end() for x in re.finditer(r"[,;:](?!\d)|\.(?=\s)", text[:m.start()])), default=0)
        near = [w for w in words if clause <= w[0] and w[1] <= m.start()]
        w_after = next((w for w in words if w[0] >= m.end()), None)
        if not near or not w_after or text[:m.start()].rstrip().endswith((",", ";")):
            continue
        parted = set(who[w_after]) - set(who[near[-1]])
        first = text[clause:m.start()]
        if re.search(r"(?i)\bbetween\b", first) and set(who[w_after]) != set(who[near[-1]]):
            bad.append("the cut parts the two ends of a range")
        for x in _NEGATION.finditer(first):
            w = next((w for w in near if w[0] <= clause + x.start() < w[1]), None)
            if w and parted - set(who[w]):
                bad.append(f"\"{x.group(0)}\" may reach over the \"and\", and a piece has lost it")
        end = re.compile(r"[,;:](?!\d)|\.(?=\s|$)").search(text, m.end())
        rest = text[m.end():end.start() if end else len(text)]
        if parted and (c := re.search(r"(?i)(?<![\w-])" + _CONDITION + r"\b", rest)) and not re.search(r"(?i)(?<![\w-])(?:" + _CONDITION + r"|(?:each|every) time)\b", first):
            w = next((w for w in words if w[0] == m.end() + c.start()), None)
            if w and set(who[near[-1]]) - set(who[w]):
                bad.append(f"the condition \"{rest[c.start():][:60]}\" may hold for what stands before the \"and\" too")
    for s, e, leads in _conditions(text):
        inside = [w for w in words if s <= w[0] and w[1] <= e]
        full = [i for i in range(len(pieces)) if all(has(i, w) for w in inside)]
        if any(i not in full for w in inside for i in who[w] if len(who[w]) < len(pieces)) and any(set(who[w]) - set(full) for w in inside):
            some = sorted({i + 1 for w in inside for i in who[w] if i not in full})
            if not leads or any(has(i - 1, inside[0]) for i in some):
                bad.append(f"piece {some[0]} holds only part of the condition \"{text[s:e][:60]}\"")
        if leads:
            stop = re.compile(r";|\.(?=\s|$)").search(text, e)
            rest = [w for w in words if w[0] >= e and w[1] <= (stop.start() if stop else len(text))]
            if left := sorted({i + 1 for w in rest for i in who[w] if i not in full}):
                bad.append(f"piece {left[0]} has lost its condition \"{text[s:e][:60]}\"")
        else:
            prev = [w for w in words if w[1] <= s]
            if prev and full and not set(full) & set(who[prev[-1]]):
                bad.append(f"the condition \"{text[s:e][:60]}\" is cut from what it governs")
    return list(dict.fromkeys(bad))


def with_cuts(ledger: dict, proposed: dict[str, list[list[str]]]) -> dict:
    """``ledger`` with the cuts of ``proposed`` (first entry id of a sentence -> its pieces) under ``cuts``. A cut that :func:`check_cut` refuses leaves the sentence whole, with
    the reason. A sentence that already has its cut keeps it, so an id once given stays."""
    done = {c["text"]: c for c in ledger.get("cuts") or []}
    for s in sentences(ledger["entries"]):
        if s["text"] in done or s["of"][0] not in proposed:
            continue
        pieces = [[" ".join(str(f).split()).strip(" ,;") for f in p] for p in proposed[s["of"][0]]]
        if why := check_cut(s["text"], pieces):
            done[s["text"]] = {"of": s["of"], "text": s["text"], "pieces": [], "whole": "; ".join(why)[:400]}
            continue
        rows = []
        for n, p in enumerate(pieces):
            at = _spans(s["text"], p) or []
            ends = [*s["starts"][1:], len(s["text"]) + 1]
            rows.append({"id": f"{s['of'][0]}{chr(97 + n)}", "of": [i for i, a, b in zip(s["of"], s["starts"], ends) if any(x < b and y > a for x, y in at)], "words": p, "text": " ... ".join(p)})
        done[s["text"]] = {"of": s["of"], "text": s["text"], "pieces": rows}
    order = {s["text"]: n for n, s in enumerate(sentences(ledger["entries"]))}
    return {**ledger, "cuts": sorted((c for t, c in done.items() if t in order), key=lambda c: order[c["text"]])}


def pieces(ledger: dict | None) -> dict[str, dict[str, Any]]:
    """Every piece by its id, in the shape of an entry (``id``, ``text``, ``source``, ``kind``) with ``of``, ``words``, the ``sentence`` and ``own``: the places in it that only this
    piece holds."""
    out: dict[str, dict[str, Any]] = {}
    by = {e["id"]: e for e in (ledger or {}).get("entries") or []}
    for c in (ledger or {}).get("cuts") or []:
        kinds = [by[i]["kind"] for i in c["of"] if i in by]
        at = {p["id"]: _spans(c["text"], p["words"]) or [] for p in c["pieces"]}
        for p in c["pieces"]:
            own = [m.span() for m in _WORD.finditer(c["text"]) if m.group(0).lower() not in JOINERS
                   and [i for i, a in at.items() if any(s <= m.start() and m.end() <= e for s, e in a)] == [p["id"]]]
            out[p["id"]] = {**p, "source": by[c["of"][0]]["source"] if c["of"][0] in by else "request", "kind": "requirement" if "requirement" in kinds else kinds[0] if kinds else "context",
                            "sentence": c["text"], "sentence_of": c["of"], "own": own}
    return out


def statements(ledger: dict | None) -> dict[str, dict[str, Any]]:
    """What a requirement can rest on, by id: the pieces of a sentence that was cut, and every other entry."""
    cut = {i for p in pieces(ledger).values() for i in p["of"]}
    return {**{e["id"]: e for e in (ledger or {}).get("entries") or [] if e["id"] not in cut}, **pieces(ledger)}


def resolve(ledger: dict | None, ids: list[str]) -> list[str]:
    """The statements behind the ids of a ``from``: a piece is itself, and a sentence that was cut stands for all its pieces."""
    ps = pieces(ledger)
    return list(dict.fromkeys(x for i in ids for x in ([i] if i in ps else [p for p, v in ps.items() if i in v["of"]] or [i])))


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


def _spec_text(spec: dict) -> str:
    return json.dumps(spec, default=str)


def _language(spec: dict) -> str:
    lang = str(spec.get("language") or "systemverilog").strip().lower()
    return "vhdl" if lang.startswith("vhdl") else "systemverilog"


def _convention_misses(text: str, spec: dict) -> list[str]:
    """Why the spec does not carry a naming or language statement (empty: it does). The names are the code-quoted words; the top module's is the spec's ``top``."""
    miss: list[str] = []
    idents: list[str] = []
    for tok in re.findall(r"`([^`]+)`", text):
        stem = Path(tok).stem if ("/" in tok or "." in tok) else tok
        if re.fullmatch(r"[A-Za-z_]\w*", stem) and stem not in idents:
            idents.append(stem)
    top = str(spec.get("top") or "")
    if idents and re.search(r"\btop\b", text, re.I):
        if idents[0] != top:
            miss.append(f"`{idents[0]}` is not the spec's top ({top or 'none'})")
        idents = idents[1:]
    body = _spec_text(spec)
    for i in idents:
        if i != top and not re.search(rf"(?<!\w){re.escape(i)}(?!\w)", body):
            miss.append(f"`{i}` is not named anywhere in the spec")
    m = re.search(r"(?i)\b(vhdl|system\s*verilog|verilog)\b", text)
    if m:
        said = "vhdl" if m.group(1).lower() == "vhdl" else "systemverilog"
        if said != _language(spec):
            miss.append(f"the spec's language is {_language(spec)}, not {said}")
    return miss


def link_gaps(ledger: dict | None, spec: dict) -> list[dict]:
    """The ledger entries the spec does not account for, as records: ``id``, ``kind``, ``source``, ``text`` and ``line`` (the problem line :func:`link_problems` gives)."""
    if not ledger:
        return []
    named: set[str] = set()
    ps = pieces(ledger)
    for r in _reqs(spec):
        named.update(x for c in _froms(r) for x in (c, *(ps[c]["sentence_of"] if c in ps else ())))      # brief 492: a piece accounts for the sentence it was cut from; pieces no one names are listed on page 1
    declined = _declined(spec)
    gaps: list[dict] = []
    for e in ledger["entries"]:
        if e["kind"] not in ("requirement", "convention") or e["id"] in named:
            continue
        base = {"id": e["id"], "kind": e["kind"], "source": e["source"], "text": e["text"]}
        if e["id"] in declined:
            if len(declined[e["id"]]) < MIN_REASON:
                gaps.append({**base, "line": f"customer requirement {e['id']} is declined without a reason (declined_customer_requirements needs a reason of at least a sentence)"})
            continue
        if e["kind"] == "convention":
            miss = _convention_misses(e["text"], spec)
            if miss:
                gaps.append({**base, "line": f"customer convention {e['id']} ({e['source']}) is not in the spec: {'; '.join(miss)} (add it to the spec, link it with from: [{e['id']}], "
                                             "or decline it in declined_customer_requirements with a reason)"})
            continue
        gaps.append({**base, "line": f"customer requirement {e['id']} has no spec requirement and is not declined: \"{e['text'][:140]}\" "
                                     "(add a requirement with from: [" + e["id"] + "], or list it in declined_customer_requirements with a reason)"})
    return gaps


def link_problems(ledger: dict | None, spec: dict) -> list[str]:
    """The ledger entries the spec does not account for, and the ids it names that do not exist. One line each."""
    if not ledger:
        return []
    ids = {e["id"] for e in ledger["entries"]} | set(pieces(ledger))
    probs: list[str] = []
    for r in _reqs(spec):
        for c in _froms(r):
            if c not in ids:
                probs.append(f"spec requirement {r['id']} names {c} in 'from', which is not in the customer ledger")
    return probs + [g["line"] for g in link_gaps(ledger, spec)]


def link_problems_for_design(design: Path) -> list[str]:
    """:func:`link_problems` on the files of a design (the ledger and spec.yaml), for the stage-0 exit. Never raises: an unreadable spec has no link problems here
    (the spec's own checks report it)."""
    return [g["line"] for g in link_gaps_for_design(design)] + _unknown_from_for_design(design)


def _spec_of(design: Path) -> dict | None:
    try:
        import yaml
        return yaml.safe_load((Path(design) / "spec.yaml").read_text()) or {}
    except Exception:                                              # noqa: BLE001
        return None


def link_gaps_for_design(design: Path) -> list[dict]:
    spec = _spec_of(design)
    led = load_ledger(design)
    return link_gaps(led, spec) if spec is not None and led else []


def _unknown_from_for_design(design: Path) -> list[str]:
    spec, led = _spec_of(design), load_ledger(design)
    if spec is None or not led:
        return []
    return [p for p in link_problems(led, spec) if p.startswith("spec requirement ")]


def gate(ledger: dict | None, spec: dict, trace: dict | None, stage: int | None = None) -> dict[str, Any]:
    """The stage-exit gate. ``trace`` is the traceability matrix (``flow.traceability.build``); without one only the link check runs.
    Brief 340: ``stage`` is the stage the gate runs at. A method whose only missing evidence is a gate a later stage makes (``awaiting``) is deferred while the
    trace's ``defer`` carries ``awaiting`` and the stage is before 9; at stage 9 nothing awaiting is deferred. A failed or missing method is never deferred.
    Brief 344: a customer-linked requirement the trace lists as stale (``change.stale``: its text or proof list changed since the baseline while its evidence did not) is a
    problem, and at stage 9 a missing traceability record is a problem (before stage 9 it stays a note). Still not checked: that a tagged test can fail (brief 343, P03 and P08)."""
    if not ledger:
        return {"ok": True, "applies": False, "problems": [], "hardware": [], "note": "no customer ledger (a given specification, or no request)"}
    probs = link_problems(ledger, spec)
    hardware: list[str] = []
    linked = {r["id"]: _froms(r) for r in _reqs(spec)}
    if trace is None:
        note = "no traceability record: the test and pass checks did not run"
        if stage is not None and stage >= 9:                       # brief 344: at stage 9 a missing record is a failure, not a pass
            probs.append("no traceability record at stage 9, so the test and pass checks did not run: re-run the stage-9 trace (see the trace_record error in the run log) and fix what stopped it")
    else:
        note = ""
        defer = set(trace.get("defer") or [])
        if stage is not None and stage >= 9:
            defer.discard("awaiting")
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
                elif linked.get(rid) and _effective(m) in ("fail", "pending") and not is_deferred(m, defer):
                    probs.append(f"customer requirement {', '.join(linked[rid])} ({rid}): {m['method']} did not pass ({_effective(m)})")
        for rid in (trace.get("change") or {}).get("stale") or []:   # brief 344: text or proof list changed since the baseline, evidence did not
            if linked.get(rid):
                probs.append(f"customer requirement {', '.join(linked[rid])} ({rid}): the requirement changed since the baseline but its tests and proofs did not; "
                             f"re-run the evidence for {rid}, or restore the text the customer agreed")
    return {"ok": not probs, "applies": True, "problems": probs, "hardware": hardware, "note": note, **({"stage": stage} if stage is not None else {})}


def _effective(m: dict[str, Any]) -> str:
    """Brief 416: the same rule as ``flow.traceability.effective``."""
    return m["replacement"]["result"] if m.get("status") == "replaced" else m["status"]


def is_deferred(m: dict[str, Any], defer: Any) -> bool:
    """Brief 340: the same rule as ``flow.traceability.is_deferred`` (kept here so the ledger needs no import of the matrix builder)."""
    return _effective(m) == "pending" and (m.get("method") in defer or (bool(m.get("awaiting")) and "awaiting" in defer))


def gate_for_design(design: Path, stage: int | None = None) -> dict[str, Any]:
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
    return gate(load_ledger(design), spec, trace, stage)
