"""Brief 467: what the reports say about a requirement whose test passed (docs/traceability.md, "What a passed test is called").

A requirement counts as passed for the gates when its number stands in the tag of a passing test. That says nothing about whether the test looks at it. The gates
keep that rule; the words that a person reads are worked out here, for the ``simulation`` method (formal, analysis and board evidence keep their own):

=====================================  ==============================================================================================================
``shown``                              its test passed, and that test failed when a line of the customer's was broken on purpose that this requirement is linked to, in the
                                       part that is this requirement (:func:`_alone`). The "yes" of the line is page 2's, worked out nowhere else
``test passed, not shown to fail``     the tag and the pass are there, and no record shows that the test fails when just this is broken; the reason stands beside it
``partly checked``                     a later version of the bench checks less than an earlier one did (:mod:`agent.graph.bench_change`)
``not checked``                        the bench itself says that it cannot test this requirement
=====================================  ==============================================================================================================

Records read, all in the run's folder beside the design, where no role can write: ``customer_pages/``, ``bench_changes/state.json`` and ``created_names.json``."""

from __future__ import annotations

import ast
import io
import json
import re
import tokenize
from pathlib import Path
from typing import Any

SHOWN, UNSHOWN, PARTLY, UNCHECKED = "shown", "test passed, not shown to fail", "partly checked", "not checked"
WORDS = (SHOWN, UNSHOWN, PARTLY, UNCHECKED)
#: weakest first: a requirement reads as its weakest simulation evidence
_ORDER = (UNCHECKED, PARTLY, UNSHOWN, SHOWN)
STEP_OFF = "no requirement was broken on purpose in this run"
CHANGES = ("bench_changes", "state.json")
NOT_COMPARED = "not checked for narrowing"
#: what drives each name that a requirement creates (agent/graph/created.py)
NAMES = "created_names.json"


def _json(p: Path) -> Any:
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


# ---- what the bench says of itself -----------------------------------------------------------------------------------------------------

_ID = r"[A-Z][A-Z0-9]*-\d+[A-Z]?"
#: said of the check, not of the design: "cannot be forced", "this bench cannot test"; not "tx cannot be driven while busy", "is not asserted during reset"
_CANNOT = re.compile(
    r"\b(?:cannot|can not|can't|could not) be (?:\w+ly )?(?:forced|tested|checked|verified|observed|exercised|provoked|simulated)\b"
    r"|\b(?:bench|tests?|simulation|we) (?:cannot|can not|can't|could not|does not|do not) (?:force|test|check|verify|observe|exercise|provoke|simulate)\b"
    r"|\b(?:not possible|impossible|no way) to (?:force|test|check|verify|observe|exercise|provoke|simulate)\b"
    r"|\b(?:is|are) (?:not|never) (?:tested|checked|verified|testable|simulated)\b|\buntestable\b", re.I)
#: the remark goes on to say how it is checked after all
_AFTER_ALL = re.compile(r"\binstead\b|\b(?:so|but|therefore|hence)\b.{0,40}\b(?:check|compare|measure|test|watch|assert|verif)|\bindirectly\b|\b(?:checked|tested|covered) (?:by|in|via|through)\b", re.I | re.S)


def _is_test(node: ast.AST) -> bool:
    from flow.traceability import _is_cocotb_test
    return isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)) and any(_is_cocotb_test(d) for d in node.decorator_list)


def _remarks(src: str) -> list[tuple[int, str]]:
    """``(first line, text)`` of each block of comments and each docstring. Tag lines are left out: they name requirements and say nothing."""
    out: list[tuple[int, str]] = []
    last = -9
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type == tokenize.COMMENT:
            text = t.string.lstrip("#").strip()
            if re.match(r"(?i)req:", text):
                last = -9
                continue
            if t.start[0] == last + 1 and out:
                out[-1] = (out[-1][0], out[-1][1] + " " + text)
            else:
                out.append((t.start[0], text))
            last = t.start[0]
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and (d := ast.get_docstring(node)):
            out.append((node.body[0].lineno, d))
    return out


def own_words(bench: Path) -> dict[str, dict[str, str]]:
    """``{requirement: {test name, or "*" for the whole file: the sentence}}`` where a bench file says that it cannot test a requirement that it tags."""
    try:
        src = Path(bench).read_text(errors="replace")
        tree, remarks = ast.parse(src), _remarks(src)
    except (OSError, SyntaxError, tokenize.TokenError):
        return {}
    tests = [n for n in ast.walk(tree) if _is_test(n)]
    lines = src.splitlines()

    def owner(at: int) -> str:
        for n in tests:
            first = min([d.lineno for d in n.decorator_list] + [n.lineno])
            while first > 1 and lines[first - 2].lstrip().startswith("#"):
                first -= 1
            if first <= at <= (n.end_lineno or n.lineno):
                return n.name
        return "*"
    out: dict[str, dict[str, str]] = {}
    for at, text in remarks:
        if _AFTER_ALL.search(text):
            continue
        for said in re.split(r"(?<=[.;])\s+(?=\S)", " ".join(text.split())):
            if _CANNOT.search(said):
                for rid in re.findall(_ID, said):
                    out.setdefault(rid, {}).setdefault(owner(at), said[:240])
    return out


# ---- which line of page 1 is which requirement -----------------------------------------------------------------------------------------

def _norm(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s).replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'")).strip().rstrip(".").lower()


def _figures(s: str) -> set[str]:
    said = re.sub(r"\([^()]*\)", " ", str(s)).lower()
    return set(re.findall(r"(?<![\w.])0x[0-9a-f]+", said)) | {str(float(x)) for x in re.findall(r"(?<![\w.])(?!0x)\d+(?:\.\d+)?", said)}


def _froms(r: dict[str, Any]) -> list[str]:
    f = r.get("from")
    return [str(i) for i in (f if isinstance(f, list) else [f] if f else [])]


def held(line: dict[str, Any], entries: dict[str, dict[str, Any]]) -> set[str]:
    """The customer's statements that a line rests on: its quotes stand in them or they in its quotes, whole or by a sentence (a quote may run over two statements)."""
    quotes = [_norm(q) for q in line.get("quotes") or []]
    quotes += [s for q in quotes for x in re.split(r"(?<=[.;?!])\s+", q) if len(s := _norm(x)) >= 20]
    return {i for i, e in entries.items() if (_in_piece(quotes, e) if "own" in e else
                                              (t := _norm(e.get("text"))) and any(q and (q in t or (len(t) >= 12 and t in q)) for q in quotes))}


def _in_piece(quotes: list[str], e: dict[str, Any]) -> bool:
    """Does a line rest on this piece of a sentence that was cut (brief 492)? One of its quotes holds a word that only this piece has."""
    text = str(e["sentence"]).replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'").lower()
    for q in quotes:
        at = text.find(q) if q else -1
        if at >= 0 and any(a < at + len(q) and b > at for a, b in e["own"]) or (len(text) >= 12 and text.rstrip(".") in q):
            return True
    return False


def lines_of(requirements: list[dict[str, Any]], entries: dict[str, dict[str, Any]], page: dict[str, Any]) -> dict[str, dict[str, bool]]:
    """``{requirement: {line id: is it the only requirement on that line?}}``. A line belongs to a requirement when both rest on the same statement of the customer's (the
    requirement's ``from``, the line's quotes). Words are not compared (brief 485): a requirement is a rewording, and two that share words are not the same."""
    out: dict[str, dict[str, bool]] = {}
    for x in page.get("lines") or []:
        if x.get("kind") == "settled":
            on = held(x, entries)
            mine = [str(r.get("id")) for r in requirements if on & set(_froms(r))]
            for rid in mine:
                out.setdefault(rid, {})[str(x["id"])] = len(mine) == 1
    return out


def outputs_of(spec: dict[str, Any]) -> list[str]:
    return [str(p["name"]) for p in spec.get("ports") or [] if isinstance(p, dict) and p.get("name") and str(p.get("direction") or p.get("dir")).lower() in ("out", "output", "inout")]


def _drives(r: dict[str, Any], outputs: list[str]) -> set[str]:
    """The outputs a requirement speaks of: those it creates and those its text names, one too many rather than one too few."""
    from flow import line_claims
    made = {str(v).split("[")[0] for c in r.get("creates") or [] if isinstance(c, dict) for v in c.values()}
    return (made & set(outputs)) | set(line_claims.named(str(r.get("text") or ""), outputs, loose=True))


# ---- the records of the run ------------------------------------------------------------------------------------------------------------

def records(design: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """What the run's folder holds about this design as it is now. Never raises: what cannot be read is as if it were not there."""
    design = Path(design)
    run = design.parent
    out: dict[str, Any] = {"lines": {}, "rows": {}, "why": STEP_OFF, "changes": _json(run.joinpath(*CHANGES)) or {}, "said": {}, "twice": set(),
                           "reqs": {str(r.get("id")): r for r in spec.get("requirements") or [] if isinstance(r, dict)}, "outputs": outputs_of(spec), "page": {}, "entries": {}, "claims": {}}
    names: list[str] = []
    for p in sorted((design / "tests").glob("*.py")):
        names += re.findall(r"^\s*async def (\w+)", p.read_text(errors="replace"), re.M) if not p.stem.endswith("_hw") else []
    out["twice"] = {n for n in names if names.count(n) > 1}           # a fault's record gives the bare name: one that two files have says nothing
    for p in sorted((design / "tests").glob("*.py")):
        if not p.stem.endswith("_hw"):
            for rid, by in own_words(p).items():
                out["said"].setdefault(rid, {}).update({k if k == "*" else f"{p.stem}.{k}": v for k, v in by.items()} if "*" not in by else {f"{p.stem}.*": by["*"]})
    two = _json(run / "customer_pages" / "page2.json")
    if not two or not two.get("rows"):
        return out
    try:
        from agent.graph import fault_step
        page = _json(run / "customer_pages" / f"page1_v{two.get('page1_version')}.json") or {}
        step = two.get("step") or {}
        if (step.get("rtl_sha"), step.get("bench_sha")) != (fault_step.rtl_sha(design), fault_step.bench_sha(design)):
            out["why"] = "the design or its bench changed since each line was broken on purpose"
            return out
        from flow import customer_ledger as cl
        ledger = _json(design / "build" / "trace" / "customer_ledger.json") or {}
        entries = {str(i): e for i, e in cl.statements(ledger).items()}
        if cl.pieces(ledger):                                 # brief 492: the links go to the pieces of a sentence that was cut
            from agent.graph import claims
            out["reqs"] = {i: {**r, "from": cl.resolve(ledger, _froms(r))} for i, r in out["reqs"].items()}
            for x in page.get("lines") or []:
                if got := claims.broken_of(run / "customer_pages" / "faults" / str(x["id"]), x, design, spec):
                    out["claims"][str(x["id"])] = got
        out["lines"], out["entries"] = lines_of(list(out["reqs"].values()), entries, page), entries
        out["page"] = {str(x["id"]): x for x in page.get("lines") or []}
        out["rows"] = {str(r["id"]): r for r in two["rows"]}
        out["why"] = "no line of page 1 quotes a statement of the customer's that this requirement is linked to"
    except Exception as e:                                    # noqa: BLE001 (words must never stop a report)
        out["why"] = f"the record of the lines broken on purpose could not be read ({type(e).__name__})"
    return out


def lines_broken(design: Path) -> bool:
    """Were the customer's lines broken on purpose in this run, as far as page 2's record goes?"""
    two = _json(Path(design).parent / "customer_pages" / "page2.json") or {}
    return any((r.get(k) or {}).get("mark") in ("yes", "not shown") for r in two.get("rows") or [] if r.get("judge") == "simulation" for k in ("first", "small"))


def _by_claims(rid: str, lid: str, got: dict[str, Any], said: dict[str, Any], rec: dict[str, Any]) -> str:
    """:func:`_alone` for a line whose statements were told apart (brief 492): "" when the very fault that was noticed broke every statement of the line that this requirement rests
    on, and this requirement as it is written, by the reading of the recordings (:func:`agent.graph.claims.ask_broken`); the outputs that moved must not speak against it."""
    from flow import line_claims as lc
    line, req = rec["page"].get(lid) or {}, rec["reqs"][rid]
    mine = sorted(held(line, rec["entries"]) & set(_froms(req)))
    read = lambda i: (said["items"].get(i) or {}).get("broken")     # noqa: E731
    if off := [i for i in mine if read(i) != "yes"]:
        return f"but the fault did not break, or is not known to have broken, the words it rests on (\"{rec['entries'][off[0]]['text']}\")"
    me = said["items"].get(rid) or {}
    if me.get("broken") != "yes" or me.get("part"):
        return ("but only a part of this requirement was broken: " + me["part"]) if me.get("broken") == "yes" else f"but the recordings do not show this requirement broken ({me.get('why') or 'no reading'})"
    first, drives = set((got.get("cover") or {}).get("broken") or []), _drives(req, rec["outputs"])
    if first and drives and not drives & first:
        return f"but it showed at {lc._and(sorted(first))}, not at {lc._and(sorted(drives))}, which this requirement speaks of"
    own = lc.claims(str(req.get("text") or ""))
    moved = got.get("seen")
    if moved and len(own["parts"]) > 1 and (still := sorted(n for n in lc.named("; ".join(own["parts"]), rec["outputs"], loose=True) if n not in {*moved["first"], *moved["later"]})):
        return f"but {lc._and(still)}, which this requirement speaks of too, did not change"
    if own["times"] or len(own["parts"]) > max(1, len(mine)):
        return "but this requirement says more than one thing, and the record does not tell which was broken"
    given = {f for i in mine for f in _figures(str(rec["entries"][i].get("text") or ""))}
    if not given & _figures(str(req.get("text"))) <= given & _figures(str(line.get("line"))):
        return "but the line and this requirement do not hold the same figures of the customer's"
    return ""


def _alone(rid: str, lid: str, got: dict[str, Any], rec: dict[str, Any]) -> str:
    """"" when the fault that was noticed in line ``lid`` broke this requirement and no other can be meant; else why that cannot be said. Read from the links, the ports each
    requirement drives, the recordings (:mod:`flow.line_claims`) and the customer's figures; no word of a model's is read."""
    from flow import line_claims as lc
    reqs, line = rec["reqs"], rec["page"].get(lid) or {}
    cov = got.get("cover") or lc.cover(str(line.get("line") or ""), [{"first": [], "later": [], "values": {}}], rec["outputs"])
    first = set(cov.get("broken") or [])
    drives = {r: _drives(reqs[r], rec["outputs"]) for r, on in rec["lines"].items() if lid in on and r in reqs}
    if first and drives.get(rid) and not drives[rid] & first:
        return f"but it showed at {lc._and(sorted(first))}, not at {lc._and(sorted(drives[rid]))}, which this requirement speaks of"
    others = sorted(r for r, d in drives.items() if r != rid and (not d or not first or d & first))
    if others:
        return f"but the customer's words behind this line are also behind {', '.join(others[:4])}{' and others' if len(others) > 4 else ''}, and the record does not tell which requirement was broken"
    clean = set(cov.get("clean") or [])
    if cov.get("cover") != lc.WHOLE and not (drives.get(rid, set()) & first and drives[rid] & first <= clean):
        return "but " + (cov.get("say") or "the line says more than one thing, and the record does not tell which was broken")
    mine = lc.claims(str(reqs[rid].get("text") or ""))
    if len(mine["parts"]) > 1 or mine["times"]:
        return "but this requirement says more than one thing, and the record does not tell which was broken"
    shared = [str(rec["entries"][i].get("text") or "") for i in held(line, rec["entries"]) & set(_froms(reqs[rid]))]
    given = {f for t in shared for f in _figures(t)}
    there, here = given & _figures(str(line.get("line"))), given & _figures(str(reqs[rid].get("text")))
    if not here <= there or (cov.get("cover") == lc.WHOLE and here != there):
        return "but the line and this requirement do not hold the same figures of the customer's"
    hit = drives.get(rid, set()) & first
    if any(len(lc.claims(t)["parts"]) > 1 and not (hit and all(lc.one_of(t, o, rec["outputs"]) for o in hit)) for t in shared):
        return "but the customer's sentence says more than one thing, and the record does not tell which was broken"
    return ""


def _faults(rid: str, tests: set[str], rec: dict[str, Any]) -> tuple[str, str]:
    """:data:`SHOWN` or :data:`UNSHOWN` for one requirement, and why. The lines it is linked to are read, the most telling first: one whose fault was noticed by a test that
    names this requirement, and of those the one that the fewest requirements share."""
    whys: list[tuple[int, int, str, str]] = []
    share = lambda lid: sum(lid in on for on in rec["lines"].values())     # noqa: E731
    for lid in sorted(rec["lines"].get(rid) or {}):
        row = rec["rows"].get(lid) or {}
        if row.get("judge") == "files":
            whys.append((2, share(lid), lid, f"line {lid} was compared with the design's files only: no fault was run against a test"))
            continue
        if row.get("judge") != "simulation":
            whys.append((4, share(lid), lid, f"line {lid}: {row.get('result') or 'nothing on record'}"))
            continue
        for kind in ("first", "small"):
            got = row.get(kind) or {}
            if not got:
                continue
            seen = sorted(tests & set(got.get("tests") or []) - rec["twice"])
            if got.get("mark") != "yes":
                whys.append((3, share(lid), lid, f"line {lid}: {got.get('text')}"))
            elif not seen:
                whys.append((1, share(lid), lid, f"a fault in line {lid} was noticed, but by no test that names this requirement"))
            elif why := (_by_claims(rid, lid, got, rec["claims"][lid][kind], rec) if kind in rec["claims"].get(lid, {}) else _alone(rid, lid, got, rec)):
                whys.append((0, share(lid), lid, f"line {lid} was broken on purpose and {seen[0]}, which names this requirement, failed, {why}"))
            else:
                more = "; the smallest fault was not noticed" if kind == "first" and (row.get("small") or {}).get("mark") == "not shown" else ""
                return SHOWN, f"line {lid} was broken on purpose and {seen[0]} failed{more}"
    return UNSHOWN, min(whys)[3] if whys else rec["why"]


def of_simulation(rid: str, tests: list[str], rec: dict[str, Any]) -> tuple[str, str]:
    """The word for one requirement whose ``tests`` (``module.name``) all passed, and the reason."""
    noted = rec["said"].get(rid) or {}
    left = [t for t in tests if t not in noted and f"{t.rsplit('.', 1)[0]}.*" not in noted]
    if tests and not left:
        return UNCHECKED, f"the bench says of itself: \"{next(iter(noted.values()))}\""
    change = (rec["changes"].get("requirements") or {}).get(rid) or {}
    if change.get("verdict") in ("narrower", "cannot tell"):
        return PARTLY, str(change.get("why") or "")
    word, why = _faults(rid, {t.rsplit(".", 1)[-1] for t in left}, rec)
    if change.get("verdict") == NOT_COMPARED and word != SHOWN:
        why = f"{why}; its test was changed after it had run, and was {NOT_COMPARED} ({change.get('why')})"
    return word, why


# ---- the report's rows -----------------------------------------------------------------------------------------------------------------

def _simulated(m: dict[str, Any]) -> bool:
    """Does this method rest on a simulation that passed? Also one that was re-planned: its replacement is what ran."""
    if m.get("status") == "replaced":
        return (m.get("replacement") or {}).get("by") == "simulation" and m["replacement"].get("result") == "pass"
    ran = [e for e in m.get("evidence") or [] if e.get("result") == "pass"]
    instead = bool(ran) and all(re.search(r"^replan .*->\s*simulation$", str(e.get("how") or "")) for e in ran)      # a trace from before brief 416 calls this a pass of the first method
    return m.get("status") == "pass" and (m.get("method") == "simulation" or instead)


def mark(design: Path, rows: list[dict[str, Any]], spec: dict[str, Any]) -> dict[str, int]:
    """Give every row of the requirements report its ``word`` and ``word_why``, and each simulated method its own. ``result`` stays what the gates read: ``pass``
    there means that the tag and the pass are there. Returns how many rows read each word."""
    rec = records(design, spec)
    counts: dict[str, int] = {}
    for r in rows:
        found = []
        for m in r["methods"]:
            m.pop("word", None)
            m.pop("word_why", None)
            if _simulated(m):
                m["word"], m["word_why"] = of_simulation(r["id"], [e["name"] for e in m["evidence"] if e.get("result") == "pass"], rec)
                found.append((m["word"], m["word_why"]))
        r["word"], r["word_why"] = r["result"], r["reason"]
        files = [lid for lid in sorted(rec["lines"].get(r["id"]) or {}) if (rec["rows"].get(lid) or {}).get("judge") == "files" and "comparison only" in str(rec["rows"][lid].get("result"))]
        if r["result"] == "not shown" and files:
            r["word_why"] += f"; page 2 compares line {files[0]} with the design's files"
        if r["result"] == "pass" and found:
            r["word"], r["word_why"] = min(found, key=lambda x: _ORDER.index(x[0]))
            own = [m["method"] for m in r["methods"] if m["status"] == "pass" and "word" not in m] + (["instrument"] if (r.get("lab") or {}).get("status") == "pass" else [])
            if own:
                r["word_why"] += f"; {', '.join(own)}: pass"
        counts[r["word"]] = counts.get(r["word"], 0) + 1
    return counts


def empty_names(design: Path) -> tuple[list[dict[str, Any]], str]:
    """The names a requirement creates that nothing in the RTL as it is now was seen to stand for, and why the record could not be read ("" when it could, or
    when there is none)."""
    rec = _json(Path(design).parent / NAMES)
    if not rec:
        return [], ""
    try:
        from agent.graph import fault_step
        if rec.get("rtl_sha") != fault_step.rtl_sha(Path(design)):
            return [], ""
        return [r for r in rec.get("names") or [] if not r.get("counts")], ""
    except Exception as e:                                    # noqa: BLE001 (words must never stop a report)
        return [], f"{type(e).__name__}: {e}"[:200]


def headline(total: int, counts: dict[str, int]) -> str:
    """The first line of the report. A bare "passed" stands only for formal, analysis and board evidence."""
    n = lambda k: counts.get(k, 0)                            # noqa: E731
    out = [f"{n(SHOWN)} of {total} requirements shown by a test that failed when the requirement was broken on purpose"]
    out += [f"{n(k)} {said}" for k, said in ((UNSHOWN, "with a passed test that was not shown to fail"), (PARTLY, PARTLY), (UNCHECKED, UNCHECKED)) if n(k)]
    if n("pass"):
        out.append(f"{n('pass')} passed by a proof, an analysis or the board")
    return "; ".join([*out, f"{n('pending')} pending", f"{n('fail')} failed", *([f"{n('not shown')} with no check that looks at them"] if n("not shown") else [])])


def gaps(rep: dict[str, Any]) -> list[tuple[str, str]]:
    """``(about, text)`` for the handover: what a reader of a green run has to know. Empty for a report made before this brief."""
    def ids(word: str) -> list[dict]:
        return [r for r in rep.get("requirements") or [] if word in (r.get("word"), *(m.get("word") for m in r.get("methods") or []))]
    out = []
    if rows := ids(UNCHECKED):
        out.append(("requirements_not_checked", "the simulation bench says itself that it cannot test these requirements, although a passing test carries their numbers: "
                    + "; ".join(f"{r['id']}, {_why(r, UNCHECKED)}" for r in rows)))
    if rows := ids(PARTLY):
        out.append(("requirements_partly_checked", "the bench was changed after it had run, and now checks these requirements less, or it cannot be told: "
                    + "; ".join(f"{r['id']}, {_why(r, PARTLY)}" for r in rows)))
    if rows := ids(UNSHOWN):
        out.append(("requirements_not_shown_to_fail", f"a test that names them passed, and nothing shows that it would fail without them: {', '.join(r['id'] for r in rows)}. "
                    "REQUIREMENTS_REPORT.md gives the reason, row by row"))
    return out


def _why(r: dict[str, Any], word: str) -> str:
    return next((str(m.get("word_why")) for m in r["methods"] if m.get("word") == word), "").rstrip(".")
