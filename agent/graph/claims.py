"""``--claims`` (brief 492, docs/customer_pages.md, "One claim at a time"): off (default), split, choices or on (both). Needs ``--customer-pages on``.

**split.** When the interview has ended and before anything is built, a sentence of the customer's that holds several claims is cut into linked statements, each with the exact
words it rests on. A model proposes the cut; :func:`flow.customer_ledger.check_cut` decides whether it holds, and a sentence whose cut does not hold stays whole and says so.
The requirements' links (``from`` in spec.yaml) then go to the pieces. When a line of page 1 was broken on purpose, a fresh reader of the two recordings says which of the
statements and requirements behind that line were broken, and which were not; page 2 and the requirements report say no more than that.

**choices.** :mod:`agent.graph.own_choices`.

Nothing here is a gate, and nothing stops a run. Records: ``<run>/customer_pages/claims.json`` and ``faults/<line>/claims.json``. The prompts are private (``graph/claims/*``)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

import yaml

from agent.core.prompts import load as _p
from flow import customer_ledger as CL

VALUES = ("off", "split", "choices", "on")
SPLIT, MEND, LINK, BROKEN = (f"graph/claims/{n}" for n in ("split_system", "split_mend", "link_system", "broken_system"))
PAGE_NOTE, LINK_NOTE = "graph/claims/page_note", "graph/claims/link_note"
PROMPTS = {"split": (SPLIT, MEND, LINK, BROKEN, PAGE_NOTE, LINK_NOTE), "choices": ("graph/claims/choices_system", "graph/claims/choices_confirm")}
RECORD = "claims.json"
ANSWERS = ("yes", "no", "cannot tell")


def on(cfg: Any, part: str) -> bool:
    return getattr(cfg, "claims", "off") in (part, "on")


def refusals(cfg: Any) -> list[str]:
    """Why a run cannot start with ``--claims`` (empty: it can)."""
    v = getattr(cfg, "claims", "off")
    if v == "off":
        return []
    why = [] if getattr(cfg, "customer_pages", "off") == "on" else ["--claims needs --customer-pages on (what it finds is shown on those pages)"]
    try:
        for part, names in PROMPTS.items():
            for n in names if on(cfg, part) else ():
                _p(n)
    except Exception as e:                                       # noqa: BLE001
        why.append(f"--claims {v} needs its private prompts, which the pinned knowledge commit does not give: {e}")
    return why


def record_of(rt: Any) -> dict[str, Any]:
    try:
        return json.loads((Path(rt.run_dir) / "customer_pages" / RECORD).read_text())
    except (OSError, ValueError):
        return {}


def keep_record(rt: Any, rec: dict[str, Any]) -> None:
    from agent.graph.fault_step import _write
    _write(Path(rt.run_dir) / "customer_pages" / RECORD, rec)


def object_of(text: str, name: str) -> list[dict[str, Any]]:
    """The list ``name`` of the JSON object in a reply; ValueError when there is none."""
    i, j = text.find("{"), text.rfind("}")
    v = json.loads(text[i:j + 1]) if 0 <= i < j else None
    if not isinstance(v, dict) or not isinstance(v.get(name), list):
        raise ValueError(f"the reply is not JSON with a list of {name}")
    return [x for x in v[name] if isinstance(x, dict)]


def twice(ask: Callable[[str, str, str], str], prompt: str, user: str, tag: str, name: str) -> list[dict[str, Any]]:
    """A call whose reply code can read, asked for once more when it cannot."""
    try:
        return object_of(ask(prompt, user, tag), name)
    except ValueError:
        return object_of(ask(prompt, user, tag + "_again"), name)


# ---- the cut ---------------------------------------------------------------------------------------------------------------------------

def worth_asking(ledger: dict[str, Any]) -> list[dict[str, Any]]:
    """The sentences that may hold several claims and that nobody has been asked about yet: no question, no naming statement, and long enough to say two things."""
    by = {e["id"]: e for e in ledger["entries"]}
    done = {c["text"] for c in ledger.get("cuts") or []}
    return [s for s in CL.sentences(ledger["entries"]) if s["text"] not in done and len(s["text"].split()) >= 6
            and any(by[i]["kind"] in ("requirement", "context") for i in s["of"]) and re.search(r"[,;:(]|\b(?:and|but|every|each|until|for)\b", s["text"])]


def cut(ledger: dict[str, Any], ask: Callable[[str, str, str], str], asked: set[str]) -> tuple[dict[str, Any], set[str]]:
    """``(the ledger with its cuts, the sentences asked about so far)``. One call for all sentences and one to mend the cuts that code refuses."""
    new = [s for s in worth_asking(ledger) if s["text"] not in asked]
    if not new:
        return ledger, asked
    ids = {s["of"][0]: s for s in new}
    user = "\n".join(f"{i}: {s['text']}" for i, s in ids.items())

    def read(rows: list[dict[str, Any]]) -> dict[str, list[list[str]]]:
        return {str(r["sentence"]): [[str(f) for f in (p if isinstance(p, list) else [p])] for p in r["pieces"]] for r in rows
                if str(r.get("sentence")) in ids and isinstance(r.get("pieces"), list) and len(r["pieces"]) > 1}
    got = read(twice(ask, SPLIT, user, "claims_cut", "cuts"))
    if bad := {i: w for i, p in got.items() if (w := CL.check_cut(ids[i]["text"], p))}:
        say = "\n".join(f"{i}: {ids[i]['text']}\n   your cut: {json.dumps(got[i], ensure_ascii=False)}\n   faults: {'; '.join(w)}" for i, w in bad.items())
        try:
            got.update({i: p for i, p in read(object_of(ask(SPLIT, say + _p(MEND), "claims_cut_mend"), "cuts")).items() if i in bad})
        except ValueError:
            pass                                                 # the first cuts stand, and those that code refused stay whole
    return CL.with_cuts(ledger, got), asked | {s["text"] for s in new}


# ---- the links -------------------------------------------------------------------------------------------------------------------------

def _froms(r: dict[str, Any]) -> list[str]:
    f = r.get("from")
    return [str(i) for i in (f if isinstance(f, list) else [f] if f else [])]


def _figures(s: str) -> set[str]:
    from flow.requirement_words import _figures as figures
    return figures(s)


def loose(ledger: dict[str, Any], spec: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """``(requirement, cut sentence)`` for each requirement that is linked to a sentence as a whole although it was cut."""
    return [(r, c) for r in spec.get("requirements") or [] if isinstance(r, dict) and r.get("id") for c in ledger.get("cuts") or [] if c["pieces"] and set(_froms(r)) & set(c["of"])]


def link(ledger: dict[str, Any], spec: dict[str, Any], ask: Callable[[str, str, str], str], asked: dict[str, list[str]]) -> dict[str, Any]:
    """``spec`` with each such link moved to the pieces that the requirement rests on. Code takes a proposed link only to a piece of the very sentence, and only when every
    figure of that sentence that the requirement holds is still there; otherwise the link to the whole sentence stays, which claims less."""
    todo = loose(ledger, spec)
    key = lambda r, c: f"{r['id']}|{' '.join(str(r.get('text')).split())}|{c['text']}"     # noqa: E731
    if new := [(r, c) for r, c in todo if key(r, c) not in asked]:
        by: dict[str, tuple[dict, list[dict]]] = {}
        for r, c in new:
            by.setdefault(str(r["id"]), (r, []))[1].append(c)
        user = "\n\n".join(f"{i}: {' '.join(str(r.get('text')).split())}\n" + "\n".join(f"   {p['id']}: {p['text']}" for c in cs for p in c["pieces"]) for i, (r, cs) in by.items())
        said = {str(x.get("requirement")): [str(i) for i in x.get("statements") or []] for x in twice(ask, LINK, user, "claims_link", "links") if isinstance(x.get("statements"), list)}
        for r, c in new:
            mine = [p for p in c["pieces"] if p["id"] in said.get(str(r["id"]), [])]
            lost = (_figures(c["text"]) & _figures(str(r.get("text")))) - {f for p in mine for f in _figures(p["text"])}
            asked[key(r, c)] = [] if lost else [p["id"] for p in mine]
    out = []
    for r in spec.get("requirements") or []:
        moves = [(c, asked[key(r, c)]) for x, c in todo if x is r and asked.get(key(r, c))]
        if moves:
            gone = {i for c, _ in moves for i in c["of"]}
            r = {**r, "from": list(dict.fromkeys([i for i in _froms(r) if i not in gone] + [i for _, ps in moves for i in ps]))}
        out.append(r)
    return {**spec, "requirements": out} if out else spec


def at_gate(rt: Any, spec: dict[str, Any], settled: bool, ask: Callable[[str, str, str], str]) -> dict[str, Any]:
    """The clarify gate, after the interview: the cuts, and once the specification has passed (``settled``) the links. Returns the specification as it now stands on disk."""
    from agent.graph.run import log_routing_event
    ledger = CL.load_ledger(rt.design)
    if not ledger:
        return spec
    rec = record_of(rt)
    try:
        ledger, seen = cut(ledger, ask, set(rec.get("asked") or []))
        rec["asked"] = sorted(seen)
        if ledger.get("cuts"):
            (Path(rt.design) / CL.LEDGER).write_text(json.dumps(ledger, indent=1) + "\n")
        keep_record(rt, rec)
        if settled and ledger.get("cuts"):
            links = rec.setdefault("links", {})
            new = link(ledger, spec, ask, links)
            keep_record(rt, rec)
            if new != spec:
                spec = new
                (Path(rt.design) / "spec.yaml").write_text(yaml.safe_dump(spec, sort_keys=False))
        log_routing_event(rt, "claims_split", cut=sum(bool(c["pieces"]) for c in ledger.get("cuts") or []), pieces=len(CL.pieces(ledger)),
                          whole=[{"of": c["of"], "why": c["whole"]} for c in ledger.get("cuts") or [] if not c["pieces"]], still_on_sentences=len({r["id"] for r, _ in loose(ledger, spec)}))
    except Exception as e:                                       # noqa: BLE001 (the sentences stay whole, as without the switch)
        log_routing_event(rt, "claims_split_error", error=f"{type(e).__name__}: {e}"[:300])
    return spec


def note(rt: Any, role: str) -> str:
    """What the Clarifier is told on a visit after the cut. "" without the switch, for another role, or with no cut on record."""
    if role != "clarify" or not on(getattr(rt, "cfg", None), "split"):
        return ""
    return _p(LINK_NOTE) if CL.pieces(CL.load_ledger(rt.design)) else ""


# ---- the pages -------------------------------------------------------------------------------------------------------------------------

def for_writer(rt: Any) -> str:
    """The statements, for the writer of page 1 ("" when no sentence was cut)."""
    ps = CL.pieces(CL.load_ledger(rt.design))
    return _p(PAGE_NOTE) + "\n" + "\n".join(f"- {p['text']}" for p in ps.values()) + "\n" if ps else ""


def counted(rt: Any, page: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any] | None:
    """The customer's separate statements and the lines of page 1 that hold them: ``{"all": {id: text}, "on": {line id: [ids]}}``; None when no sentence was cut. Counted is
    what a requirement rests on or what reads as one; a question, a naming statement and a plain remark are not."""
    from flow import requirement_words as rw
    ledger = CL.load_ledger(rt.design)
    if not CL.pieces(ledger):
        return None
    all_ = CL.statements(ledger)
    linked = {i for r in spec.get("requirements") or [] if isinstance(r, dict) for i in CL.resolve(ledger, _froms(r))}
    mine = {i: e for i, e in all_.items() if e["kind"] == "requirement" or (i in linked and e["kind"] == "context")}
    return {"all": {i: e["text"] for i, e in mine.items()}, "on": {x["id"]: sorted(rw.held(x, mine)) for x in page["lines"] if x["kind"] == "settled"},
            "no_requirement": sorted(i for i in mine if i not in linked)}


# ---- which statement a fault broke -----------------------------------------------------------------------------------------------------

def _behind(line: dict[str, Any], ledger: dict[str, Any], spec: dict[str, Any]) -> dict[str, str]:
    """The statements that a line holds and the requirements that rest on one of them."""
    from flow import requirement_words as rw
    st = CL.statements(ledger)
    on_line = rw.held(line, st)
    out = {i: st[i]["text"] for i in st if i in on_line}
    out.update({str(r["id"]): " ".join(str(r.get("text")).split()) for r in spec.get("requirements") or [] if isinstance(r, dict) and r.get("id") and on_line & set(CL.resolve(ledger, _froms(r)))})
    return out


def key_of(line: dict[str, Any], items: dict[str, str], tries: dict[str, Path]) -> str:
    from agent.graph.fault_step import line_sha, read, sha
    return sha(json.dumps([line_sha(line), items, {k: [read(t / n) for n in ("delivered.json", "changed.json")] for k, t in tries.items()}], sort_keys=True))


def tries_of(base: Path) -> dict[str, Path]:
    """The counted fault of each kind of a line: the folder of its recordings."""
    from agent.graph.fault_step import KINDS, read
    out = {}
    for k in KINDS:
        f = read(base / k / "fault.json")
        if f and f.get("status") == "counted" and (base / k / f"try{f['try']}" / "delivered.json").is_file():
            out[k] = base / k / f"try{f['try']}"
    return out


def ask_broken(rt: Any, line: dict[str, Any], base: Path, ledger: dict[str, Any], spec: dict[str, Any], ask: Callable[[str, str, str], str]) -> dict[str, Any] | None:
    """A fresh reader sees the recordings of a line's counted faults, not what the faults were meant to be, and says of each statement and requirement behind the line whether it
    was broken. Kept beside the faults, and read again only when the line, the links or a recording changed."""
    from agent.graph.fault_step import _write, read
    from flow import witness
    items, tries = _behind(line, ledger, spec), tries_of(base)
    if not items or not tries:
        return None
    key = key_of(line, items, tries)
    if (old := read(base / RECORD)) and old.get("key") == key:
        return old
    user = f"# THE LINE\n\n{line['line']}\n\n# THE ITEMS\n\n" + "\n".join(f"{i}: {t}" for i, t in items.items()) + f"\n\n# INTERFACE SHEET\n\n{witness.sheet(rt.design)}"
    for k, t in tries.items():
        a, b = read(t / "delivered.json"), read(t / "changed.json")
        user += (f"\n\n# CHANGED DESIGN \"{k}\"\n\n## The input sequence (the same on both designs)\n\n```python\n{(t / 'witness.py').read_text()}```\n\n## Recorded on the delivered design\n\n{witness.notes(a)}"
                 f"\n\n## Recorded on the changed design\n\n{witness.notes(b)}\n\n## Output ports that differ (bit patterns, 10 ns clocks)\n\n" + (t / "difference.txt").read_text()[:9000])
    rec: dict[str, Any] = {"key": key, "items": items}
    for f in twice(ask, BROKEN, user, f"claims_broken_{line['id']}", "faults"):
        if f.get("kind") in tries and isinstance(f.get("items"), list):
            said = {str(x.get("id")): x for x in f["items"] if isinstance(x, dict)}
            rec[f["kind"]] = {"rest": " ".join(str(f["rest"] or "").split()) if "rest" in f else "the reader did not say what was left",
                              "items": {i: {"broken": said[i]["broken"] if i in said and said[i].get("broken") in ANSWERS else "cannot tell",
                                            **{n: " ".join(str((said.get(i) or {}).get(n) or "").split())[:300] for n in ("part", "why")}} for i in items}}
    _write(base / RECORD, rec)
    return rec


def ask_all(rt: Any, page: dict[str, Any], spec: dict[str, Any], base: Path, ask: Callable[[str, str, str], str]) -> None:
    """:func:`ask_broken` for every line that a fault broke. A line without a reading keeps the words that code finds for it."""
    from agent.graph.run import log_routing_event
    ledger = CL.load_ledger(rt.design)
    if not CL.pieces(ledger):
        return
    for x in page["lines"]:
        if x["kind"] == "settled" and x.get("judge") == "simulation":
            try:
                ask_broken(rt, x, Path(base) / x["id"], ledger, spec, ask)
            except Exception as e:                               # noqa: BLE001
                log_routing_event(rt, "claims_broken_error", line=x["id"], error=f"{type(e).__name__}: {e}"[:300])


def weaker(new: str, old: str) -> bool:
    """Does the reading of the recordings take the place of what code found from the line's words? Always but where code already knows that a part was not broken: a reader does
    not lift that."""
    from flow import line_claims as LC
    return not (old == LC.PART and new != LC.PART)


def broken_of(base: Path, line: dict[str, Any], design: Path, spec: dict[str, Any]) -> dict[str, Any] | None:
    """The stored reading for a line, when it still speaks of this line, these links and these recordings; else None."""
    from agent.graph.fault_step import read
    ledger, rec = CL.load_ledger(design), read(Path(base) / RECORD)
    if not rec or not CL.pieces(ledger):
        return None
    return rec if rec.get("key") == key_of(line, _behind(line, ledger, spec), tries_of(Path(base))) else None


def cover(line: dict[str, Any], rec: dict[str, Any], kinds: list[str], held: list[str], texts: dict[str, str]) -> dict[str, Any] | None:
    """How much of a line the faults that the bench noticed broke, statement by statement: ``{"cover", "say", "broken", "not"}``; None when the reading says nothing of them."""
    from flow import line_claims as LC
    got = [rec[k] for k in kinds if k in rec]
    if not got or not held:
        return None
    say = {i: [g["items"][i]["broken"] for g in got if i in g["items"]] for i in held}
    broken = [i for i in held if "yes" in say[i]]
    left = [i for i in held if i not in broken]
    broke = [g for g in got if any(g["items"].get(i, {}).get("broken") == "yes" for i in held)]
    rest = "" if any(not g["rest"] for g in broke) else (broke or got)[0]["rest"]
    part = [i for i in broken if all(g["items"][i]["part"] for g in got if g["items"].get(i, {}).get("broken") == "yes")]
    def q(ids: list[str]) -> str:
        said = [" ".join(w[:14]) + (" ..." if len(w) > 14 else "") for w in (texts[i].split() for i in ids[:4])]
        return "; ".join(f"“{t}”" for t in said) + (f" and {len(ids) - 4} more" if len(ids) > 4 else "")
    if not broken:
        return {"cover": LC.UNKNOWN, "say": "the recordings do not show which of your statements was broken", "statements": [], "left": left}
    if left:
        return {"cover": LC.PART, "say": f"broken: {q(broken)}; not broken: {q(left)}", "statements": broken, "left": left}
    if part or rest:
        return {"cover": LC.PART, "say": f"not all of it: {rest or q(part)}", "statements": broken, "left": left}
    if len(LC.claims(str(line.get("line") or ""))["parts"]) > len(broken):
        return {"cover": LC.UNKNOWN, "say": "the line says more than the statements it quotes", "statements": broken, "left": left}
    return {"cover": LC.WHOLE, "say": "", "statements": broken, "left": left}
