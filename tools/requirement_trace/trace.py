"""Brief 327: where a requirement the customer stated is carried, changed or lost between the interview and the build.

For one run directory and its hidden spec it lists the atomic statements the customer made to the agent (the request, plus every
answer the oracle gave to an interview question) and, for each, decides at four stages whether it is carried, changed or lost:

  interview  the answer as recorded in summary.json (``questions``)
  summary    the answer as written into spec.yaml ``resolved_questions``
  spec       the body of spec.yaml (without resolved_questions) and verif/testplan.yaml
  build      RTL, constraints, tests and verification files; ``checked`` when it is found in a test and the run's gates passed

The named items inside a statement (signal, port and register names, numeric codes and constants, named exception and error cases) are
also traced: verbatim, paraphrased or dropped. Everything here is deterministic string matching; the only model-judged column is
``judged`` (see ``judge_prompt.md``), merged separately by ``merge_judged`` and never counted. A hidden-spec statement the customer was
never given (not asked, not in the request) is ``not_elicited``, counted apart and never as lost.

    python -m tools.requirement_trace.trace --run RUN_DIR --request spec.md --hidden hidden.md --out OUT_DIR
    python -m tools.requirement_trace.trace --aggregate OUT_DIR_1 OUT_DIR_2 ... --out DIR   (writes counts.json and table.md)
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

STAGES = ("interview", "summary", "spec", "build")

EXCEPTION_WORDS = r"ignored|ignore|clamped|clamp|saturates?|saturated|saturating|unmapped|overflow|underflow|reserved|wraps|wrap|invalid|illegal|error|rejected|refused|dropped|out[- ]of[- ]range"
EXCEPTION_RE = re.compile(r"(?i)\b(" + EXCEPTION_WORDS + r")\b")
HEX_RE = re.compile(r"\b0[xX][0-9A-Fa-f]+\b")
COMMA_NUM_RE = re.compile(r"(?<![\w,])\d{1,3}(?:,\d{3})+(?![\w,])")
PLAIN_NUM_RE = re.compile(r"(?<![\w.,])\d{4,}(?![\w,])")
UNIT_NUM_RE = re.compile(r"(?<![\w.,])(\d+(?:\.\d+)?)\s?(MHz|kHz|GHz|Hz|ns|us|ms|ppm|cycles?|bits?|clocks?)\b", re.I)
BACKTICK_RE = re.compile(r"`([^`\n]{1,60})`")
UPPER_RE = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b|\b[A-Z]{3,}\b")
SNAKE_RE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
DOTTED_RE = re.compile(r"\b[A-Z][A-Za-z0-9_]*\.[A-Z][A-Za-z0-9_]*\b")
STOP_UPPER = {"THE", "AND", "FOR", "NOT", "ALL", "ANY", "ONE", "TWO", "BUT", "ARE", "NOTE", "LED", "SFP", "FPGA", "JTAG", "GPIO", "HDL", "RTL", "XDC", "CRC",
              "FIFO", "RAM", "ROM", "DSP", "BRAM", "LUT", "MHz", "RO", "RW", "ID", "MSB", "LSB", "TODO", "SPEC", "USB", "UART"}
VERB_RE = re.compile(r"(?i)\b(must|shall|should|is|are|reads?|writes?|returns?|resets?|toggles?|blinks?|counts?|stored|sets?|drives?|driven|holds?|ignored|"
                     r"increments?|clears?|asserts?|outputs?|gives?|within|exactly|never|always)\b")


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", t.lower())).strip()


def _squash(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def _tokens(t: str) -> set[str]:
    stop = {"the", "a", "an", "of", "to", "is", "are", "in", "on", "at", "and", "or", "by", "it", "as", "be", "for", "with", "that", "this", "when", "while", "from",
            "its", "if", "then", "no", "not", "do", "does", "has", "have", "read", "reads"}
    return {w for w in _norm(t).split() if w not in stop and len(w) > 1}


# ---- atoms -----------------------------------------------------------------------------------------------------------------------

def split_atoms(text: str) -> list[str]:
    """One checkable statement each: a bullet, a table row, or a sentence of a paragraph. Headings, rules and italic notes are dropped."""
    out: list[str] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            blob = " ".join(para)
            for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9`(])", blob):
                s = s.strip()
                if s:
                    out.append(s)
            para.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or re.fullmatch(r"[-=*_ ]{3,}", line) or re.fullmatch(r"\*[^*].*[^*]\*", line):
            flush()
            continue
        if line.startswith("|"):
            flush()
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            if cells and cells[0].lower() in ("addr", "address", "name", "offset", "signal", "port"):
                continue
            out.append(" ".join(c for c in cells if c))
            continue
        m = re.match(r"^(?:[-*+]|\d+[.)])\s+(.*)$", line)
        if m:
            flush()
            out.append(m.group(1).strip())
            continue
        para.append(line)
    flush()
    return out


def named_items(atom: str) -> list[dict[str, str]]:
    """The items an atom names: ``name`` (signal, port, register), ``number`` (code or constant) and ``exception`` (a named exception or error case)."""
    items: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(text: str, kind: str) -> None:
        text = text.strip()
        if text and (text, kind) not in seen:
            seen.add((text, kind))
            items.append({"text": text, "kind": kind})

    for m in BACKTICK_RE.finditer(atom):
        t = m.group(1)
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.\[\]:]*", t):
            add(re.sub(r"\[.*$", "", t), "name")
    for m in UPPER_RE.finditer(atom):
        if m.group(0) not in STOP_UPPER:
            add(m.group(0), "name")
    for m in SNAKE_RE.finditer(atom):
        add(m.group(0), "name")
    for m in DOTTED_RE.finditer(atom):
        add(m.group(0), "name")
    for m in HEX_RE.finditer(atom):
        add(m.group(0), "number")
    for m in COMMA_NUM_RE.finditer(atom):
        add(m.group(0), "number")
    for m in PLAIN_NUM_RE.finditer(atom):
        add(m.group(0), "number")
    for m in UNIT_NUM_RE.finditer(atom):
        add(m.group(0), "number")
    for m in EXCEPTION_RE.finditer(atom):
        add(m.group(1).lower(), "exception")
    parts = {p for i in items if i["kind"] == "name" and "." in i["text"] for p in i["text"].split(".")}
    return [i for i in items if not (i["kind"] == "name" and i["text"] in parts)]


def _checkable(atom: str) -> bool:
    if named_items(atom):
        return True
    return bool(VERB_RE.search(atom)) and not atom.startswith(("I ", "We "))


# ---- stage texts -----------------------------------------------------------------------------------------------------------------

Line = tuple[str, int, str]          # (file label, line number, text)


def _lines(path: Path, label: str) -> list[Line]:
    try:
        return [(label, i + 1, l) for i, l in enumerate(path.read_text(errors="replace").splitlines())]
    except OSError:
        return []


def _design_dir(run: Path) -> Path:
    for cand in (run, run / "design"):
        if (cand / "spec.yaml").exists():
            return cand
    hits = sorted(run.rglob("spec.yaml"))
    return hits[0].parent if hits else run


def _split_resolved(lines: list[Line]) -> tuple[list[Line], list[Line]]:
    """spec.yaml lines -> (resolved_questions block, the rest)."""
    inb: list[Line] = []
    rest: list[Line] = []
    on = False
    for ln in lines:
        top = re.match(r"^[A-Za-z_]", ln[2])
        if top:
            on = ln[2].startswith("resolved_questions")
        (inb if on else rest).append(ln)
    return inb, rest


def stage_texts(run: Path) -> tuple[dict[str, list[Line]], dict[str, Any]]:
    run = Path(run)
    d = _design_dir(run)
    summ: dict[str, Any] = {}
    if (run / "summary.json").exists():
        summ = json.loads((run / "summary.json").read_text())
    qs = ((summ.get("questions") or {}).get("questions")) or []
    interview: list[Line] = []
    for q in qs:
        if q.get("status") == "answered" and q.get("answer"):
            interview.append(("summary.json", 0, f"{q.get('id', '?')}: {q['answer']}"))
        if q.get("evidence"):
            interview.append(("summary.json", 0, f"{q.get('id', '?')} evidence: {q['evidence']}"))
    spec_lines = _lines(d / "spec.yaml", "spec.yaml")
    resolved, body = _split_resolved(spec_lines)
    spec = body + _lines(d / "verif" / "testplan.yaml", "verif/testplan.yaml")
    for md in sorted(d.glob("spec*.md")):
        spec += _lines(md, md.name)
    build: list[Line] = []
    where: dict[str, str] = {}
    for sub, exts, tag in (("rtl", (".sv", ".v", ".vhd", ".vhdl", ".svh"), "rtl"), ("", (".xdc",), "constraints"),
                           ("tests", (".py", ".sv", ".v"), "tests"), ("verif", (".py", ".sv"), "tests")):
        base = d / sub if sub else d
        if not base.is_dir():
            continue
        files = sorted(base.rglob("*")) if sub else sorted(base.glob("*"))
        for f in files:
            if f.is_file() and f.suffix in exts:
                label = f"{f.relative_to(d)}"
                where[label] = tag
                build += _lines(f, label)
    gates_ok: bool | None = None
    gl = summ.get("gates_last")
    if isinstance(gl, dict) and gl:
        gates_ok = all(bool(v) for v in gl.values())
    else:
        for g in sorted(d.rglob("gates.json")):
            try:
                gates_ok = bool(json.loads(g.read_text()).get("pass"))
            except (OSError, ValueError):
                pass
    return ({"interview": interview, "summary": resolved, "spec": spec, "build": build},
            {"summary": summ, "where": where, "gates_ok": gates_ok, "questions": qs, "design_dir": str(d)})


# ---- matching ----------------------------------------------------------------------------------------------------------------------

def _numbers(text: str) -> set[int]:
    vals: set[int] = set()
    for m in HEX_RE.finditer(text):
        vals.add(int(m.group(0), 16))
    for m in re.finditer(r"\d[\d,_]*", text):
        s = m.group(0).replace(",", "").replace("_", "")
        if s.isdigit():
            vals.add(int(s))
    return vals


def _num_value(t: str) -> int | None:
    t = t.strip()
    if HEX_RE.fullmatch(t):
        return int(t, 16)
    s = t.replace(",", "")
    return int(s) if s.isdigit() else None


def _boundary(name: str) -> re.Pattern[str]:
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])")


def item_status(item: dict[str, str], lines: list[Line]) -> tuple[str, Line | None]:
    """verbatim | paraphrased | dropped for one item against one stage's text, with the line that decided it."""
    text, kind = item["text"], item["kind"]
    if not lines:
        return "dropped", None
    if kind == "name":
        pat = _boundary(text)
        for ln in lines:
            if pat.search(ln[2]):
                return "verbatim", ln
        sq = _squash(text)
        for ln in lines:
            if sq and sq in _squash(ln[2]):
                return "paraphrased", ln
        if "." in text:                       # REG.FIELD written as two names in the stage's text: kept, but not as one name
            parts = text.split(".")
            hits = [next((ln for ln in lines if _boundary(p).search(ln[2]) or _squash(p) in _squash(ln[2])), None) for p in parts]
            if all(hits):
                return "paraphrased", hits[-1]
        return "dropped", None
    if kind == "exception":
        stem = re.sub(r"(ed|ing|es|s|e)$", "", text.lower())
        for ln in lines:
            if re.search(r"(?i)\b" + re.escape(stem), ln[2]):
                return "verbatim", ln
        return "dropped", None
    # number
    m = UNIT_NUM_RE.fullmatch(text)
    if m:
        want = _squash(text)
        for ln in lines:
            if want in _squash(ln[2]):
                return "verbatim", ln
        if m.group(2).lower().startswith("bit") and m.group(1).isdigit():      # amendment 2: a width written as a bit range or a sized literal is the same value
            n = int(m.group(1))
            pat = re.compile(r"\[\s*%d\s*:\s*0\s*\]|(?<![\w])%d\s*'[sS]?[dhbDHB]|\bwidth\s*=\s*%d\b|\b[A-Z_]*WIDTH\w*\s*=\s*%d\b" % (n - 1, n, n, n))
            for ln in lines:
                if pat.search(ln[2]):
                    return "verbatim", ln
        return "dropped", None
    for ln in lines:
        if text in ln[2]:
            return "verbatim", ln
    val = _num_value(text)
    if val is not None:
        for ln in lines:
            if val in _numbers(ln[2]):
                return "verbatim", ln
    return "dropped", None


def _best_line(atom: str, lines: list[Line]) -> tuple[Line | None, float]:
    want = _tokens(atom)
    if not want:
        return None, 0.0
    best, score = None, 0.0
    for ln in lines:
        r = len(want & _tokens(ln[2])) / len(want)
        if r > score:
            best, score = ln, r
    return best, score


def _ev(ln: Line | None) -> str:
    if not ln:
        return ""
    loc = f"{ln[0]}:{ln[1]}" if ln[1] else ln[0]
    return f"{loc}: {ln[2].strip()[:160]}"


def atom_stage(atom: str, items: list[dict[str, str]], lines: list[Line]) -> tuple[str, str, dict[str, str]]:
    """(status, evidence, per-item status) of one atom against one stage text."""
    per: dict[str, str] = {}
    ev: Line | None = None
    for it in items:
        st, ln = item_status(it, lines)
        per[it["text"]] = st
        ev = ev or ln
    if items:
        vals = list(per.values())
        exc = [per[i["text"]] for i in items if i["kind"] == "exception"]
        if all(v == "verbatim" for v in vals):
            status = "carried"
        elif exc and all(v == "dropped" for v in exc):
            status = "lost"
        elif all(v == "dropped" for v in vals):
            status = "lost"
        else:
            status = "changed"
    else:
        ln, score = _best_line(atom, lines)
        ev = ln
        status = "carried" if score >= 0.8 else "changed" if score >= 0.4 else "lost"
    if ev is None:
        ev, _ = _best_line(atom, lines)
    return status, _ev(ev), per


# ---- the trace ---------------------------------------------------------------------------------------------------------------------

def _covered(atom: str, stated_norm: str, stated_tokens: set[str]) -> bool:
    n = _norm(atom)
    if n and n in stated_norm:
        return True
    t = _tokens(atom)
    return bool(t) and len(t & stated_tokens) / len(t) >= 0.9


def trace_run(run: Path | str, request: Path | str, hidden: Path | str) -> dict[str, Any]:
    run = Path(run)
    texts, meta = stage_texts(run)
    req_atoms = [a for a in split_atoms(Path(request).read_text()) if _checkable(a)]
    ans_atoms: list[tuple[str, str]] = []
    for q in meta["questions"]:
        if q.get("status") == "answered" and q.get("by") in ("oracle", "human") and q.get("answer"):
            for a in split_atoms(str(q["answer"])) or [str(q["answer"]).strip()]:
                if _checkable(a) or named_items(a):
                    ans_atoms.append((q.get("id", "?"), a))
    reached = {"interview": bool(texts["interview"]), "summary": bool(texts["summary"]), "spec": bool(texts["spec"]),
               "build": any(meta["where"][k] == "rtl" for k in meta["where"])}
    atoms: list[dict[str, Any]] = []

    def one(aid: str, source: str, text: str, qid: str | None) -> dict[str, Any]:
        items = named_items(text)
        stages: dict[str, dict[str, str]] = {}
        item_rows = [{**i, **{s: "n/a" for s in STAGES}} for i in items]
        for s in STAGES:
            if (s in ("interview", "summary") and source == "request"):
                stages[s] = {"status": "n/a", "evidence": ""}
                continue
            if not reached[s]:
                stages[s] = {"status": "not reached", "evidence": ""}
                for r in item_rows:
                    r[s] = "not reached"
                continue
            st, ev, per = atom_stage(text, items, texts[s])
            stages[s] = {"status": st, "evidence": ev}
            for r in item_rows:
                r[s] = per[r["text"]]
        if reached["build"]:
            tests = [l for l in texts["build"] if meta["where"].get(l[0]) == "tests"]
            rtl_etc = [l for l in texts["build"] if meta["where"].get(l[0]) != "tests"]
            _, _, per_t = atom_stage(text, items, tests)
            found_t = bool(items) and any(v != "dropped" for v in per_t.values()) or (not items and _best_line(text, tests)[1] >= 0.5)
            _, _, per_r = atom_stage(text, items, rtl_etc)
            found_r = bool(items) and any(v != "dropped" for v in per_r.values()) or (not items and _best_line(text, rtl_etc)[1] >= 0.5)
            stages["build"]["where"] = [w for w, f in (("rtl_or_constraints", found_r), ("tests", found_t)) if f]
            stages["build"]["checked"] = bool(found_t and meta["gates_ok"])
        live = [(s, stages[s]["status"]) for s in STAGES if stages[s]["status"] not in ("n/a", "not reached")]
        first = next((s for s, st in live if st in ("changed", "lost")), None)
        return {"id": aid, "source": source, "question": qid, "text": text, "items": item_rows, "stages": stages,
                "first_change": first, "final": live[-1][1] if live else "not reached"}

    for i, a in enumerate(req_atoms, 1):
        atoms.append(one(f"R{i}", "request", a, None))
    for i, (qid, a) in enumerate(ans_atoms, 1):
        atoms.append(one(f"A{i}", "answer", a, qid))
    stated = " ".join([*req_atoms, *(a for _, a in ans_atoms)])
    sn, st_tokens = _norm(stated), _tokens(stated)
    not_el = [{"text": a} for a in split_atoms(Path(hidden).read_text()) if _checkable(a) and not _covered(a, sn, st_tokens)]
    return {"run": str(run), "reached": reached, "gates_ok": meta["gates_ok"], "stop": meta["summary"].get("stop"),
            "atoms": atoms, "not_elicited": not_el}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def counts(tr: dict[str, Any]) -> dict[str, Any]:
    atoms = tr["atoms"]
    fin = [a["final"] for a in atoms]
    first = {s: sum(a["first_change"] == s for a in atoms) for s in STAGES}
    items = [(a, i) for a in atoms for i in a["items"]]

    def final_item(i: dict[str, str]) -> str:
        live = [i[s] for s in STAGES if i[s] not in ("n/a", "not reached")]
        return live[-1] if live else "not reached"

    ifin = [final_item(i) for _, i in items]

    def item_first(i: dict[str, str]) -> str | None:
        return next((s for s in STAGES if i[s] in ("paraphrased", "dropped")), None)

    return {"stated": len(atoms), "carried": fin.count("carried"), "changed": fin.count("changed"), "lost": fin.count("lost"),
            "not_reached": fin.count("not reached"), "not_elicited": len(tr["not_elicited"]), "first_change_by_stage": first,
            "items_given": len(items), "items_verbatim": ifin.count("verbatim"), "items_paraphrased": ifin.count("paraphrased"),
            "items_dropped": ifin.count("dropped"),
            "item_first_change_by_stage": {s: sum(item_first(i) == s for _, i in items) for s in STAGES},
            "checked_by_a_gate": sum(bool(a["stages"]["build"].get("checked")) for a in atoms),
            "stage_reached": [s for s in STAGES if tr["reached"][s]]}


def merge_judged(tr: dict[str, Any], judged: dict[str, dict[str, str]]) -> None:
    """Attach the model-judged verdicts (judge_prompt.md) to the atoms. A separate column: counts() never reads it."""
    for a in tr["atoms"]:
        if a["id"] in judged:
            a["judged"] = judged[a["id"]]


def judge_inputs(tr: dict[str, Any], build_lines: int = 40) -> list[dict[str, Any]]:
    """The atoms that are not carried at the end, for the model-judged column."""
    return [{"id": a["id"], "statement": a["text"], "deterministic_final": a["final"], "evidence": {s: a["stages"][s]["evidence"] for s in STAGES}}
            for a in tr["atoms"] if a["final"] != "carried"]


# ---- aggregate and CLI -------------------------------------------------------------------------------------------------------------

def aggregate(per_design: dict[str, dict[str, Any]]) -> dict[str, Any]:
    tot = {k: 0 for k in ("stated", "carried", "changed", "lost", "not_reached", "not_elicited", "items_given", "items_verbatim", "items_paraphrased",
                          "items_dropped", "checked_by_a_gate")}
    first = {s: 0 for s in STAGES}
    ifirst = {s: 0 for s in STAGES}
    for c in per_design.values():
        for k in tot:
            tot[k] += c[k]
        for s in STAGES:
            first[s] += c["first_change_by_stage"][s]
            ifirst[s] += c["item_first_change_by_stage"][s]
    iv = {}
    for k, n in (("carried", "stated"), ("changed", "stated"), ("lost", "stated"), ("items_verbatim", "items_given"), ("items_paraphrased", "items_given"),
                 ("items_dropped", "items_given")):
        lo, hi = wilson(tot[k], tot[n])
        iv[k] = {"k": tot[k], "n": tot[n], "wilson95": [round(lo, 3), round(hi, 3)]}
    return {"designs": per_design, "totals": {**tot, "first_change_by_stage": first, "item_first_change_by_stage": ifirst}, "intervals": iv}


def table_md(agg: dict[str, Any]) -> str:
    rows = ["| Design | Stated | Carried | Changed | Lost | Not elicited | Items | Verbatim | Paraphrased | Dropped | Reached |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for n, c in agg["designs"].items():
        rows.append(f"| {n} | {c['stated']} | {c['carried']} | {c['changed']} | {c['lost']} | {c['not_elicited']} | {c['items_given']} | {c['items_verbatim']} | "
                    f"{c['items_paraphrased']} | {c['items_dropped']} | {', '.join(c['stage_reached'])} |")
    t = agg["totals"]
    rows.append(f"| **Total** | {t['stated']} | {t['carried']} | {t['changed']} | {t['lost']} | {t['not_elicited']} | {t['items_given']} | {t['items_verbatim']} | "
                f"{t['items_paraphrased']} | {t['items_dropped']} | |")
    return "\n".join(rows) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", type=Path)
    ap.add_argument("--request", type=Path)
    ap.add_argument("--hidden", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--judged", type=Path, help="a JSON file {atom id: {verdict, why}} from the model-judged pass, merged as a separate column")
    ap.add_argument("--aggregate", nargs="*", type=Path, help="trace output folders (each with trace.json) to total")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.aggregate:
        per = {}
        for d in a.aggregate:
            tr = json.loads((d / "trace.json").read_text())
            per[d.name] = counts(tr)
        agg = aggregate(per)
        (a.out / "counts.json").write_text(json.dumps(agg, indent=1) + "\n")
        (a.out / "table.md").write_text(table_md(agg))
        return 0
    if not (a.run and a.request and a.hidden):
        ap.error("--run, --request and --hidden are needed")
    tr = trace_run(a.run, a.request, a.hidden)
    if a.judged:
        merge_judged(tr, json.loads(a.judged.read_text()))
    (a.out / "trace.json").write_text(json.dumps(tr, indent=1) + "\n")
    (a.out / "counts.json").write_text(json.dumps(counts(tr), indent=1) + "\n")
    print(json.dumps(counts(tr)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
