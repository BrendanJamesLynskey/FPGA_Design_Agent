"""Brief 267: three generated documents, one per role lane, with the owner's sign-off points.

| Document | Lane | Written | Filled from |
|---|---|---|---|
| ``docs/REQUIREMENTS.md`` | Requirements agent, with the user | at the freeze (end of stage 0) | ``spec.yaml`` (or ``verif/testplan.yaml``), ``verified.json``, the rationale data, ``build/requirements/spec_returns.json`` |
| ``docs/VERIFICATION_PLAN.md`` | Verifier | before its tests are trusted | ``verif/testplan.yaml``, ``verif/mutants.yaml``, checkers, formal jobs, ``verified.json``, ``flow/verif_floors.yaml`` |
| ``docs/DESIGN_SPEC.md`` | Designer | end of design, refreshed at sign-off | ``architecture.yaml``, ``spec.yaml``, ``handover.yaml`` |

The pattern is the end-of-run handover's (``agent/graph/document.py``, ``flow/handover.py``): **code fills every number, ID, hash and status from the
records; the model writes the prose blocks only; a gate refuses a document whose filled blocks disagree with the records.** A document is a header, then
blocks marked ``<!-- filled:NAME -->`` (code only) and ``<!-- prose:NAME -->`` (the model's words, every number in them vouched for by the filled data).

A document's header says ``generated, not approved`` or ``approved by <user> on <date> (version <hash>)``. The version is a hash of every block, so a change
to the records or the prose is a new version and the old approval no longer stands. Approval is a user action: :func:`approve` is called by the Navigator's
action and by nothing else; ``docs/approvals.json`` is outside every role's write list (and denied by name in :mod:`agent.graph.roles`), and no generator or
gate writes it.

The same formats are read back by :func:`parse` (the ``--given-spec`` / ``--given-tests`` / ``--given-rtl`` documents of brief 261): a malformed document is
refused with the line and the reason.

No model is called in this module except through the ``llm`` argument of :func:`generate`; the prompt text is in the private knowledge repository.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Callable

import yaml

ROOT = Path(__file__).resolve().parents[2]
LLM = Callable[[str, str], str]

KINDS = ("requirements", "verification_plan", "design_spec")
FILES = {"requirements": "docs/REQUIREMENTS.md", "verification_plan": "docs/VERIFICATION_PLAN.md", "design_spec": "docs/DESIGN_SPEC.md"}
TITLES = {"requirements": "Requirements", "verification_plan": "Verification plan", "design_spec": "Design specification"}
OWNERS = {"requirements": "Requirements agent, with the user", "verification_plan": "Verifier", "design_spec": "Designer"}
APPROVALS = "docs/approvals.json"
GIVEN_DIR = "docs/given"
GIVEN_FILES = {"requirements": "REQUIREMENTS.md", "verification_plan": "VERIFICATION_PLAN.md", "design_spec": "DESIGN_SPEC.md"}
#: the prose blocks the model writes, per document: (name, heading)
PROSE = {"requirements": (("overview", "Overview"), ("assumptions", "Assumptions and open questions")),
         "verification_plan": (("strategy", "Strategy"), ("residual", "What the plan does not cover")),
         "design_spec": (("overview", "Overview"), ("decisions", "Design decisions and their reasons"))}
NOT_WRITTEN = "Not written: no model call was made for this block, or its reply was refused."
GENERATED = "generated, not approved"
MODALS = ("SHALL", "SHOULD", "WILL")
METHOD_LETTER = {"Test": "T", "Analysis": "A", "Inspection": "I", "Demonstration": "D"}
LETTER_METHOD = {v: k for k, v in METHOD_LETTER.items()}
#: testplan v1 verification methods -> the letter of the requirement's method column
ITEM_METHOD = {"sim_test": "T", "uvm_test": "T", "assertion": "T", "coverage_bin": "T", "sim_measurement": "T", "formal": "A", "formal_lean": "A",
               "timing": "A", "board_measurement": "D", "review": "I"}
ID_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$")
BLOCK_RX = re.compile(r"<!-- (filled|prose):(\w+) -->\n(.*?)\n<!-- /\1:\2 -->", re.S)


# --------------------------------------------------------------------------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------------------------------------------------------------------------
def _yaml(p: Path) -> Any:
    try:
        return yaml.safe_load(Path(p).read_text())
    except (OSError, yaml.YAMLError):
        return None


def _json(p: Path) -> Any:
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _rel(design: Path, p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(Path(design).resolve()))
    except ValueError:
        try:
            return str(Path(p).resolve().relative_to(ROOT))
        except ValueError:
            return str(p)


def _cell(v: Any) -> str:
    s = " ".join(str(v if v is not None else "").split())
    return s.replace("|", "\\|")


def _uncell(s: str) -> str:
    return s.replace("\\|", "|").strip()


def table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return out


def _count(items: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in items:
        out[i] = out.get(i, 0) + 1
    return dict(sorted(out.items()))


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def design_name(design: Path) -> str:
    return Path(design).resolve().name


def _record(design: Path, p: Path, why: str) -> dict[str, str]:
    return {"file": _rel(design, p), "sha256": _sha(p), "what": why}


def _readiness():
    from flow import readiness
    return readiness


def _rationale(design: Path) -> dict[str, str]:
    """``{requirement id: text}`` from a design's own ``rationale.yaml`` or the site's data file. The date a rationale was written stays in the data file; the
    document and the site show the words only (owner, 2026-12-01)."""
    d = Path(design).resolve()
    names = [d.name, f"{d.parent.name}_{d.name}"]
    for p in [d / "rationale.yaml"] + [ROOT / "site" / "data" / "rationale" / f"{n}.yaml" for n in names]:
        doc = _yaml(p) if p.is_file() else None
        if isinstance(doc, dict) and isinstance(doc.get("requirements"), list):
            return {str(r["id"]): " ".join(str(r.get("text", "")).split()) for r in doc["requirements"] if isinstance(r, dict) and r.get("id") and r.get("text")}
    return {}


def _verified(design: Path) -> dict[str, Any]:
    v = _json(Path(design) / "verified.json")
    return v if isinstance(v, dict) else {}


def _plan(design: Path) -> dict[str, Any]:
    """The v1 plan (v0 upgraded in memory) or ``{}`` when the design has no test plan."""
    if not (Path(design) / "verif" / "testplan.yaml").is_file():
        return {}
    try:
        from flow import trace_v1
        return trace_v1.load(Path(design))
    except Exception:                                                         # noqa: BLE001 (a design whose plan does not load has no plan here)
        return {}


def _spec(design: Path) -> dict[str, Any]:
    s = _yaml(Path(design) / "spec.yaml") if (Path(design) / "spec.yaml").is_file() else None
    return s if isinstance(s, dict) else {}


# --------------------------------------------------------------------------------------------------------------------------------------------
# facts: what the records say (code only)
# --------------------------------------------------------------------------------------------------------------------------------------------
def _letters(row: dict[str, Any], items: list[dict[str, Any]]) -> str:
    """The method letters of a requirement: its own ``method``/``proof`` (brief 227), else the methods of the plan items that verify it."""
    R = _readiness()
    m = R.method_of(row)
    got = [METHOD_LETTER[m]] if m else []
    for it in items:
        L = ITEM_METHOD.get(str(it.get("method")))
        if L and L not in got:
            got.append(L)
    for p in row.get("proof") or []:
        L = METHOD_LETTER.get(R.PROOF_TO_METHOD.get(str(p), ""))
        if L and L not in got:
            got.append(L)
    return ", ".join(sorted(got)) or "none stated"


def facts_requirements(design: Path) -> dict[str, Any]:
    design = Path(design)
    R = _readiness()
    spec, plan, ver = _spec(design), _plan(design), _verified(design)
    rows_in = [r for r in spec.get("requirements") or [] if isinstance(r, dict) and r.get("id")]
    source = "spec.yaml"
    if not rows_in or not any(r.get("text") for r in rows_in):                  # a function spec lists ids only; the plan holds the words
        rows_in, source = [r for r in plan.get("requirements") or [] if isinstance(r, dict) and r.get("id")], "verif/testplan.yaml"
    by_plan = {str(r["id"]): r for r in plan.get("requirements") or [] if isinstance(r, dict) and r.get("id")}
    items_of: dict[str, list[dict[str, Any]]] = {}
    for it in plan.get("verification") or []:
        for rid in it.get("requirements") or []:
            items_of.setdefault(str(rid), []).append(it)
    vrows = {str(r["id"]): r for r in ver.get("requirements") or [] if isinstance(r, dict) and r.get("id")}
    why = _rationale(design)
    rows = []
    for r in rows_in:
        rid = str(r["id"])
        p = by_plan.get(rid, {})
        text = " ".join(str(r.get("text") or p.get("text") or "").split())
        modal = R.modal_of({"modal": r.get("modal"), "text": text})
        ev = [str(i.get("id")) for i in items_of.get(rid, []) if i.get("id")]
        v = vrows.get(rid, {})
        if r.get("validated_by_user"):
            vb = r["validated_by_user"] if isinstance(r["validated_by_user"], dict) else {}
            origin = f"confirmed by {vb.get('who', 'the user')} on {vb.get('when', 'a recorded date')}"
        elif r.get("derived"):
            origin = "derived default, not confirmed by the user"
        elif isinstance(r.get("origin"), dict):
            origin = f"{r['origin'].get('kind', 'recorded')}: {r['origin'].get('detail', '')}".strip(": ")
        elif r.get("origin"):
            origin = str(r["origin"])
        else:
            origin = f"written in {source}" + (f" ({r.get('source') or p.get('source')})" if (r.get("source") or p.get("source")) else "")
        rows.append({"id": rid, "modal": (modal or "shall").upper(), "modal_stated": bool(modal), "text": text,
                     "method": _letters({**r, **{k: p[k] for k in ("method",) if k in p and "method" not in r}}, items_of.get(rid, [])),
                     "evidence": ev or [str(x) for x in (r.get("evidence") if isinstance(r.get("evidence"), list) else ([r["evidence"]] if r.get("evidence") else []))],
                     "status": str(v.get("state") or "not evaluated"),
                     "agreement": str((v.get("agreement") or {}).get("status") or r.get("spec_status") or p.get("spec_status") or "draft"),
                     "origin": origin, "rationale": why.get(rid, "")})
    defaults = []
    for q in spec.get("resolved_questions") or []:
        if isinstance(q, dict) and (q.get("question") or q.get("id")):
            defaults.append({"question": " ".join(str(q.get("question", q.get("id"))).split())[:240], "answer": " ".join(str(q.get("answer", "")).split())[:240],
                             "status": str(q.get("status") or "answered"), "risk": str(q.get("risk") or "")})
    iface: list[dict[str, str]] = []
    if isinstance(spec.get("ports"), list):
        for p in spec["ports"]:
            if isinstance(p, dict) and p.get("name"):
                iface.append({"item": str(p["name"]), "value": f"{p.get('dir', '')} {p.get('width', 1)} bit(s)" + (f"; {p['note']}" if p.get("note") else "")})
    elif isinstance(spec.get("interface"), dict):
        for k, val in spec["interface"].items():
            iface.append({"item": str(k), "value": json.dumps(val, sort_keys=True) if isinstance(val, (dict, list)) else str(val)})
    returns = []
    sr = _json(design / "build" / "requirements" / "spec_returns.json")
    for e in (sr.get("returns") if isinstance(sr, dict) else sr) or []:
        if isinstance(e, dict):
            returns.append({"id": str(e.get("id") or e.get("gap") or ""), "when": str(e.get("when") or e.get("at") or ""),
                            "what": " ".join(str(e.get("what") or e.get("summary") or e.get("claim") or e.get("reason") or e.get("verdict") or "").split())[:240]})
    srcs = [("spec.yaml", "the requirements"), ("verif/testplan.yaml", "the test plan"), ("verified.json", "the evidence roll-up")]
    records = [_record(design, design / f, w) for f, w in srcs if (design / f).is_file()]
    return {"design": design_name(design), "source": source, "rows": rows, "defaults": defaults, "interface": iface, "returns": returns, "records": records,
            "label": str(ver.get("label") or ""), "counts": {"requirements": len(rows), "modal": _count([r["modal"] for r in rows]),
                                                             "status": _count([r["status"] for r in rows]),
                                                             "method": _count([x.strip() for r in rows for x in r["method"].split(",")]),
                                                             "agreed_by_a_human": sum(1 for r in rows if r["agreement"] in ("agreed", "agreed_human")),
                                                             "with_rationale": sum(1 for r in rows if r["rationale"])}}


def facts_verification_plan(design: Path) -> dict[str, Any]:
    design = Path(design)
    plan, ver = _plan(design), _verified(design)
    items = {str(i.get("id")): i for i in plan.get("verification") or [] if isinstance(i, dict) and i.get("id")}
    views: dict[str, dict[str, Any]] = {}
    for r in ver.get("requirements") or []:
        for iv in r.get("item_views") or []:
            views[str(iv.get("id"))] = iv
    rows = []
    for rq in plan.get("requirements") or []:
        rid = str(rq.get("id"))
        mine = [i for i in items.values() if rid in (i.get("requirements") or [])]
        if not mine:
            rows.append({"requirement": rid, "test": "none", "method": "none", "author": "", "state": "no evidence in the plan", "title": ""})
        for i in mine:
            v = views.get(str(i.get("id")), {})
            rows.append({"requirement": rid, "test": str(i.get("id")), "method": str(i.get("method") or ""),
                         "author": str(v.get("bench_author") or i.get("written_by") or "not recorded").replace("_", " "),
                         "state": str(v.get("status") or "not evaluated"), "title": " ".join(str(i.get("title") or "").split())[:160]})
    checks: list[dict[str, str]] = []
    mut = _yaml(design / "verif" / "mutants.yaml") if (design / "verif" / "mutants.yaml").is_file() else None
    if isinstance(mut, dict) and isinstance(mut.get("mutants"), list):
        checks.append({"kind": "mutation targets", "what": f"{len(mut['mutants'])} seeded faults in verif/mutants.yaml (classes: " +
                       ", ".join(f"{k} {n}" for k, n in _count([str(m.get('class', 'unclassed')) for m in mut["mutants"] if isinstance(m, dict)]).items()) + ")",
                       "file": "verif/mutants.yaml", "sha256": _sha(design / "verif" / "mutants.yaml")})
    for sub, kind in (("checkers", "bound assertion or cover checker (SVA)"), ("formal", "formal job or proof file")):
        d = design / "verif" / sub
        for p in sorted(d.glob("*")) if d.is_dir() else []:
            if p.is_file() and p.suffix in (".sv", ".svh", ".sby", ".yaml", ".py", ".v", ".vhd"):
                checks.append({"kind": kind, "what": p.name, "file": _rel(design, p), "sha256": _sha(p)})
    for name in ("coverage_plan.yaml", "coverage.yaml", "covers.yaml"):
        for base in (design / "verif", design / "tests"):
            if (base / name).is_file():
                checks.append({"kind": "coverage plan", "what": name, "file": _rel(design, base / name), "sha256": _sha(base / name)})
    floors = _yaml(ROOT / "flow" / "verif_floors.yaml") or {}
    gates = _json(design / "build" / "verif" / "verif_gates.json") or _json(design / "build" / "verif_gates.json") or {}
    cfg = _json(design / "build" / "services" / "services.json") or {}
    profile = {"level": str(gates.get("level") or ""), "label": str(ver.get("label") or "not evaluated"), "floors": {str(k): v for k, v in sorted(floors.items())}
              if isinstance(floors, dict) else {}, "label_kind": str(ver.get("label_kind") or ""),
              "given_tests": str(cfg.get("verification_label") or "")}
    exit_c = [{"id": str(c.get("id")), "detail": " ".join(str(c.get("detail", "")).split())[:300]} for c in ver.get("criteria") or [] if isinstance(c, dict) and c.get("id")]
    limits = [" ".join(str(x).split()) for x in ver.get("limits") or []]
    srcs = [("verif/testplan.yaml", "the test plan"), ("verified.json", "the evidence roll-up"), ("verif/mutants.yaml", "the mutation targets")]
    records = [_record(design, design / f, w) for f, w in srcs if (design / f).is_file()] + [_record(design, ROOT / "flow" / "verif_floors.yaml", "the V3 floors")]
    return {"design": design_name(design), "rows": rows, "checks": checks, "profile": profile, "exit": exit_c, "limits": limits, "records": records,
            "notes": " ".join(str(plan.get("notes") or "").split()),
            "counts": {"requirements": len(plan.get("requirements") or []), "tests": len(items), "rows": len(rows),
                       "state": _count([r["state"] for r in rows]), "mutants": len(mut["mutants"]) if isinstance(mut, dict) and isinstance(mut.get("mutants"), list) else 0,
                       "authors": _count([r["author"] for r in rows if r["test"] != "none"])}}


def facts_design_spec(design: Path) -> dict[str, Any]:
    design = Path(design)
    spec, arch, hand = _spec(design), _yaml(design / "architecture.yaml") if (design / "architecture.yaml").is_file() else {}, \
        _yaml(design / "handover.yaml") if (design / "handover.yaml").is_file() else {}
    arch, hand = arch if isinstance(arch, dict) else {}, hand if isinstance(hand, dict) else {}
    tgt = hand.get("target") if isinstance(hand.get("target"), dict) else {}
    ident = [("design", design_name(design)), ("part", tgt.get("part") or spec.get("part")), ("board", tgt.get("board") or spec.get("board")),
             ("top module", tgt.get("top") or spec.get("top") or spec.get("function")), ("tool", tgt.get("tool"))]
    ident = [{"item": k, "value": " ".join(str(v).split())} for k, v in ident if v]
    iface: list[dict[str, str]] = []
    if isinstance(spec.get("ports"), list):
        for p in spec["ports"]:
            if isinstance(p, dict) and p.get("name"):
                iface.append({"name": str(p["name"]), "direction": str(p.get("dir", "")), "width": str(p.get("width", 1)), "note": " ".join(str(p.get("note", "")).split())})
    elif isinstance(spec.get("interface"), dict):
        for k, val in spec["interface"].items():
            iface.append({"name": str(k), "direction": "", "width": "", "note": " ".join((json.dumps(val, sort_keys=True) if isinstance(val, (dict, list)) else str(val)).split())})
    elif isinstance(hand.get("interfaces"), list):
        for p in hand["interfaces"]:
            if isinstance(p, dict) and p.get("name"):
                iface.append({"name": str(p["name"]), "direction": "", "width": "", "note": " ".join((str(p.get("type", "")) + ": " + str(p.get("note", ""))).split())})
    params = []
    if isinstance(hand.get("parameters"), list):
        for p in hand["parameters"]:
            if isinstance(p, dict) and p.get("name"):
                params.append({"name": str(p["name"]), "value": str(p.get("value", "")), "range": " ".join(str(p.get("legal", "")).split()), "note": " ".join(str(p.get("note", "")).split())})
    elif isinstance(spec.get("parameters"), dict):
        for k, val in spec["parameters"].items():
            if isinstance(val, dict):
                params.append({"name": str(k), "value": "", "range": " ".join(str(val.get("range", "")).split()), "note": " ".join(str(val.get("meaning", "")).split())})
            else:
                params.append({"name": str(k), "value": str(val), "range": "", "note": ""})
    clocks = []
    for c in (hand.get("clocks") if isinstance(hand.get("clocks"), list) else spec.get("clocks") if isinstance(spec.get("clocks"), list) else []):
        if isinstance(c, dict) and c.get("name"):
            clocks.append({"name": str(c["name"]), "mhz": str(c.get("mhz", c.get("freq_mhz", ""))), "note": " ".join(str(c.get("note", c.get("source", ""))).split())})
    for c in arch.get("clock_domains") or []:
        if isinstance(c, dict) and c.get("name") and not any(x["name"] == str(c.get("clock", c["name"])) for x in clocks):
            clocks.append({"name": str(c.get("clock", c["name"])), "mhz": str(c.get("freq_mhz", "")), "note": f"architecture.yaml clock domain {c['name']}"})
    resets = []
    if isinstance(hand.get("resets"), list):
        for r in hand["resets"]:
            if isinstance(r, dict) and r.get("name"):
                resets.append({"name": str(r["name"]), "active": str(r.get("active", "")), "note": " ".join(str(r.get("note", "")).split())})
    elif isinstance(spec.get("reset"), dict):
        r = spec["reset"]
        resets.append({"name": str(r.get("port", "reset")), "active": str(r.get("polarity", "")), "note": " ".join(str(r.get("effect", r.get("kind", ""))).split())})
    elif isinstance(spec.get("interface"), dict) and spec["interface"].get("reset"):
        resets.append({"name": "reset", "active": "", "note": " ".join(str(spec["interface"]["reset"]).split())})
    regs = []
    rm = spec.get("registers")
    for r in (rm.get("map") if isinstance(rm, dict) else rm) or []:
        if isinstance(r, dict) and r.get("name"):
            regs.append({"offset": str(r.get("offset", r.get("addr", ""))), "name": str(r["name"]), "access": str(r.get("access", "")), "reset": str(r.get("reset", "")),
                         "bits": " ".join(str(r.get("bits", r.get("note", ""))).split())})
    blocks = [{"name": str(b.get("name")), "function": " ".join(str(b.get("function", "")).split())} for b in arch.get("blocks") or [] if isinstance(b, dict) and b.get("name")]
    pred = arch.get("predicted_resources") if isinstance(arch.get("predicted_resources"), dict) else {}
    budget = spec.get("budget") if isinstance(spec.get("budget"), dict) else (spec.get("resources_expected") if isinstance(spec.get("resources_expected"), dict) else {})
    meas = []
    for m in hand.get("measurements") or []:
        if isinstance(m, dict) and m.get("id"):
            meas.append({"id": str(m["id"]), "what": " ".join(str(m.get("what", "")).split()), "value": str(m.get("value", "")), "unit": str(m.get("unit", "")),
                         "record": str(m.get("record", "")), "sha256": str(m.get("sha256", ""))[:16], "conditions": " ".join(str(m.get("conditions", "")).split())[:200]})
    variants = [{"id": str(v.get("id")), "latency": str(v.get("latency", "")), "throughput": str(v.get("throughput", "")), "protocol": " ".join(str(v.get("protocol", "")).split())[:160]}
                for v in spec.get("variants") or [] if isinstance(v, dict) and v.get("id")]
    gaps = [{"about": str(g.get("about", "")), "text": " ".join(str(g.get("text", "")).split())} for g in hand.get("gaps") or [] if isinstance(g, dict)]
    openq = [" ".join(str(x).split()) for x in (hand.get("open_questions") or []) if isinstance(x, (str, int, float))] \
        + [" ".join(str(x.get("question", x)).split()) for x in (spec.get("open_questions") or []) if isinstance(x, dict)]
    nxt = [" ".join(str(x).split()) for x in hand.get("next_steps") or [] if isinstance(x, (str, int, float))]
    srcs = [("architecture.yaml", "the architecture"), ("spec.yaml", "the specification"), ("handover.yaml", "the handover")]
    records = [_record(design, design / f, w) for f, w in srcs if (design / f).is_file()]
    rtl = sorted((design / "rtl").glob("*")) if (design / "rtl").is_dir() else []
    return {"design": design_name(design), "title": str(hand.get("title") or spec.get("title") or design_name(design)), "identity": ident, "interface": iface, "parameters": params,
            "clocks": clocks, "resets": resets, "registers": regs, "blocks": blocks, "predicted": {str(k): v for k, v in pred.items()}, "budget": {str(k): v for k, v in budget.items()},
            "measurements": meas, "variants": variants, "gaps": gaps, "open_questions": openq, "next_steps": nxt, "records": records,
            "rtl_files": [{"file": _rel(design, p), "sha256": _sha(p)} for p in rtl if p.is_file()],
            "counts": {"ports": len(iface), "parameters": len(params), "clocks": len(clocks), "registers": len(regs), "blocks": len(blocks), "measurements": len(meas),
                       "gaps": len(gaps), "open_questions": len(openq), "rtl_files": len([p for p in rtl if p.is_file()])}}


FACTS = {"requirements": facts_requirements, "verification_plan": facts_verification_plan, "design_spec": facts_design_spec}


def facts(design: Path, kind: str) -> dict[str, Any]:
    return FACTS[kind](Path(design))


# --------------------------------------------------------------------------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------------------------------------------------------------------------
def _records_block(f: dict[str, Any]) -> list[str]:
    return table(["File", "SHA-256", "What it is"], [[r["file"], r["sha256"][:16], r["what"]] for r in f["records"]]) if f["records"] else ["No source records."]


def _kv(d: dict[str, int]) -> str:
    return ", ".join(f"{k} {v}" for k, v in d.items()) or "none"


def blocks_requirements(f: dict[str, Any]) -> list[tuple[str, str, str, list[str]]]:
    """(kind, name, heading, lines) in document order; a ``prose`` block's lines are placeholders the model's text replaces."""
    c = f["counts"]
    rows = f["rows"]
    summary = [f"- {_plural(c['requirements'], 'requirement')} for `{f['design']}`, read from {f['source']}: {_kv(c['modal'])}.",
               f"- Verification methods (T test, A analysis, I inspection, D demonstration): {_kv(c['method'])}.",
               f"- Evidence state: {_kv(c['status'])}.",
               f"- Agreed by a human: {c['agreed_by_a_human']} of {c['requirements']}. With a rationale: {c['with_rationale']} of {c['requirements']}."]
    if f["label"]:
        summary.append(f"- Roll-up label: {f['label']}.")
    req = table(["ID", "Modal", "Requirement", "Method", "Evidence", "Status", "Origin"],
                [[r["id"], r["modal"], r["text"], r["method"], ", ".join(r["evidence"]) or "none named", r["status"], r["origin"]] for r in rows])
    why = table(["ID", "Why it is a requirement"], [[r["id"], r["rationale"]] for r in rows if r["rationale"]]) if c["with_rationale"] else ["No rationale is recorded for this design."]
    dflt = table(["Question", "Answer", "Status", "Risk"], [[d["question"], d["answer"], d["status"], d["risk"]] for d in f["defaults"]]) if f["defaults"] \
        else ["No resolved questions are recorded."]
    iface = table(["Item", "Contract"], [[i["item"], i["value"]] for i in f["interface"]]) if f["interface"] else ["No interface is recorded in the specification."]
    chg = table(["Return", "When", "What changed"], [[r["id"], r["when"], r["what"]] for r in f["returns"]]) if f["returns"] else ["No change after a spec return is recorded."]
    return [("filled", "summary", "Summary", summary), ("prose", "overview", "Overview", []),
            ("filled", "requirements", "Requirements", req), ("filled", "rationale", "Rationale", why),
            ("filled", "defaults", "Defaults and confirmations", dflt), ("filled", "interface", "Interface contract", iface),
            ("filled", "changes", "Change record", chg), ("prose", "assumptions", "Assumptions and open questions", []),
            ("filled", "records", "Records", _records_block(f))]


def blocks_verification_plan(f: dict[str, Any]) -> list[tuple[str, str, str, list[str]]]:
    c, p = f["counts"], f["profile"]
    summary = [f"- {_plural(c['requirements'], 'requirement')} and {_plural(c['tests'], 'test item')} in the plan for `{f['design']}`; {_plural(c['rows'], 'row')} in the map.",
               f"- State of the rows: {_kv(c['state'])}.", f"- Who wrote the evidence: {_kv(c['authors'])}.",
               f"- Mutation targets: {c['mutants']}.", f"- Roll-up label: {p['label']}."]
    mp = table(["Requirement", "Test", "Method", "Written by", "State"], [[r["requirement"], r["test"], r["method"], r["author"], r["state"]] for r in f["rows"]]) \
        if f["rows"] else ["The design has no test plan."]
    ck = table(["Kind", "What", "File", "SHA-256"], [[k["kind"], k["what"], k["file"], k["sha256"][:16]] for k in f["checks"]]) if f["checks"] else ["No checkers, formal jobs, coverage plan or mutants are recorded."]
    fl = [f"- Level in the gate record: {p['level'] or 'not recorded'}.", f"- Label of the roll-up: {p['label']}."]
    if p["given_tests"]:
        fl.append(f"- Given tests: {p['given_tests']}.")
    fl += [f"- Floor {k}: {v}." for k, v in p["floors"].items()]
    ex = table(["Criterion", "State"], [[e["id"], e["detail"]] for e in f["exit"]]) if f["exit"] else ["No exit criteria are recorded (no roll-up)."]
    lim = [f"- {x}" for x in f["limits"]] or ["No limits are recorded."]
    return [("filled", "summary", "Summary", summary), ("prose", "strategy", "Strategy", []),
            ("filled", "map", "Requirement to test map", mp), ("filled", "checks", "Checkers, formal jobs, coverage and mutation targets", ck),
            ("filled", "profile", "Verification profile and floors", fl), ("filled", "exit", "Exit criteria", ex), ("filled", "limits", "Limits of the evidence", lim),
            ("prose", "residual", "What the plan does not cover", []), ("filled", "records", "Records", _records_block(f))]


def blocks_design_spec(f: dict[str, Any]) -> list[tuple[str, str, str, list[str]]]:
    c = f["counts"]
    summary = [f"- `{f['design']}`: {f['title']}.",
               f"- {_plural(c['ports'], 'interface item')}, {_plural(c['parameters'], 'parameter')}, {_plural(c['clocks'], 'clock')}, {_plural(c['registers'], 'register')}, "
               f"{_plural(c['blocks'], 'architecture block')}, {_plural(c['rtl_files'], 'RTL file')}.",
               f"- {_plural(c['measurements'], 'measured result')}; {_plural(c['gaps'], 'gap')} and {_plural(c['open_questions'], 'open question')} recorded."]
    ident = table(["Item", "Value"], [[i["item"], i["value"]] for i in f["identity"]])
    iface = table(["Name", "Direction", "Width", "Description"], [[i["name"], i["direction"], i["width"], i["note"]] for i in f["interface"]]) if f["interface"] else ["No interface is recorded."]
    par = table(["Name", "Value", "Range", "Meaning"], [[p["name"], p["value"], p["range"], p["note"]] for p in f["parameters"]]) if f["parameters"] else ["No parameters are recorded."]
    ck = (table(["Clock", "MHz", "Note"], [[x["name"], x["mhz"], x["note"]] for x in f["clocks"]]) if f["clocks"] else ["No clock is recorded."]) + [""] + \
        (table(["Reset", "Active", "Note"], [[x["name"], x["active"], x["note"]] for x in f["resets"]]) if f["resets"] else ["No reset is recorded."])
    reg = table(["Offset", "Name", "Access", "Reset", "Fields"], [[r["offset"], r["name"], r["access"], r["reset"], r["bits"]] for r in f["registers"]]) if f["registers"] \
        else ["The design has no register map in its specification."]
    arch = (table(["Block", "Function"], [[b["name"], b["function"]] for b in f["blocks"]]) if f["blocks"] else ["No architecture blocks are recorded."]) + \
        ([""] + table(["Variant", "Latency (clocks)", "Throughput", "Protocol"], [[v["id"], v["latency"], v["throughput"], v["protocol"]] for v in f["variants"]]) if f["variants"] else [])
    bud = []
    if f["budget"]:
        bud += ["Budget in the specification:", ""] + table(["Resource", "Budget"], [[k, json.dumps(v) if isinstance(v, (dict, list)) else v] for k, v in f["budget"].items()]) + [""]
    if f["predicted"]:
        bud += ["Predicted by the architecture:", ""] + table(["Resource", "Predicted"], [[k, json.dumps(v) if isinstance(v, (dict, list)) else v] for k, v in f["predicted"].items()]) + [""]
    bud += (["Measured results:", ""] + table(["ID", "What", "Value", "Unit", "Record", "SHA-256", "Conditions"],
                                              [[m["id"], m["what"], m["value"], m["unit"], m["record"], m["sha256"], m["conditions"]] for m in f["measurements"]])) \
        if f["measurements"] else ["No measured result is recorded."]
    op = [f"- Gap ({g['about']}): {g['text']}" for g in f["gaps"]] + [f"- Open question: {q}" for q in f["open_questions"]] + [f"- Next step: {s}" for s in f["next_steps"]] or \
        ["No open item is recorded."]
    rt = table(["File", "SHA-256"], [[r["file"], r["sha256"][:16]] for r in f["rtl_files"]]) if f["rtl_files"] else ["No RTL files are recorded."]
    return [("filled", "summary", "Summary", summary), ("prose", "overview", "Overview", []), ("filled", "identity", "Identity and target", ident),
            ("filled", "interface", "Interface", iface), ("filled", "parameters", "Parameters", par), ("filled", "clocks", "Clocks and resets", ck),
            ("filled", "registers", "Register map", reg), ("filled", "architecture", "Architecture", arch), ("filled", "budgets", "Budgets and measured results", bud),
            ("prose", "decisions", "Design decisions and their reasons", []), ("filled", "open", "Open items", op), ("filled", "rtl", "RTL files", rt),
            ("filled", "records", "Records", _records_block(f))]


BLOCKS = {"requirements": blocks_requirements, "verification_plan": blocks_verification_plan, "design_spec": blocks_design_spec}


def _prose_text(prose: dict[str, str] | None, name: str) -> str:
    t = (prose or {}).get(name)
    return t.strip() if isinstance(t, str) and t.strip() else NOT_WRITTEN


def block_texts(kind: str, f: dict[str, Any], prose: dict[str, str] | None = None) -> list[tuple[str, str, str, str]]:
    """(block kind, name, heading, text) in order."""
    out = []
    for bk, name, head, lines in BLOCKS[kind](f):
        out.append((bk, name, head, "\n".join(lines) if bk == "filled" else _prose_text(prose, name)))
    return out


def version_of(blocks: list[tuple[str, str, str, str]]) -> str:
    h = hashlib.sha256()
    for bk, name, _head, text in blocks:
        h.update(f"{bk}:{name}\n{text}\n".encode())
    return h.hexdigest()[:12]


def status_line(version: str, approval: dict[str, Any] | None) -> str:
    if approval and approval.get("version") == version:
        return f"approved by {approval.get('by')} on {approval.get('date')} (version {version})"
    return GENERATED


def render(design: Path, kind: str, f: dict[str, Any] | None = None, prose: dict[str, str] | None = None, approval: dict[str, Any] | None = None) -> str:
    f = f or facts(design, kind)
    blocks = block_texts(kind, f, prose)
    version = version_of(blocks)
    out = [f"# {TITLES[kind]}: {f['design']}", "", f"Owner: {OWNERS[kind]}", f"Status: {status_line(version, approval)}", f"Version: {version}", "",
           "Every number, ID, hash and status below is filled by code from the design's records; the model writes only the prose blocks. "
           "A change to a record or to a prose block makes a new version, and an approval applies to one version only.", ""]
    for bk, name, head, text in blocks:
        if name != "summary" or True:
            out += [f"## {head}", "", f"<!-- {bk}:{name} -->", text, f"<!-- /{bk}:{name} -->", ""]
    return "\n".join(out).rstrip() + "\n"


# --------------------------------------------------------------------------------------------------------------------------------------------
# approval (a user action only)
# --------------------------------------------------------------------------------------------------------------------------------------------
def approvals(design: Path) -> dict[str, Any]:
    a = _json(Path(design) / APPROVALS)
    return a if isinstance(a, dict) else {}


def current_version(design: Path, kind: str) -> str | None:
    p = Path(design) / FILES[kind]
    if not p.is_file():
        return None
    m = re.search(r"^Version: (\w+)$", p.read_text(), re.M)
    return m.group(1) if m else None


def approve(design: Path, kind: str, name: str, via: str, today: str | None = None) -> dict[str, Any]:
    """Record the user's approval of the document's current version. ``via`` must be ``navigator``: this function is the Navigator's approve action, and no
    role, generator or gate calls it. The document is then re-rendered so its header reads ``approved by ...``. The requirements document's approval is also the freeze
    (``build/requirements/user_freeze.json``)."""
    if kind not in KINDS:
        raise ValueError(f"unknown document {kind!r}")
    if via != "navigator":
        raise PermissionError("approval is a user action: only the Navigator's approve action records it")
    name = " ".join(str(name or "").split())[:60]
    if not name:
        raise ValueError("the approval needs the name of the person approving")
    design = Path(design)
    p = design / FILES[kind]
    if not p.is_file():
        raise ValueError(f"{FILES[kind]} does not exist yet")
    bad = gate(design, kind)
    if bad:
        raise ValueError("the document does not pass its gate, so it is not approved: " + "; ".join(bad[:3]))
    version = current_version(design, kind)
    rec = {"by": name, "date": today or time.strftime("%Y-%m-%d"), "version": version, "via": via}
    allr = approvals(design)
    allr[kind] = rec
    (design / APPROVALS).write_text(json.dumps(allr, indent=1, sort_keys=True) + "\n")
    text = p.read_text()
    p.write_text(re.sub(r"^Status: .*$", f"Status: {status_line(version, rec)}", text, count=1, flags=re.M))
    if kind == "requirements":
        d = design / "build" / "requirements"
        d.mkdir(parents=True, exist_ok=True)
        (d / "user_freeze.json").write_text(json.dumps({"frozen_by": name, "date": rec["date"], "version": version}, indent=1) + "\n")
    return rec


# --------------------------------------------------------------------------------------------------------------------------------------------
# reading a document back, and the gate
# --------------------------------------------------------------------------------------------------------------------------------------------
def split_blocks(text: str) -> dict[str, tuple[str, str]]:
    """``{name: (filled|prose, body)}`` of a document."""
    return {m.group(2): (m.group(1), m.group(3)) for m in BLOCK_RX.finditer(text)}


def prose_allowed(f: dict[str, Any]) -> set[str]:
    from flow import handover as H
    toks: set[str] = set()
    toks |= H._tokens_of_text(json.dumps(f, sort_keys=True, default=str))
    return toks


def unvouched(text: str, f: dict[str, Any]) -> list[str]:
    from flow import handover as H
    return H.unvouched(text, prose_allowed(f))


def merge_prose(kind: str, f: dict[str, Any], reply: str | dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    """The model's reply (a JSON object, or its text) to the prose blocks: ``({name: text}, notes)``. Only the prose names of this document are taken; a key
    naming a filled field is ignored; a text with a number the records do not vouch for is refused, so the filled value stays the record's."""
    notes: list[str] = []
    if isinstance(reply, str):
        t = reply.strip()
        m = re.search(r"\{.*\}", t, re.S)
        try:
            reply = json.loads(m.group(0)) if m else {}
        except ValueError:
            reply = {}
            notes.append("the reply was not a JSON object")
    out: dict[str, str] = {}
    names = [n for n, _ in PROSE[kind]]
    for k in reply if isinstance(reply, dict) else []:
        if k not in names:
            notes.append(f"{k}: not a prose block of this document, ignored (filled fields belong to the records)")
    for n in names:
        v = reply.get(n) if isinstance(reply, dict) else None
        if not isinstance(v, str) or not v.strip():
            continue
        bad = unvouched(v, f)
        if bad:
            notes.append(f"{n}: refused, numbers the records do not give: {', '.join(bad[:5])}")
            continue
        if "<!--" in v or re.search(r"^#{1,6} ", v, re.M):
            notes.append(f"{n}: refused, it carries markup that would break the document's structure")
            continue
        out[n] = v.strip()
    return out, notes


def prose_of(text: str, kind: str) -> dict[str, str]:
    bl = split_blocks(text)
    return {n: b for n, (bk, b) in bl.items() if bk == "prose" and b.strip() != NOT_WRITTEN and n in dict(PROSE[kind])}


def gate(design: Path, kind: str) -> list[str]:
    """Problems with a committed document: ``[]`` when its filled blocks equal what the records give now, its prose carries no number the records do not,
    its version is the hash of its blocks, and its status line agrees with ``docs/approvals.json``. A missing document is a problem only when asked for."""
    design = Path(design)
    p = design / FILES[kind]
    if not p.is_file():
        return [f"{FILES[kind]} does not exist"]
    text = p.read_text()
    f = facts(design, kind)
    want = {n: (bk, t) for bk, n, _h, t in block_texts(kind, f, None)}
    got = split_blocks(text)
    why: list[str] = []
    for n, (bk, t) in want.items():
        if n not in got or got[n][0] != bk:
            why.append(f"block {bk}:{n} is missing")
            continue
        if bk == "filled" and got[n][1] != t:
            a, b = got[n][1].splitlines(), t.splitlines()
            i = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
            why.append(f"filled block {n} disagrees with the records (line {i + 1} of the block: document {a[i][:90] if i < len(a) else '(ends)'!r}, records "
                       f"{b[i][:90] if i < len(b) else '(ends)'!r}); regenerate the document")
        if bk == "prose" and got[n][1].strip() != NOT_WRITTEN:
            bad = unvouched(got[n][1], f)
            if bad:
                why.append(f"prose block {n} has numbers the records do not give: {', '.join(bad[:5])}")
    extra = [n for n in got if n not in want]
    if extra:
        why.append("unknown blocks: " + ", ".join(extra))
    blocks = [(got[n][0], n, "", got[n][1]) for n in want if n in got]
    ver = re.search(r"^Version: (\w+)$", text, re.M)
    if not ver or ver.group(1) != version_of(blocks):
        why.append("the Version line is not the hash of the document's blocks (the document was edited by hand)")
    st = re.search(r"^Status: (.*)$", text, re.M)
    if not st:
        why.append("no Status line")
    else:
        ap = approvals(design).get(kind)
        v = ver.group(1) if ver else ""
        if st.group(1) == GENERATED:
            pass
        elif not ap or ap.get("version") != v or st.group(1) != status_line(v, ap):
            why.append("the Status line says approved, but docs/approvals.json holds no approval of this version")
    return why


def doc_status(design: Path, kind: str) -> dict[str, Any]:
    design = Path(design)
    p = design / FILES[kind]
    if not p.is_file():
        return {"kind": kind, "file": FILES[kind], "title": TITLES[kind], "owner": OWNERS[kind], "exists": False, "status": "not generated yet"}
    text = p.read_text()
    st = re.search(r"^Status: (.*)$", text, re.M)
    ver = re.search(r"^Version: (\w+)$", text, re.M)
    return {"kind": kind, "file": FILES[kind], "title": TITLES[kind], "owner": OWNERS[kind], "exists": True, "status": st.group(1) if st else "unknown",
            "version": ver.group(1) if ver else None, "approved": bool(st and st.group(1).startswith("approved by")), "problems": gate(design, kind)}


def summary_block(design: Path) -> dict[str, Any]:
    """What ``summary.json`` says about the documents: status of each, and (advisory) whether the verification plan was approved."""
    docs = [doc_status(design, k) for k in KINDS]
    plan = next(d for d in docs if d["kind"] == "verification_plan")
    req = next(d for d in docs if d["kind"] == "requirements")
    return {"documents": [{k: d.get(k) for k in ("kind", "file", "exists", "status", "version")} for d in docs],
            "requirements_frozen_by_user": bool(req.get("approved")),
            "verification_plan_note": ("the verification plan was approved by the user" if plan.get("approved") else
                                       "the verification plan is unapproved: the run continued, and its verification results are not signed off by the user"
                                       if plan.get("exists") else "no verification plan was generated")}


# --------------------------------------------------------------------------------------------------------------------------------------------
# generation (code, then the model's prose)
# --------------------------------------------------------------------------------------------------------------------------------------------
def prompt_for(kind: str, f: dict[str, Any]) -> tuple[str, str]:
    """(system, user) for the prose reply. The prompt text is in the private knowledge repository (``graph/gendocs/``)."""
    from agent.core.prompts import load as _p
    names = ", ".join(f"{n} ({h})" for n, h in PROSE[kind])
    return _p("graph/gendocs/system"), _p("graph/gendocs/user").format(TITLES[kind].lower(), names, json.dumps(f, indent=1, sort_keys=True, default=str)[:60000])


def generate(design: Path, kind: str, llm: LLM | None = None, write: bool = True) -> dict[str, Any]:
    """Write ``docs/<NAME>.md``. The filled blocks come from the records; with ``llm`` the prose blocks come from one model call whose reply goes through
    :func:`merge_prose`. A regenerated document keeps the prose of the one already there when no ``llm`` is given (and drops an approval whose version changed)."""
    design = Path(design)
    f = facts(design, kind)
    prose: dict[str, str] = {}
    notes: list[str] = []
    old = design / FILES[kind]
    if old.is_file():
        prose = prose_of(old.read_text(), kind)
        prose = {n: t for n, t in prose.items() if not unvouched(t, f)}
    if llm is not None:
        try:
            sysm, user = prompt_for(kind, f)
            got, notes = merge_prose(kind, f, llm(sysm, user))
            prose.update(got)
        except Exception as e:                                                 # noqa: BLE001 (a failed prose call leaves the filled document; never fails the run)
            notes.append(f"the prose call failed: {type(e).__name__}: {str(e)[:200]}")
    text = render(design, kind, f, prose, approvals(design).get(kind))
    if write:
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text(text)
    return {"kind": kind, "file": FILES[kind], "version": version_of(block_texts(kind, f, prose)), "notes": notes, "prose": sorted(prose)}


# --------------------------------------------------------------------------------------------------------------------------------------------
# reading a given document (brief 261's --given-spec / --given-tests / --given-rtl)
# --------------------------------------------------------------------------------------------------------------------------------------------
class DocError(ValueError):
    """A malformed document; ``problems`` is a list of ``(line, reason)``."""

    def __init__(self, name: str, problems: list[tuple[int, str]]):
        self.problems = problems
        super().__init__(f"{name}: " + "; ".join(f"line {n}: {r}" if n else r for n, r in problems[:6]) + (f" (and {len(problems) - 6} more)" if len(problems) > 6 else ""))


#: the table each document kind must carry: (heading, required columns)
REQUIRED = {"requirements": ("Requirements", ("ID", "Modal", "Requirement", "Method")),
            "verification_plan": ("Requirement to test map", ("Requirement", "Test", "Method")),
            "design_spec": ("Interface", ("Name", "Direction", "Width"))}


def _tables(text: str) -> dict[str, tuple[int, list[str], list[tuple[int, list[str]]]]]:
    """``{heading: (heading line, columns, [(line, cells)])}`` for the first table under each ``##`` heading."""
    lines = text.splitlines()
    out: dict[str, tuple[int, list[str], list[tuple[int, list[str]]]]] = {}
    head, i = None, 0
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^##\s+(.*?)\s*$", ln)
        if m:
            head = m.group(1)
        elif head and head not in out and ln.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1]):
            cols = [_uncell(c) for c in _split_row(ln)]
            rows, j = [], i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                rows.append((j + 1, [_uncell(c) for c in _split_row(lines[j])]))
                j += 1
            out[head] = (i + 1, cols, rows)
            i = j
            continue
        i += 1
    return out


def _split_row(line: str) -> list[str]:
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    return re.split(r"(?<!\\)\|", s)


def parse(text: str, kind: str, name: str = "document") -> dict[str, Any]:
    """Read a document of the formats above (generated, or written by hand in the same shape). Returns ``{"header": {...}, "rows": [dict, ...]}`` where the
    rows are the required table's, keyed by lower-case column name, each checked. Raises :class:`DocError` with the line and the reason of every problem."""
    why: list[tuple[int, str]] = []
    if kind not in REQUIRED:
        raise ValueError(f"unknown document kind {kind!r}")
    if not text.strip():
        raise DocError(name, [(0, "the document is empty")])
    lines = text.splitlines()
    header: dict[str, str] = {}
    for n, ln in enumerate(lines[:20], 1):
        m = re.match(r"^(Owner|Status|Version): (.*)$", ln)
        if m:
            header[m.group(1).lower()] = m.group(2).strip()
    st = header.get("status")
    if st is not None and st != GENERATED and not re.match(r"^approved by .+ on \d{4}-\d{2}-\d{2} \(version \w+\)$", st):
        why.append((next(n for n, ln in enumerate(lines, 1) if ln.startswith("Status:")), "the Status line must read 'generated, not approved' or 'approved by <user> on <date> (version <hash>)'"))
    heading, need = REQUIRED[kind]
    tabs = _tables(text)
    if heading not in tabs:
        raise DocError(name, why + [(0, f"no '## {heading}' section with a table (columns: {', '.join(need)})")])
    hl, cols, rows = tabs[heading]
    low = [c.lower() for c in cols]
    miss = [c for c in need if c.lower() not in low]
    if miss:
        raise DocError(name, why + [(hl, f"the '{heading}' table lacks the column(s) {', '.join(miss)} (it has {', '.join(cols)})")])
    out, seen = [], set()
    for ln, cells in rows:
        if len(cells) != len(cols):
            why.append((ln, f"{len(cells)} cells but the header has {len(cols)} columns"))
            continue
        r = {c.lower(): v for c, v in zip(cols, cells)}
        idk = {"requirements": "id", "verification_plan": "requirement", "design_spec": "name"}[kind]
        if not r.get(idk):
            why.append((ln, f"the {idk} cell is empty"))
        elif kind != "design_spec" and not ID_RX.match(r[idk]):
            why.append((ln, f"'{r[idk]}' is not an ID (letters, digits, '_', '.', '-')"))
        if kind == "requirements":
            if r["id"] in seen:
                why.append((ln, f"the ID {r['id']} appears twice"))
            seen.add(r["id"])
            if r["modal"].upper() not in MODALS:
                why.append((ln, f"Modal '{r['modal']}' is not SHALL, SHOULD or WILL"))
            if not r["requirement"]:
                why.append((ln, "the Requirement text is empty"))
            ms = [x.strip() for x in r["method"].split(",") if x.strip()]
            if not ms or any(x.upper() not in LETTER_METHOD and x.capitalize() not in METHOD_LETTER for x in ms):
                why.append((ln, f"Method '{r['method']}' is not T, A, I or D (Test, Analysis, Inspection, Demonstration)"))
        elif kind == "verification_plan":
            if not r["test"]:
                why.append((ln, "the Test cell is empty (write 'none' when no test verifies the requirement)"))
            if not r["method"]:
                why.append((ln, "the Method cell is empty"))
        else:
            if r["direction"] and r["direction"].lower() not in ("in", "out", "inout", "input", "output", "internal"):
                why.append((ln, f"Direction '{r['direction']}' is not in, out or inout"))
            if r["width"] and not re.match(r"^[A-Za-z0-9_+\-*/() ]+$", r["width"]):
                why.append((ln, f"Width '{r['width']}' is not a number or a parameter expression"))
        out.append({"line": ln, **r})
    if not out and not why:
        why.append((hl, f"the '{heading}' table has no rows"))
    if why:
        raise DocError(name, why)
    return {"header": header, "rows": out}


def parse_file(path: Path, kind: str) -> dict[str, Any]:
    p = Path(path)
    return parse(p.read_text(errors="replace"), kind, p.name)


def spec_from_requirements(doc: dict[str, Any]) -> dict[str, Any]:
    """A parsed ``REQUIREMENTS.md`` as the ``requirements`` rows of a spec (brief 227's fields): id, text, modal, method."""
    reqs = []
    for r in doc["rows"]:
        L = [x.strip().upper() for x in r["method"].split(",") if x.strip()]
        letters = [x if x in LETTER_METHOD else METHOD_LETTER.get(x.capitalize(), x) for x in L]
        reqs.append({"id": r["id"], "text": r["requirement"], "modal": r["modal"].lower(), "method": LETTER_METHOD[letters[0]]})
    return {"requirements": reqs}


def given_summary(path: Path, kind: str) -> dict[str, Any]:
    """The record of a given document (``build/services/services.json``): its hash, status line, row count, and a note that it is not trusted as requirements
    when it is a design specification."""
    p = Path(path)
    d = parse_file(p, kind)
    out = {"file": p.name, "kind": kind, "sha256": _sha(p), "status_line": d["header"].get("status", "none stated"), "rows": len(d["rows"])}
    if kind == "design_spec":
        out["trust"] = "a document from the user, read as context; never taken as requirements"
    return out


# --------------------------------------------------------------------------------------------------------------------------------------------
# a structured view (the Navigator's: its page builds the elements itself and never sets HTML)
# --------------------------------------------------------------------------------------------------------------------------------------------
def to_blocks(md: str) -> list[dict[str, Any]]:
    """The document as a list of ``{"k": "h", "n": level, "s": str}``, ``{"k": "p", "s": str}``, ``{"k": "ul", "items": [str]}`` and ``{"k": "table", "head": [str], "rows":
    [[str]]}``; comments are dropped. Plain strings only: the page makes DOM elements from them with ``textContent``, so nothing in a document can become markup."""
    out: list[dict[str, Any]] = []
    lines = [ln for ln in md.splitlines() if not ln.startswith("<!--")]
    i = 0
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^(#{1,3})\s+(.*)$", ln)
        if m:
            out.append({"k": "h", "n": len(m.group(1)) + 1, "s": m.group(2).replace("`", "")})
        elif ln.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1]):
            head = [_uncell(c) for c in _split_row(ln)]
            body, j = [], i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                body.append([_uncell(c) for c in _split_row(lines[j])])
                j += 1
            out.append({"k": "table", "head": head, "rows": body})
            i = j
            continue
        elif ln.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(lines[i][2:].replace("`", ""))
                i += 1
            out.append({"k": "ul", "items": items})
            continue
        elif ln.strip():
            out.append({"k": "p", "s": ln.replace("`", "")})
        i += 1
    return out


# --------------------------------------------------------------------------------------------------------------------------------------------
# the command line
# --------------------------------------------------------------------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m agent.graph.gendocs", description="Generate or check the three documents of a design folder (no model call).")
    ap.add_argument("design", type=Path)
    ap.add_argument("--kind", choices=KINDS + ("all",), default="all")
    ap.add_argument("--check", action="store_true", help="run the doc gate on the committed documents; exit 1 on a problem")
    a = ap.parse_args(argv)
    kinds = KINDS if a.kind == "all" else (a.kind,)
    bad = 0
    for k in kinds:
        if a.check:
            why = gate(a.design, k)
            print(f"{FILES[k]}: " + ("ok" if not why else "; ".join(why)))
            bad += bool(why)
        else:
            r = generate(a.design, k)
            print(f"{r['file']}: version {r['version']}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
