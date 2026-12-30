"""``--customer-pages on`` (brief 461): two sheets for the person who asked. docs/customer_pages.md.

- **Page 1**, when stage 0 has passed and before anything is built: the requirement lines, each with the customer's own words it rests on, its check and
  what the check must catch; what needs the customer's decision (with every contradiction between two of the customer's own passages, both quoted); what
  the engineer assumed; and what was left off the table. With a person as customer the run pauses for a signature or for changes. With a simulated
  customer, or none, the page is stored, says that no person signed it, and the run goes on.
- **Page 2**, when stage 2 has passed: for every settled line the result, whether the design's own bench was shown to fail when the line was broken on
  purpose (:mod:`agent.graph.fault_step`), and what was not run. Every row is worked out from the stored records each time the page is written, so a "yes"
  without a failing run behind it, or with another design, bench or line than the present one, cannot be printed.

Nothing here is a gate. One node after the review does it; without the switch the graph has no such node. Records: ``<run>/customer_pages/``, outside the
design, where no role can read."""

from __future__ import annotations

import html
import json
import re
import shutil
import time
from pathlib import Path
from typing import Any, Callable

from agent.core.prompts import load as _p
from agent.graph import answers_kept, claims, fault_step, own_choices
from agent.graph.fault_step import line_sha, read, sha
from flow import line_claims, planned_fault

WRITER, MEND, EARLIER = "graph/customer_pages/page_system", "graph/customer_pages/page_mend", "graph/customer_pages/page_earlier"
READINGS = "graph/customer_pages/readings_system"
PROMPTS = (WRITER, MEND, EARLIER, READINGS, *fault_step.PROMPTS)
MAX_LINES, MAX_DECISIONS, ASKS = 20, 5, 3
ORDER = {"decision": 0, "settled": 1, "assumed": 2}
JUDGES = ("simulation", "files", "hardware")
UNSIGNED = "Not signed by a person"


def on(cfg: Any) -> bool:
    return getattr(cfg, "customer_pages", "off") == "on"


def refusals(cfg: Any) -> list[str]:
    """Why a run cannot start with ``--customer-pages on`` (empty: it can)."""
    if not on(cfg):
        return []
    why = []
    if tuple(cfg.services) != ("req", "design", "verif"):
        why.append("--customer-pages on needs all three services (it follows the customer's lines through a design and a bench of the run's own)")
    if getattr(cfg, "hdl", "sv") != "sv":
        why.append("--customer-pages on works on SystemVerilog designs only")
    for name in ("concurrency", "hier", "soc"):
        if getattr(cfg, name, "off") != "off":
            why.append(f"--customer-pages on cannot run with --{name} on (not built or tested together)")
    if getattr(cfg, "interview", "off") == "on" and not answers_kept.on(cfg):
        why.append("--customer-pages on with --interview on needs the harness's record of the answers (switch answers_kept): a change asked for on page 1 goes there")
    try:
        limits_of(cfg)
    except ValueError as e:
        why.append(str(e))
    try:
        for name in PROMPTS:
            _p(name)
    except Exception as e:                                   # noqa: BLE001
        why.append(f"--customer-pages on needs its private prompts, which the pinned knowledge commit does not give: {e}")
    return why


def limits_of(cfg: Any) -> dict[str, int]:
    """The limits of the fault step: the defaults with ``--customer-pages-limit NAME=N`` over them."""
    out = dict(fault_step.LIMITS)
    for item in getattr(cfg, "customer_pages_limits", ()) or ():
        k, _, v = str(item).partition("=")
        if k not in out or not v.isdigit():
            raise ValueError(f"--customer-pages-limit {item}: give NAME=N with NAME one of {', '.join(out)}")
        out[k] = int(v)
    return out


def folder(rt: Any) -> Path:
    return Path(rt.run_dir) / "customer_pages"


def load_state(rt: Any) -> dict:
    return read(folder(rt) / "state.json") or {"version": 0, "words_sha": None, "signed": None, "used": {}, "step": None}


def save_state(rt: Any, st: dict) -> None:
    fault_step._write(folder(rt) / "state.json", st)


def _log(rt: Any, event: str, **kw: Any) -> None:
    from agent.graph.run import log_routing_event
    log_routing_event(rt, event, **kw)


# ---- the customer's words --------------------------------------------------------------------------------------------------------------

def words(rt: Any) -> list[dict]:
    """The request (R) and each answer the customer gave (A1, A2, ...), from the harness's own record."""
    sm = Path(rt.design) / "spec.md"
    out = [{"ref": "R", "text": sm.read_text(errors="replace") if sm.is_file() else "", "question": None}]
    for q in answers_kept.load(rt.run_dir):
        if q.get("status") in answers_kept.SETTLED and q.get("answer") is not None:
            out.append({"ref": f"A{len(out)}", "text": str(q["answer"]), "question": str(q.get("question") or ""), "accepted": q.get("status") == "waived"})
    return out


def words_text(ws: list[dict]) -> str:
    out = ["### The customer's request (R)\n", ws[0]["text"], "\n### Questions the builder asked, and the customer's answers\n",
           "Only the request and the lines after \"Customer:\" are the customer's words.\n"]
    for w in ws[1:]:
        out += [f"Q{w['ref'][1:]} (builder): {w['question']}", f"   Customer{' (accepted the default)' if w.get('accepted') else ''}: {w['text']}\n"]
    return "\n".join(out)


def _norm(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s).replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'")).strip()


def where(ws: list[dict], quote: str) -> list[str]:
    q = _norm(quote)
    return [w["ref"] for w in ws if len(q) >= 6 and q in _norm(w["text"])]


def _count(s: Any) -> int:
    return len(str(s).split())


# ---- page 1 ----------------------------------------------------------------------------------------------------------------------------

def faults(p: Any, ws: list[dict]) -> list[str]:
    """What code finds wrong with a page as the model wrote it."""
    out: list[str] = []
    try:
        rows = p["lines"]
        if len(rows) > MAX_LINES:
            out.append(f"{len(rows)} lines; at most {MAX_LINES}")
        if (n := sum(x["kind"] == "decision" for x in rows)) > MAX_DECISIONS:
            out.append(f"{n} decision lines; at most {MAX_DECISIONS}")
        if not str(p.get("title") or "").strip():
            out.append("no title")
        for i, x in enumerate(rows, 1):
            t = f"line {i} ({x['line'][:50]}...)"
            quotes = x.get("quotes") or []
            if x["kind"] not in ORDER:
                out.append(f"{t}: unknown kind")
            if _count(x["line"]) > 36:
                out.append(f"{t}: {_count(x['line'])} words; at most 30")
            out += [f"{t}: this quote is not in the customer's words, character by character: {q!r}" for q in quotes if not where(ws, q)]
            if x["kind"] == "settled":
                if not quotes:
                    out.append(f"{t}: no quote")
                if x.get("judge") not in JUDGES:
                    out.append(f"{t}: judge must be simulation, files or hardware")
                if not x.get("check") or not x.get("must_fail_if"):
                    out.append(f"{t}: check or must_fail_if missing")
                if _count(x.get("check", "")) > 27:
                    out.append(f"{t}: check has {_count(x['check'])} words; at most 22")
                if _count(x.get("must_fail_if", "")) > 15:
                    out.append(f"{t}: must_fail_if has {_count(x['must_fail_if'])} words; at most 12")
                if x.get("judge") == "files" and (not x.get("facts") or any(f.get("what") not in planned_fault.FACTS or not f.get("name") or f.get("value") in (None, "")
                                                                            for f in x["facts"])):
                    out.append(f"{t}: a files line needs facts, each with what ({', '.join(planned_fault.FACTS)}), name and value")
            if x["kind"] == "decision" and not x.get("choices"):
                out.append(f"{t}: no choices")
            if x.get("conflict") and len(quotes) < 2:
                out.append(f"{t}: a contradiction needs both passages quoted")
            if x["kind"] == "assumed" and x.get("value") in (None, ""):
                out.append(f"{t}: no value")
    except (KeyError, TypeError, AttributeError) as e:
        out.append(f"malformed: {type(e).__name__} {e}")
    return out


def _json_of(text: str) -> Any:
    b = re.findall(r"```(?:json)?\s*\n(.*?)\n\s*```", text, re.S)
    return json.loads(max(b, key=len) if b else text)


def number(rows: list[dict], earlier: dict | None) -> None:
    """Ids for the lines. In a first version in order of the page. Later, a line keeps the id it had (its ``was``, or the same words), a new line takes the next
    free one: a row of page 2 never moves to another requirement."""
    if not earlier:
        for i, x in enumerate(rows, 1):
            x["id"] = f"L{i:02d}"
        return
    old = {x["id"]: x for x in earlier["lines"]}
    by_text = {_norm(x["line"]): k for k, x in old.items()}
    top = max([int(k[1:]) for k in [*old, *earlier.get("ids_used", [])]] or [0])
    taken: set[str] = set()
    for x in rows:
        k = by_text.get(_norm(x["line"])) or str(x.get("was") or "")
        if k not in old or k in taken:
            top += 1
            k = f"L{top:02d}"
        x["id"] = k
        taken.add(k)


# ---- what page 1 takes from the record (brief 485) ---------------------------------------------------------------------------------------

_PIN = r"([A-HJ-NPR-WY]{1,2}\d{1,2})"


def _spec(rt: Any) -> dict:
    import yaml
    try:
        s = yaml.safe_load((Path(rt.design) / "spec.yaml").read_text())
        return s if isinstance(s, dict) else {}
    except (OSError, yaml.YAMLError):
        return {}


def pins_of(rt: Any, spec: dict) -> dict[str, str]:
    """``{port, or port[bit]: package pin}`` for the ports whose board resource the specification names (``role: JB[1]``), by the board's own pin file. A port it does not
    settle is left out."""
    from agent.core import constraints as con
    from tools.inventory_check import parse_xdc
    try:
        board = Path(rt.session.root) / "boards" / str(spec.get("board"))
        import yaml
        master = parse_xdc((board / yaml.safe_load((board / "board.yaml").read_text())["master_xdc"]).read_text())[0]
        cat = con.resource_catalogue(board)
    except Exception:                                         # noqa: BLE001 (a board without a readable pin file: no pin is printed)
        return {}
    out: dict[str, str] = {}
    for p in spec.get("ports") or []:
        if not isinstance(p, dict) or not p.get("name"):
            continue
        said = next((str(p[k]).strip() for k in ("role", "pin", "board_port", "resource") if p.get(k)), "")
        m = re.fullmatch(r"(\w+)(?:\[(\d+)(?::(\d+))?\])?", said)
        if re.fullmatch(_PIN, said):
            out[p["name"]] = said
        elif m and m.group(1).lower() in cat:
            have = cat[m.group(1).lower()]
            lo, hi = sorted((int(m.group(2)), int(m.group(3) or m.group(2)))) if m.group(2) else (min(have), max(have))
            got = [have.get(i) for i in range(lo, hi + 1)]
            if all(g in master for g in got):
                out.update({(p["name"] if len(got) == 1 else f"{p['name']}[{i}]"): master[g][0] for i, g in enumerate(got)})
    return out


def _pairs(text: str, pins: dict[str, str]) -> list[tuple[re.Match, str]]:
    """Each place where a text gives a package pin for a port: ``(the match, the port)``; group 1 is the pin as written."""
    return [(m, n) for n in pins for m in re.finditer(r"(?<![\w.])" + re.escape(n) + r"(?![\w\[])`?\s*(?:=|:|->|\b(?:is|on|at|to|uses|drives)\b)?\s*(?:the\s+)?(?:pin\s+)?" + _PIN + r"\b", str(text))]


def _pins_right(text: str, pins: dict[str, str], ws: list[dict], wrong: list[dict], where_: str) -> str:
    """``text`` with every pin that the record gives otherwise put right, unless the customer's own words name that pin; both cases go into ``wrong``."""
    for m, n in sorted(_pairs(text, pins), key=lambda x: -x[0].start(1)):
        if m.group(1) != pins[n]:
            own = any(re.search(r"\b" + m.group(1) + r"\b", w["text"]) for w in ws)
            wrong.append({"where": where_, "written": f"{n} {m.group(1)}", "record": f"{n} {pins[n]}", "printed": "the customer's own words" if own else "the record"})
            if not own:
                text = text[:m.start(1)] + pins[n] + text[m.end(1):]
    return text


def _facts_right(x: dict, spec: dict, pins: dict[str, str], ws: list[dict], wrong: list[dict]) -> None:
    """The figures a "files" line is compared with: the customer's own, or else the record's."""
    from flow import witness
    period = {str(c.get("port") or c.get("name")): c.get("period_ns") or (1000 / float(c["freq_mhz"]) if c.get("freq_mhz") else None) for c in spec.get("clocks") or [] if isinstance(c, dict)}
    params = {k: witness._value(v) for k, v in (spec.get("parameters") or {}).items()} if isinstance(spec.get("parameters"), dict) else {}
    for f in x.get("facts") or []:
        have = {"pin": pins, "clock_period_ns": period, "parameter_default": params}[f["what"]].get(str(f["name"]))
        if have is not None and not planned_fault._same(have, f["value"]):
            own = any(re.search(r"(?<![\w.])" + re.escape(str(f["value"])) + r"(?![\w.])", q) for q in x.get("quotes") or [])
            wrong.append({"where": x["line"], "written": f"{f['name']} {f['value']}", "record": f"{f['name']} {have}", "printed": "the customer's own words" if own else "the record"})
            if own:
                x["note"] = f"the specification holds {have}, not {f['value']}"
            else:
                x["note"] = f"{f['name']}: {have}, from the specification"
                f["value"] = str(have)


def _covers(x: dict, q: dict) -> bool:
    """Is a writer's assumed row about the point that this recorded question settled? Two or more figures that all stand in the record, or half of the row's words."""
    from flow.requirements_report import _coverage, _tokens
    row, rec = f"{x['line']} {x['value']}", f"{q.get('question')} {q.get('answer')}"
    figs = lambda t: set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?", t))     # noqa: E731
    return (len(figs(row)) >= 2 and figs(row) <= figs(rec)) or _coverage(_tokens(row), _tokens(rec)) >= 0.5


def from_record(rt: Any, rows_: list[dict], ws: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """``(rows, what is left off the table, disagreements)``: the writer's rows with the record put in the place of its own words. Every default that nobody confirmed is a row of its
    own, the high-risk ones first; every question the specification leaves open is a decision; what the writer assumed about the same points is replaced; what it assumed
    beyond them is kept and marked as its own proposal. Code only, and no line of the customer's is dropped or reworded, but for a pin that the record gives otherwise."""
    spec, wrong, left = _spec(rt), [], []
    pins = pins_of(rt, spec)
    kept = answers_kept.load(rt.run_dir)
    from flow.requirements_report import LEFT_OPEN
    taken = [q for q in spec.get("resolved_questions") or [] if isinstance(q, dict) and q.get("status") == "defaulted" and q.get("question")]
    kept = [k for k in kept if not (k.get("question") in {q["question"] for q in taken} and LEFT_OPEN.search(str(k.get("answer"))))]      # "not specified" is no answer: what was taken instead is
    kept += [q for q in taken if q["question"] not in {k.get("question") for k in kept}]
    record = [q for q in kept if q.get("status") not in answers_kept.SETTLED and q.get("answer") is not None]
    record += [{"question": q.get("question"), "answer": q.get("default"), "risk": q.get("risk"), "open": q["unsettled"]} for q in kept
               if q.get("unsettled") and q.get("default") and q.get("status") in answers_kept.SETTLED]
    loose = [q for q in spec.get("open_questions") or [] if isinstance(q, dict) and q.get("question")]
    from agent.graph import requirements as RQ
    record += [{"question": q["question"], "answer": q.get("default") or q.get("proposed_default"), "risk": q.get("risk") or RQ.classify(str(q["question"])).cls} for q in loose
               if (q.get("default") or q.get("proposed_default")) and q["question"] not in {r["question"] for r in record}]       # nobody was asked: the proposal stands
    rank = {"high": 0, "medium": 1, None: 1, "low": 2}
    record.sort(key=lambda q: rank.get(q.get("risk"), 1))
    names = [str(p["name"]) for p in spec.get("ports") or [] if isinstance(p, dict) and p.get("name")]
    on_pins = next((q for q in record if re.search(r"\bpins?\b", str(q["question"]), re.I) and sum(bool(re.search(r"\b" + re.escape(n) + r"\b", str(q["answer"]))) for n in names) >= 2), None)
    table = ", ".join(f"{k} {v}" for k, v in pins.items())
    out = []
    for x in rows_:
        for k in ("line", "check", "must_fail_if"):
            if x.get(k):
                x[k] = _pins_right(x[k], pins, ws, wrong, x["line"])
        if x["kind"] == "settled":
            _facts_right(x, spec, pins, ws, wrong)
        if x["kind"] == "assumed":
            text = f"{x['line']} {x['value']}"
            hit = ({"question": "the board pins", "answer": table} if _pairs(text, pins) else next((q for q in record if q is not on_pins and _covers(x, q)), None))
            if hit:
                _pins_right(text, pins, ws, wrong, x["line"])
                wrong.append({"where": x["line"], "written": str(x["value"]), "record": f"{hit['question']}: {hit['answer']}", "printed": "the record"})
                continue
            x["source"] = "writer"
        out.append(x)
    ask = lambda q: t if len((t := " ".join(str(q["question"]).split())).split()) <= 45 or "?" not in t else t[:t.index("?") + 1]     # noqa: E731 (a long question: its first sentence)
    low = [q for q in record if q.get("risk") == "low"]
    for q in record:
        if q in low and q is not on_pins:
            left.append({"what": f"{ask(q)} Taken: {q['answer']}", "why": "from the record: nobody answered; low risk"})
            continue
        value = str(q["answer"]) + (f" Package pins, by the board's own file: {table}." if q is on_pins and table else "")
        out.append({"kind": "assumed", "line": ask(q), "value": value, "quotes": [], "source": "record", "risk": q.get("risk") or "not classed",
                    **({"open": str(q["open"])} if q.get("open") else {})})
    if table and not on_pins:
        out.append({"kind": "assumed", "line": "Board pins, as the specification has them", "value": table, "quotes": [], "source": "record", "risk": "not classed"})
    out += [{"kind": "decision", "line": str(q["question"]), "quotes": [], "source": "record", "choices": ["say it in your own words"]} for q in loose
            if not (q.get("default") or q.get("proposed_default"))]
    return out, left, wrong


def assumptions(rt: Any) -> list[str]:
    """What the specification says it assumes, in its words."""
    a = _spec(rt).get("assumptions") or []
    return [" ".join(str(x.get("assumption") if isinstance(x, dict) else x).split()) for x in a if (x.get("assumption") if isinstance(x, dict) else x)]


# ---- what a role asks the customer to confirm (brief 485) ----------------------------------------------------------------------------------

_WHO = r"\b(?:owner|customer|user|you)\b"
_ASKS = re.compile(r"(?i)" + _WHO + r"[^.\n]{0,60}\bconfirm|\bconfirm(?:ation|ed)?\b[^.\n]{0,40}\b(?:by|from)\b[^.\n]{0,10}" + _WHO + r"|" + _WHO + r"(?:'s)? confirmation\b|\bbefore approving\b")


def asks_in(text: str) -> list[str]:
    """The passages of a role's last message that ask the customer to confirm something: a heading with the list under it, one item each point, or else the sentence itself."""
    lines_, heads, plain = str(text or "").splitlines(), [], []
    for i, ln in enumerate(lines_):
        if not _ASKS.search(ln):
            continue
        clean = lambda s: " ".join(re.sub(r"^\s*(?:[-*]|\d+\.)\s+|[*`#]", "", s).split())     # noqa: E731
        if re.match(r"\s*(?:#+\s|\*\*)", ln):
            under = []
            for x in lines_[i + 1:]:
                if re.match(r"\s*(?:[-*]|\d+\.)\s+\S", x):
                    under.append(clean(x))
                elif x.strip() or under:
                    break
            head = clean(ln)
            numbered = bool(re.search(r"(?m)^\s*1\.\s", "\n".join(lines_[i + 1:i + 3])))
            heads += [f"{head.rstrip(':')}: {u}" for u in under] if numbered else [f"{head.rstrip(':')}: {' '.join(under)}".rstrip(": ")]
        else:
            plain += [clean(s) for s in re.split(r"(?<=[.!?])\s+", ln) if _ASKS.search(s)]
    return heads or plain


def note_asks(rt: Any, role: str, stage: str, text: str) -> None:
    """Keep what a role's last message asks the customer to confirm; a later message of the same role at the same stage takes its place."""
    try:
        p = folder(rt) / "asked.json"
        kept = [x for x in read(p) or [] if (x["role"], x["stage"]) != (role, stage)]
        new = [{"role": role, "stage": stage, "text": t} for t in asks_in(text)]
        if new or p.is_file():
            fault_step._write(p, kept + new)
    except Exception as e:                                    # noqa: BLE001 (the pages must never stop a run)
        _log(rt, "customer_page_asks_missing", role=role, error=f"{type(e).__name__}: {e}"[:200])


def asked(rt: Any) -> list[dict]:
    return read(folder(rt) / "asked.json") or []


ROLE_NAMES = {"clarify": "The writer of the specification", "rtl": "The designer", "model": "The writer of the reference model", "tests": "The writer of the bench"}


def _asked_rows(rt: Any, words_: int | None = None) -> list[tuple[str, str]]:
    return [("", f"{ROLE_NAMES.get(x['role'], x['role'])}: " + (_short(x["text"], words_) if words_ else x["text"])) for x in asked(rt)]


def make_page1(rt: Any, st: dict, ask: Callable[[str, str, str], str]) -> dict:
    """Page 1 for the customer's words as they are now; written once for the same words. Raises :class:`fault_step.NoAnswer` when no usable page came."""
    ws = words(rt)
    key = sha(json.dumps(ws, sort_keys=True))
    if st["version"] and st["words_sha"] == key and (kept := page1(rt, st)):
        return kept
    earlier = page1(rt, st)
    src = "# THE CUSTOMER'S WORDS\n\n" + words_text(ws)
    if earlier:
        shown = [{k: v for k, v in x.items() if k != "was"} for x in earlier["lines"] if x.get("source") != "record"]
        src += _p(EARLIER).replace("{page}", json.dumps({"title": earlier["title"], "lines": shown, "left_out": earlier["left_out"]}, indent=1))
    if claims.on(rt.cfg, "split"):
        src += claims.for_writer(rt)                          # brief 492: the customer's separate statements
    say, best = src, None
    for n in range(1, ASKS + 1):
        a = ask(WRITER, say, f"page1_v{st['version'] + 1}_{n}")
        try:
            p, wrong = (d := _json_of(a)), faults(d, ws)
        except ValueError as e:
            p, wrong = None, [f"not JSON: {e}"]
        if p is not None and not any(w.startswith("malformed") for w in wrong) and (best is None or len(wrong) <= len(best[1])):
            best = (p, wrong)
        if not wrong:
            break
        say = src + _p(MEND).replace("{answer}", a).replace("{faults}", "- " + "\n- ".join(wrong))
    if best is None:
        raise fault_step.NoAnswer("no page 1 came that code could read")
    p, wrong = best
    left = [{"what": str(x.get("what") if isinstance(x, dict) else x), "why": str(x.get("why") or "") if isinstance(x, dict) else ""} for x in p.get("left_out") or []]
    for x in p["lines"]:
        x["quotes"] = [q for q in x.get("quotes") or [] if where(ws, q)]
    # a settled line that rests on none of the customer's words, or that cannot be checked as it stands, comes off the table and is listed under it
    for x in p["lines"]:                                      # a page code could not get mended is still printed: what is missing is said, not guessed
        if x["kind"] == "decision":
            c = x.get("choices") or ["say it in your own words"]
            x["choices"] = [str(y) for y in c] if isinstance(c, list) else [str(c)]
        if x["kind"] == "assumed" and x.get("value") in (None, ""):
            x["value"] = "not stated"
    known = [x for x in p["lines"] if x["kind"] in ORDER]
    left += [{"what": x["line"], "why": "taken off by code: of no known kind"} for x in p["lines"] if x not in known]
    p["lines"] = known
    good = [x for x in p["lines"] if x["kind"] != "settled" or (x["quotes"] and x.get("judge") in JUDGES and x.get("check") and x.get("must_fail_if")
                                                                  and (x["judge"] != "files" or not faults({"title": "t", "lines": [x]}, ws)))]
    good.sort(key=lambda x: ORDER[x["kind"]])
    over = good[MAX_LINES:]
    left += [{"what": x["line"], "why": "taken off by code: it does not rest on your words, or names no check"} for x in p["lines"] if x not in good]
    left += [{"what": x["line"], "why": "taken off by code: the page is full"} for x in over]
    good, off, wrong_figures = from_record(rt, good[:MAX_LINES], ws)
    left += off
    if claims.on(rt.cfg, "choices"):                          # brief 492: a choice of the agent's that undercuts the customer's words is his to decide
        good = own_choices.on_page(rt, good, ws, ask, f"own_choices_page1_v{st['version'] + 1}")
    good.sort(key=lambda x: ORDER[x["kind"]])
    number(good, earlier)
    st.update(version=st["version"] + 1, words_sha=key, signed=None)
    page = {"title": str(p.get("title") or rt.design.name), "version": st["version"], "words_sha": key, "lines": good, "left_out": left,
            "ids_used": sorted({*(earlier or {}).get("ids_used", []), *[x["id"] for x in (earlier or {}).get("lines", [])], *[x["id"] for x in good]}),
            "refs": {x["id"]: list(dict.fromkeys(r for q in x["quotes"] for r in where(ws, q)[:1])) for x in good},
            "quoted": {x["id"]: [[(where(ws, q) or ["?"])[0], q] for q in x["quotes"]] for x in good if x.get("conflict")},
            "faults_left": wrong, "assumptions": assumptions(rt), "disagreements": wrong_figures}
    if claims.on(rt.cfg, "split") and (n := claims.counted(rt, page, _spec(rt))):
        page["statements"] = n
    if wrong_figures:
        _log(rt, "customer_page1_figures", version=page["version"], disagreements=wrong_figures)
    fault_step._write(folder(rt) / f"page1_v{st['version']}.json", page)
    save_state(rt, st)
    return page


def page1(rt: Any, st: dict) -> dict | None:
    return read(folder(rt) / f"page1_v{st['version']}.json") if st.get("version") else None


# ---- page 2 ----------------------------------------------------------------------------------------------------------------------------

def _behind(rt: Any, x: dict, kind: str) -> tuple[dict | None, str]:
    """The record of one fault of one line and why it cannot be used ("" when it can), from the files on disk and the design as it is now."""
    base = folder(rt) / "faults" / x["id"] / kind
    f = read(base / "fault.json")
    if not f:
        gone = any(base.parent.glob(f"{kind}.old*/fault.json"))      # a try that was cut short left no finished record: nothing to void
        return None, "void: the line, the design or its bench changed after it was tried" if gone else ""
    if f.get("line_sha") != line_sha(x):
        return f, "void: this line changed after it was tried"
    if f.get("rtl_sha") != fault_step.rtl_sha(rt.design):
        return f, "void: the design changed after it was tried"
    if f.get("bench_sha") != fault_step.bench_sha(rt.design):
        return f, "void: the bench changed after it was tried"
    return f, ""


def shown(rt: Any, x: dict, kind: str, step: dict | None) -> dict[str, Any]:
    """``{"mark": "yes"|"not shown"|"no fault made"|"not tried"|"void", "text", "tests", "fault"}`` for one fault of one line (``fault``: what was done to the
    design, in the words of whoever made it). "yes" is worked out here and nowhere else: it needs, on disk, a witness that differs, the judge's yes, and a bench result of that very faulty copy with a failing test in it, beside a
    passing result of the same bench on the delivered design."""
    if step and step["status"] == "harness fault":            # nothing the step found is used, also what it found before the fault
        return {"mark": "not tried", "text": "not tried: the fault step failed (see below)", "tests": [], "fault": None}
    f, stale = _behind(rt, x, kind)
    if stale:
        return {"mark": "void", "text": stale, "tests": [], "fault": None}
    if not f:
        why = (step or {}).get("not_tried", {}).get(f"{x['id']}/{kind}") or ("the fault step has not run" if not step else "no record of a try: harness fault")
        return {"mark": "not tried", "text": f"not tried: {why}", "tests": [], "fault": None}
    said = " ".join(str(f.get("fault") or "no description").split()).rstrip(".")
    if f["status"] == "no fault made":
        return {"mark": "no fault made", "text": "no fault made: " + _short(str(f.get("why") or "").split("\n")[0], 14), "tests": [], "fault": None}
    base = folder(rt) / "faults" / x["id"] / kind
    t = base / f"try{f['try']}"
    if f["status"] == "uncounted":
        return {"mark": "no fault made", "text": "no fault made that clearly breaks this line; tried", "tests": [], "fault": said}
    a, b, j = read(t / "delivered.json"), read(t / "changed.json"), read(t / "judge.json")
    from flow import witness
    if not a or not b or not witness.difference(a, b):
        return {"mark": "not shown", "text": "not shown: no recorded difference at the ports (harness fault)", "tests": [], "fault": said}
    if not j or j.get("breaks_line") != "yes":
        return {"mark": "not shown", "text": "not shown: no reader's verdict that the fault breaks this line (harness fault)", "tests": [], "fault": said}
    d, r = read(folder(rt) / "faults" / "delivered" / "bench.json"), read(base / "bench.json")
    if not d or d.get("status") != "pass" or (d.get("rtl_sha"), d.get("bench_sha")) != (f["rtl_sha"], f["bench_sha"]):
        return {"mark": "not shown", "text": "not shown: no passing run of the bench on the delivered design is on record (harness fault)", "tests": [], "fault": said}
    if not r or not r.get("status") or r.get("bench_sha") != f["bench_sha"] or r.get("rtl_sha") != f.get("changed_rtl_sha") or r["rtl_sha"] == f["rtl_sha"]:
        return {"mark": "not shown", "text": "not shown: the bench's result on the fault is missing, or is of another design (harness fault)", "tests": [], "fault": said}
    if r["status"] == "fail" and r.get("failed"):
        seen = line_claims.recorded(a, b)
        return {"mark": "yes", "text": "yes", "tests": r["failed"], "fault": said, "seen": seen, "cover": line_claims.cover(x["line"], [seen], _outputs(rt))}
    if r["status"] == "pass":
        return {"mark": "not shown", "text": "NOT SHOWN, every test still passed", "tests": [], "fault": said}
    return {"mark": "not shown", "text": f"not shown: the bench gave no verdict on the fault ({r['status']})", "tests": [], "fault": said}


def _outputs(rt: Any) -> list[str]:
    from flow import requirement_words as rw
    return rw.outputs_of(_spec(rt))


def _short(s: str, n: int) -> str:
    w = " ".join(str(s).split()).rstrip(".").split(" ")
    return " ".join(w[:n]) + (" ..." if len(w) > n else "")


def _top(design: Path) -> str:
    import yaml
    try:
        return str((yaml.safe_load((Path(design) / "spec.yaml").read_text()) or {}).get("top") or "")
    except (OSError, yaml.YAMLError, AttributeError):
        return ""


#: why a line whose tests passed is not "shown", by the mark of its fault (brief 467)
NOT_SHOWN_WHY = {"not shown": "a fault made on purpose went unnoticed", "no fault made": "no fault was made", "not tried": "it was not tried", "void": "what was tried is void"}


def _weaker(rt: Any, page: dict) -> tuple[dict[str, str], dict[str, list[str]]]:
    """What the requirements report says against a line (brief 467): ``({line: what to say in place of its result}, {line: requirements it also covers})``. The first
    where the line is that requirement; the second where the line covers several."""
    import yaml

    from flow import requirement_words as rw
    from flow import requirements_report as rr
    whole: dict[str, str] = {}
    part: dict[str, list[str]] = {}
    try:
        weak = {str(r["id"]): r for r in (read(Path(rt.design).joinpath(*rr.JSON_REL)) or {}).get("requirements") or [] if r.get("word") in (rw.PARTLY, rw.UNCHECKED)}
        if not weak:
            return whole, part
        spec = yaml.safe_load((Path(rt.design) / "spec.yaml").read_text()) or {}
        from flow import customer_ledger as cl
        ledger = read(Path(rt.design) / "build" / "trace" / "customer_ledger.json") or {}
        reqs = [{**r, "from": cl.resolve(ledger, rw._froms(r))} for r in spec.get("requirements") or [] if isinstance(r, dict)]
        for rid, mine in rw.lines_of(reqs, {str(i): e for i, e in cl.statements(ledger).items()}, page).items():
            for lid, same in mine.items() if rid in weak else ():
                if same:
                    whole[lid] = f"{weak[rid]['word']}: {weak[rid].get('word_why')}"
                else:
                    part.setdefault(lid, []).append(rid)
    except Exception as e:                                    # noqa: BLE001 (the page is still written; the report says it row by row)
        _log(rt, "customer_pages_words_missing", error=f"{type(e).__name__}: {e}"[:200])
    return whole, part


#: what a line's result starts with when the bench noticed its fault, by how much of the line that fault broke (:mod:`flow.line_claims`)
SAYS = {line_claims.WHOLE: "shown", line_claims.PART: "shown in part", line_claims.UNKNOWN: "shown for some of the line"}


def _result(cov: dict, tests: list[str], n: int, small: bool = False) -> str:
    """``small``: the bench did not notice the smallest fault in this line."""
    say = cov["say"].replace("the line says more than one thing, and the record does not tell which was broken", "which part is not known")
    say = say.replace("the line says more than one thing of it, and the record does not tell which was broken", "which of its claims is not known")
    return SAYS[cov["cover"]] + (", but not for the smallest fault" if small else "") + (f" ({say})" if say else "") + ": " + ", ".join(tests[:n]) + (f" and {len(tests) - n} more" if len(tests) > n else "")


def _small_missed(r: dict) -> bool:
    return (r.get("first") or {}).get("mark") == "yes" and str((r.get("small") or {}).get("text")).startswith("NOT SHOWN")


def _seen_by(r: dict) -> list[str]:
    return sorted({t for k in ("first", "small") if (r.get(k) or {}).get("mark") == "yes" for t in r[k].get("tests") or []})


def rows(rt: Any, st: dict, page: dict) -> list[dict]:
    """Page 2's rows, worked out from the records now."""
    out, step, (whole, part) = [], st.get("step"), _weaker(rt, page)
    told, texts = page.get("statements"), {}
    if told:
        from flow import customer_ledger as cl
        texts = {i: e["text"] for i, e in cl.statements(cl.load_ledger(rt.design)).items()}
    for x in (x for x in page["lines"] if x["kind"] == "settled"):
        row: dict[str, Any] = {"id": x["id"], "line": x["line"], "judge": x["judge"], "small": None}
        if x["judge"] == "hardware":
            row.update(result="not run: only a real board can show it", first={"mark": "not tried", "text": "not tried: hardware", "tests": []})
        elif x["judge"] == "files":
            r = planned_fault.file_facts(x, rt.design, _top(rt.design))
            if r["status"] == "not run":
                row.update(result=f"not run: {r['why']}", first={"mark": "not tried", "text": f"not tried: {r['why']}", "tests": []})
            elif r["status"] == "fail":
                row.update(result="FAIL: found " + ", ".join(f"{y['name']} = {y['found']}" for y in r["found"]), first={"mark": "not shown", "text": "not shown: the check already fails", "tests": []})
            else:
                b = planned_fault.file_fault(x, rt.design, _top(rt.design))
                fault_step._write(folder(rt) / "faults" / x["id"] / "files.json", {"line_sha": line_sha(x), "delivered": r, "changed": b})
                rest = [str(f["name"]) for f in x["facts"][1:]]       # one figure is changed: the others are compared and no more
                row.update(result=("shown, by comparison only" if not rest else f"shown in part, by comparison only ({x['facts'][0]['name']} was changed; {line_claims._and(rest)} only compared)") if b.get("caught") else "read in the design's files, not shown to fail", first={"tests": [], "mark": "yes" if b.get("caught") else "no fault made" if not b["made"] else "not shown",
                           "fault": b.get("edit"), "text": "yes, by comparison only" if b.get("caught") else f"no fault made: {b['why']}" if not b["made"] else "NOT SHOWN, the comparison still passed"})
        else:
            row["first"] = shown(rt, x, "first", step)
            if planned_fault.wants_small(x):
                row["small"] = shown(rt, x, "small", step)
            tests = sorted({t for k in ("first", "small") for t in (row[k] or {}).get("tests", [])})
            marks = [(row[k] or {}).get("mark") for k in ("first", "small")]
            d = read(folder(rt) / "faults" / "delivered" / "bench.json")
            now = bool(d and d["status"] == "pass" and (d["rtl_sha"], d["bench_sha"]) == (fault_step.rtl_sha(rt.design), fault_step.bench_sha(rt.design)))
            row["tests"] = tests
            row["cover"] = cov = line_claims.cover(x["line"], [row[k]["seen"] for k in ("first", "small") if (row[k] or {}).get("mark") == "yes"], _outputs(rt)) if "yes" in marks else None
            if cov and told and (said := claims.broken_of(folder(rt) / "faults" / x["id"], x, rt.design, _spec(rt))):       # brief 492: which of the statements behind it
                by = claims.cover(x, said, [k for k in ("first", "small") if (row[k] or {}).get("mark") == "yes"], [i for i in said["items"] if i in texts], texts)
                if by and claims.weaker(by["cover"], cov["cover"]):
                    row["statements"] = by["statements"]
                    row["cover"] = cov = {**cov, "cover": by["cover"], "say": by["say"]}
            row["result"] = ("not run on the design as it is now" if not now else whole[x["id"]] if x["id"] in whole
                             else _result(cov, tests, 2, _small_missed(row)) if cov
                             else f"tests passed, not shown to fail: {why}" if (why := NOT_SHOWN_WHY.get(marks[0])) else "tests passed, not shown to fail")
            if now and x["id"] in part and x["id"] not in whole:
                row["result"] += f"; the bench checks less, or not at all, for {', '.join(part[x['id']][:4])}"
        out.append(row)
    return out


def counts(rs: list[dict]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for k in ("first", "small"):
        for r in rs:
            if r.get(k):
                m = out.setdefault(k, {})
                m[r[k]["mark"]] = m.get(r[k]["mark"], 0) + 1
    return out


def points_sha(page: dict) -> str:
    """The open points of a page as they stand: a reading of others is not a reading of these."""
    return sha(json.dumps([[x["id"], x["line"], x.get("choices"), x.get("value")] for x in page["lines"] if x["kind"] != "settled"]))


def read_openings(rt: Any, st: dict, page: dict, ask: Callable[[str, str, str], str]) -> list[dict]:
    """What the finished design does on the points that page 1 left open or assumed: one call, each reading with a fragment that stands in the RTL."""
    from flow import witness
    op = [x for x in page["lines"] if x["kind"] != "settled"]
    out = folder(rt) / "readings.json"
    key = {"rtl_sha": fault_step.rtl_sha(rt.design), "page": page["version"], "points": points_sha(page)}
    if (old := read(out)) and {k: old.get(k) for k in key} == key:
        return old["readings"]
    if not op:
        return []
    asked = "\n".join(f"{x['id']}: {x['line']}" + (" Choices: " + "; or ".join(map(str, x["choices"])) if x["kind"] == "decision" else f" Proposed value: {x['value']}") for x in op)
    rtl = "\n".join(f"// ===== FILE: {p.name}\n{p.read_text()}" for p in witness.rtl_files(rt.design))
    got = _json_of(ask(READINGS, f"# OPEN POINTS\n\n{asked}\n\n# RTL\n\n{rtl}", "readings"))["readings"]
    have, ids = _norm(rtl), {x["id"] for x in op}
    keep = [{"id": y["id"], "reading": str(y["reading"]), "fragment": str(y["fragment"])} for y in got
            if y.get("id") in ids and y.get("fragment") and _norm(y["fragment"]) in have and "cannot tell" not in str(y.get("reading")).lower()]
    fault_step._write(out, {**key, "readings": keep})
    return keep


# ---- printing --------------------------------------------------------------------------------------------------------------------------

HOW = {"files": " [read in the design's files]", "hardware": " [only on the board]"}


def signature(st: dict) -> str:
    s = st.get("signed")
    return (f"Signed on version {s['version']} by {s['by']} (name as given, not verified), {s['time']}" + (f": {s['note']}" if s.get("note") else "") + "." if s else
            f"{UNSIGNED}.")


def _count_foot(page: dict, rs: list[dict] | None = None) -> list[str]:
    """The customer's separate statements, counted (brief 492); nothing when no sentence was cut."""
    if not (n := page.get("statements")):
        return []
    on = {i for ids in n["on"].values() for i in ids}
    out = f"Your words hold {len(n['all'])} separate statements; {len(on)} of them stand in the requirements above."
    if rs is None:
        if off := [t for i, t in n["all"].items() if i not in on]:
            out += " Not above: " + "; ".join(f"\"{_short(t, 12)}\"" for t in off[:6]) + (f"; and {len(off) - 6} more" if len(off) > 6 else "") + "."
        if none := [t for i, t in n["all"].items() if i in n["no_requirement"]]:
            out += " No requirement of the specification is linked to: " + "; ".join(f"\"{_short(t, 12)}\"" for t in none[:6]) + (f"; and {len(none) - 6} more" if len(none) > 6 else "") + "."
        return [out]
    good = {i for r in rs for i in r.get("statements") or [] if r["result"].startswith("shown")} & on
    return [out + f" {len(good)} of those were broken on purpose and the bench noticed, by the reading of a fresh model that saw the recordings only."]


def print1(page: dict, st: dict, asked_: list[tuple[str, str]] = (), full: bool = True) -> dict[str, Any]:
    """Page 1 as blocks; :func:`to_md` and :func:`to_html` print them. ``full`` False leaves out the specification's own assumptions and says how many there are."""
    def ref(x: dict) -> str:
        return ", ".join(page["refs"].get(x["id"]) or [])

    def decision(x: dict) -> str:
        both = "; but ".join(f'{r} says "{_norm(q)}"' for r, q in page["quoted"].get(x["id"], []))
        return (f"{x['line']} " + (f"Your words contradict each other: {both}. " if both else f"({ref(x)}) " if ref(x) else "")
                + "Choices: " + "; or ".join(str(c).rstrip(".") for c in x["choices"]) + ".")

    def check(x: dict) -> str:
        return x["check"] + HOW.get(x["judge"], "") + (f" [{x['note']}]" if x.get("note") else "")

    def assumed(x: dict) -> str:
        line = str(x["line"]).rstrip(".")
        if x.get("source") == "record":
            risk = f"{x['risk'].capitalize()} risk. " if x.get("risk") in ("high", "medium", "low") else ""
            return f"{risk}{line}{'' if line.endswith('?') else '.'} " + (f"Your answer leaves open: {x['open'].rstrip('.')}. " if x.get("open") else "") + f"Value: {x['value']}"
        return f"{line}. Value: {x['value']}" + (" (proposed by the writer of this page; not in the record of the questions)" if x.get("source") == "writer" else "")
    kind = {k: [x for x in page["lines"] if x["kind"] == k] for k in ORDER}
    more = page.get("assumptions") or []
    also = [] if not more or not full else [("The specification also assumes (the design is built to this, also where a proposal above says otherwise)", [("", " ".join(f"({i}) {t.rstrip('.')}." for i, t in enumerate(more, 1)))])]
    ask = [("Before the build you were asked to confirm", asked_)] if asked_ else []
    return {"title": f"{page['title']}: requirements and checks, before the build",
            "head": f"Page 1, version {page['version']}. R = your request; A1, A2, ... = your answers, in your words. {signature(st)}",
            "lists": [("Needs your decision", [(x["id"], decision(x)) for x in kind["decision"]])],
            "columns": ["Line", "Requirement", "From", "Check", "Must fail if"],
            "rows": [[x["id"], x["line"], ref(x), check(x), x["must_fail_if"]] for x in kind["settled"]],
            "after": [("Assumed by the engineer: say no to any", [(x["id"], assumed(x)) for x in kind["assumed"]]), *ask, *also,
                      ("Not on this table (notes of the writer of this page, not checked)", [("", f"{x['what'].rstrip('.')}" + (f" ({x['why'].rstrip('.')})" if x["why"] else "")) for x in page["left_out"]])],
            "foot": _count_foot(page) + ([f"The specification makes {len(more)} more assumptions, listed in page1.md."] if more and not full else [])
            + ([] if st.get("signed") else ["Signed: ____________________  Date: ____________"])}


def cell(c: dict, words_: int) -> str:
    """One answer of page 2 with the fault behind it, cut to ``words_`` words, twice as many where the bench did not notice: that is the row to read. The whole
    sentence is in the record."""
    words_ *= 2 if c["mark"] == "not shown" else 1
    return c["text"] + (f": {_short(c['fault'], words_)}" if c.get("fault") else "")


NO_SMALL = "- (no time, count, limit or wait in the line)"


def print2(rt: Any, page: dict, st: dict, rs: list[dict], readings: list[dict], words_: int = 40, short: bool = False) -> dict[str, Any]:
    step, table = st.get("step"), []
    for r in rs:
        table.append([r["id"], r["line"], _result(r["cover"], _seen_by(r), 1, _small_missed(r)) if short and r.get("cover") and r["result"].startswith("shown") else r["result"], cell(r["first"], words_), cell(r["small"], words_) if r["small"] else "-" if r["judge"] != "simulation" else NO_SMALL])
    by = {x["id"]: x for x in page["lines"]}
    said = [(y["id"], f"{_short(by[y['id']]['line'], 7) if short else by[y['id']]['line']} The design: {y['reading']}") for y in readings if y["id"] in by]
    unread = [x["id"] for x in page["lines"] if x["kind"] != "settled" and x["id"] not in {y["id"] for y in readings}]
    if unread:
        said.append(("", "Not read from the design: " + ", ".join(unread) + "."))
    seeds = read(folder(rt) / "faults" / "delivered" / "bench.json")
    foot = ["Ran: " + ("the design's own bench in simulation, on the design and on each copy with a fault" if seeds else "nothing in this step")
            + ("; comparison with the design's files" if any(r["judge"] == "files" and not r["result"].startswith("not run") for r in rs) else "")
            + ". Not run: formal proof of these lines, the hardware. This page says nothing of synthesis and timing."]
    if any((r.get("cover") or {}).get("cover") in (line_claims.PART, line_claims.UNKNOWN) for r in rs):
        foot.append("\"In part\" and \"for some of the line\": the line says more than one thing and not all of it was broken, or the record does not tell. "
                    "It is worked out from the line's words and from the outputs that changed.")
    foot += _count_foot(page, rs)
    if not step:
        foot.append("The fault step has not run.")
    elif step["status"] != "done":
        foot.append(f"The fault step: {step['status']}: {step['why']}.")
    if st.get("errors"):
        foot.append("Failures while these pages were made: " + "; ".join(st["errors"][-3:]) + ".")
    foot += ["A fault that the bench notices proves that the bench can fail there. It does not prove that the line was understood rightly.",
             "Signed: ____________________  Date: ____________"]
    return {"title": f"{page['title']}: what the checks showed", "head": f"Page 2, built to page 1, version {page['version']}. {signature(st)}", "lists": [],
            "columns": ["Line", "Requirement", "Result", "Shown to fail when broken", "The smallest fault noticed too"], "rows": table,
            "after": [("You were asked to confirm, while it was built; a later stage may have settled it" + (" (in full in page2.md)" if short else ""), _asked_rows(rt, words_ + 8 if short else None)), ("Open or assumed on page 1, and what the design does", said)], "foot": foot}


def to_md(b: dict) -> str:
    def esc(s: Any) -> str:
        return " ".join(str(s).split()).replace("|", "/")

    def items(lists: list) -> list[str]:
        return [x for head, rows_ in lists if rows_ for x in [f"**{head}**", "", *[f"- {f'**{k}** ' if k else ''}{esc(v)}" for k, v in rows_], ""]]
    return "\n".join([f"# {b['title']}", "", b["head"], "", *items(b["lists"]), "| " + " | ".join(b["columns"]) + " |", "|" + "---|" * len(b["columns"]),
                      *["| " + " | ".join(esc(c) for c in r) + " |" for r in b["rows"]], "", *items(b["after"]), *[x for f in b["foot"] for x in (esc(f) if "____" not in f else f, "")]])


#: type sizes in points, largest first: the first one whose estimated height fits one A4 sheet is taken
SIZES = (9.0, 8.5, 8.0, 7.5, 7.0)
SHEET_MM = 277
#: words of a fault's description on page 2, tried in this order until the page fits
FAULT_WORDS = (40, 24, 16, 12, 9)
WIDTHS = {1: (5, 36, 7, 32, 20), 2: (5, 27, 24, 22, 22)}


def _height_mm(b: dict, pt: float, n: int) -> float:
    """An estimate of the printed height, a little on the high side: the average letter is half the type size wide."""
    mm, line = pt * 0.3528, pt * 0.3528 * 1.25
    def lines(text: Any, width: float) -> int:
        return max(1, -(-len(str(text)) * mm * 0.5 // max(width, 1)).__int__())
    h = 2.2 * line * 1.5 + line * lines(b["head"], 190) + 2
    for _, rs in [*b["lists"], *b["after"]]:
        h += (line * 1.6 if rs else 0) + sum(line * lines(f"{k} {v}", 184) + 0.3 for k, v in rs)
    for r in [b["columns"], *b["rows"]]:
        h += line * max(lines(c, 1.9 * w - 2.0) for c, w in zip(r, WIDTHS[n])) + 0.9
    return h + sum(line * lines(f, 190) + 0.8 for f in b["foot"]) + 3


def fit(makes: list[Callable[[], dict]], n: int) -> tuple[dict, float]:
    """The first of several ways of printing a page, longest first, that fits one A4 sheet, and the type size it needs."""
    for make in makes:
        b = make()
        for pt in SIZES if len(makes) == 1 or make is makes[-1] or n == 1 else SIZES[:-1]:
            if _height_mm(b, pt, n) <= SHEET_MM:
                return b, pt
    return b, SIZES[-1]


def to_html(b: dict, n: int, pt: float | None = None) -> str:
    """One A4 sheet, printable from a browser. The type gets smaller, down to 7 pt, until the page fits."""
    pt = pt or fit([lambda: b], n)[1]
    e = html.escape

    def items(lists: list) -> str:
        return "".join(f"<h2>{e(h)}</h2><ul>" + "".join(f"<li>{f'<b>{e(k)}</b> ' if k else ''}{e(str(v))}</li>" for k, v in rs) + "</ul>" for h, rs in lists if rs)
    cols = "".join(f'<col style="width:{w}%">' for w in WIDTHS[n])
    body = "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>" for r in b["rows"])
    foot = "".join(f"<p>{e(f)}</p>" for f in b["foot"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{e(b['title'])}</title>
<style>
@page {{ size: A4; margin: 10mm }}
body {{ font: {pt}pt/1.25 Arial, Helvetica, sans-serif; color: #111; background: #fff; max-width: 190mm; margin: 0 auto }}
h1 {{ font-size: 1.5em; margin: 0 0 1mm }} h2 {{ font-size: 1em; margin: 1.2mm 0 0.3mm }} p {{ margin: 0.8mm 0 }}
ul {{ margin: 0; padding-left: 4mm }} table {{ border-collapse: collapse; width: 100%; table-layout: fixed; margin-top: 1mm }}
th, td {{ border: 0.2mm solid #888; padding: 0.3mm 0.9mm; text-align: left; vertical-align: top; overflow-wrap: anywhere }} th {{ background: #eee }}
</style></head><body>
<h1>{e(b['title'])}</h1><p>{e(b['head'])}</p>{items(b['lists'])}
<table><colgroup>{cols}</colgroup><thead><tr>{''.join(f'<th>{e(c)}</th>' for c in b['columns'])}</tr></thead><tbody>{body}</tbody></table>
{items(b['after'])}{foot}
</body></html>
"""


def _with_n(b: tuple[dict, float], n: int) -> tuple[dict, int, float]:
    return b[0], n, b[1]


def write1(rt: Any, st: dict, page: dict) -> Path:
    said = [r for r, x in zip(_asked_rows(rt), asked(rt)) if x["stage"] == "clarify"]
    (folder(rt) / "page1.md").write_text(to_md(print1(page, st, said)))
    (folder(rt) / "page1.html").write_text(to_html(*_with_n(fit([lambda: print1(page, st, said), lambda: print1(page, st, said, False)], 1), 1)))
    return folder(rt) / "page1.html"


def write2(rt: Any, st: dict) -> dict:
    """Page 2 from the records as they are now. Without a page 1 there is nothing to report on, and the page says so."""
    page = page1(rt, st)
    if not page:
        why = "There is no page 1 on record, so no line can be reported on. " + str(st.get("page1_error") or "")
        b = {"title": f"{rt.design.name}: what the checks showed", "head": f"Page 2. {why.strip()}", "lists": [], "columns": ["Line", "Requirement", "Result", "Shown to fail when broken", "The smallest fault noticed too"],
             "rows": [], "after": [], "foot": []}
        rs: list[dict] = []
        short, pt = b, SIZES[0]
    else:
        rs = rows(rt, st, page)
        kept = read(folder(rt) / "readings.json") or {}
        fresh = kept.get("rtl_sha") == fault_step.rtl_sha(rt.design) and kept.get("page") == page["version"] and kept.get("points") == points_sha(page)
        said = kept.get("readings", []) if fresh else []
        b = print2(rt, page, st, rs, said)
        short, pt = fit([lambda w=w: print2(rt, page, st, rs, said, w, True) for w in FAULT_WORDS], 2)
    folder(rt).mkdir(parents=True, exist_ok=True)
    (folder(rt) / "page2.md").write_text(to_md(b))
    (folder(rt) / "page2.html").write_text(to_html(short, 2, pt))
    fault_step._write(folder(rt) / "page2.json", {"page1_version": st["version"], "signed": st.get("signed"), "step": st.get("step"), "rows": rs, "counts": counts(rs), "used": st["used"]})
    from flow import requirements_report as rr
    try:
        rr.reword(rt.design)                                  # brief 467: a "yes" here is what lets a requirement read "shown" there
    except Exception as e:                                    # noqa: BLE001
        _log(rt, "requirements_report_error", error=f"{type(e).__name__}: {e}"[:200])
    return {"rows": rs, "counts": counts(rs)}


# ---- the node --------------------------------------------------------------------------------------------------------------------------

def _asker(rt: Any, st: dict) -> Callable[[str, str, str], str]:
    """Model calls of the pages themselves (not the fault step's): counted in the same record, with their answers kept."""
    st["used"].setdefault("tokens", 0)

    def ask(name: str, user: str, tag: str) -> str:
        st["used"]["page_calls"] = st["used"].get("page_calls", 0) + 1
        text = fault_step.call(rt, _p(name), user, tag, st["used"], None)
        fault_step._write(folder(rt) / "answers" / f"{tag}.txt", text)
        return text
    return ask


def _changes(rt: Any, state: dict, st: dict, note: str, by: str) -> dict:
    """The customer asked for changes on page 1: their words join the record of answers, so that the ledger, the specification's own gate and the next page 1
    all hold them, and stage 0 runs again."""
    from agent.graph import interview as iv
    from agent.graph import run as gr
    q = {"id": f"page1-v{st['version']}", "text": f"Page 1, version {st['version']}: what do you want changed?", "answer": note, "status": "answered", "by": "human"}
    summary = iv.merge_summaries(state.get("interview"), {"questions": [q]})
    answers_kept.keep(rt, [q])
    gr._customer_ledger_refresh(rt, summary)
    _log(rt, "customer_page_changes", version=st["version"], by=by)
    return {"interview": summary, "note": f"The customer read the page of requirements and asks for this change:\n{note}", "note_role": "clarify", "hand_edit_only": False,
            "fails": ["reviewer asked for changes"]}


def _page1_node(rt: Any, state: dict) -> dict:
    from langgraph.types import interrupt
    st = load_state(rt)
    try:
        page = make_page1(rt, st, _asker(rt, st))
    except (fault_step.NoAnswer, fault_step.Limit) as e:
        st["page1_error"] = f"No page 1 was written: {e}."
        save_state(rt, st)
        _log(rt, "customer_page_missing", error=str(e)[:300])
        write2(rt, st)
        return {}
    st.pop("page1_error", None)
    path = write1(rt, st, page)
    save_state(rt, st)
    if rt.cfg.interview != "on" or st.get("signed"):
        _log(rt, "customer_page1", version=page["version"], signed=bool(st.get("signed")), lines=len(page["lines"]), left_out=len(page["left_out"]))
        return {}
    ask = {"kind": "review", "stage": 0, "stage_name": "requirements page", "page": str(path), "passed": True, "fails": [], "hardware": False,
           "customer_page": page["version"], "how": "approve = sign page 1; edit with a note = the changes you want"}
    while True:                                               # only a plain approve signs, and only a note changes; anything else is asked again
        reply = interrupt(ask) or {}
        by, note, said = str(reply.get("by") or "human"), str(reply.get("note") or "").strip(), reply.get("decision")
        if said == "approve":
            break
        if said == "edit" and note:
            return _changes(rt, state, st, note, by)
        ask = {**ask, "again": f"the reply {str(said)[:40]!r}{'' if note else ' without a note'} neither signs the page nor asks for a change"}
    st["signed"] = {"version": page["version"], "page_sha": sha(json.dumps(page, sort_keys=True)), "by": by, "time": time.strftime("%Y-%m-%d %H:%M"), "note": note}
    save_state(rt, st)
    write1(rt, st, page)
    _log(rt, "customer_page1", version=page["version"], signed=bool(st.get("signed")), decision=str(reply.get("decision")))
    return {}


def _fault_node(rt: Any) -> None:
    st = load_state(rt)
    page = page1(rt, st)
    if page:
        ask, t0 = _asker(rt, st), time.monotonic()
        step = fault_step.Step(rt, folder(rt) / "faults", page["lines"], st["used"], limits_of(rt.cfg), getattr(rt, "pages_llm", None),
                               log=lambda ev, **k: _log(rt, ev, **k), save=lambda: save_state(rt, st))
        st["step"] = step.run()
        if claims.on(rt.cfg, "split"):                        # brief 492: which of the statements behind a line its faults broke
            claims.ask_all(rt, page, _spec(rt), folder(rt) / "faults", ask)
        try:
            read_openings(rt, st, page, ask)
        except Exception as e:                                # noqa: BLE001 (page 2 then names the points as not read)
            _log(rt, "customer_page_readings_missing", error=f"{type(e).__name__}: {e}"[:200])
        rt.meter.t_run += time.monotonic() - t0               # the step has its own time limit: the run's stages keep theirs
        save_state(rt, st)
    done = write2(rt, st)
    _log(rt, "customer_page2", page1=bool(page), counts=done["counts"], step=(st.get("step") or {}).get("status"), why=(st.get("step") or {}).get("why"), used=st["used"])


def _failed2(rt: Any, st: dict) -> None:
    """The page that stands for page 2 when it could not be written."""
    b = {"title": f"{rt.design.name}: what the checks showed", "head": f"Page 2 could not be written, so nothing is shown about any line: {st['errors'][-1]}.",
         "lists": [], "columns": ["Line", "Requirement", "Result"], "rows": [], "after": [], "foot": []}
    folder(rt).mkdir(parents=True, exist_ok=True)
    (folder(rt) / "page2.md").write_text(to_md(b))
    html_ = "".join(f"<{t}>{html.escape(b[k])}</{t}>" for t, k in (("h1", "title"), ("p", "head")))
    (folder(rt) / "page2.html").write_text(f"<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><title>Page 2</title></head><body>{html_}</body></html>\n")
    fault_step._write(folder(rt) / "page2.json", {"error": st["errors"][-1], "rows": [], "counts": None})


def refresh(rt: Any) -> None:
    """Work out an existing page 2 again: after a stage that failed or a run that stopped, a row must not speak of a design or a bench that has changed since."""
    if not (folder(rt) / "page2.json").is_file():
        return
    try:
        write2(rt, load_state(rt))
    except Exception as e:                                    # noqa: BLE001
        st = load_state(rt)
        st.setdefault("errors", []).append(f"page 2: {type(e).__name__}: {e}"[:300])
        save_state(rt, st)
        _failed2(rt, st)


def node(state: dict) -> dict:
    """After the review of a stage, before the run goes on."""
    from langgraph.errors import GraphInterrupt

    from agent.graph.run import _rt
    rt, n = _rt(state), state["stage"]
    if state.get("stop") or state.get("fails"):
        refresh(rt)
        return {}
    try:
        if n == 0:
            return _page1_node(rt, state)
        if n == 2:
            _fault_node(rt)
        elif n > 2:
            write2(rt, load_state(rt))
    except GraphInterrupt:
        raise
    except Exception as e:                                    # noqa: BLE001 (the pages must never stop a run; the missing page is named in the run's log and summary)
        _log(rt, "customer_pages_error", stage=n, error=f"{type(e).__name__}: {e}"[:300])
        st = load_state(rt)
        st.setdefault("errors", []).append(f"stage {n}: {type(e).__name__}: {e}"[:300])
        save_state(rt, st)
        if n >= 2:                                            # an older page 2 would speak of a design that is gone
            _failed2(rt, st)
        shutil.rmtree(Path(rt.design).joinpath(*fault_step.WORK), ignore_errors=True)
    return {}


def summary(rt: Any) -> dict:
    refresh(rt)
    st, p2 = load_state(rt), read(folder(rt) / "page2.json") or {}
    return {"page1_version": st["version"] or None, "signed": st.get("signed") or UNSIGNED.lower(), "counts": p2.get("counts"), "used": st["used"],
            "step": {k: (st.get("step") or {}).get(k) for k in ("status", "why", "limits")}, **({"errors": st["errors"]} if st.get("errors") else {}),
            **({"page1_error": st["page1_error"]} if st.get("page1_error") else {})}
