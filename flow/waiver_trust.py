"""Brief 320 (review 315 F3, continued from brief 316): a waiver counts only when a person, the planner or the user's package wrote it.

Brief 316 stopped the roles writing the files that excuse a finding (``lint/waivers.yaml``, ``verif/waivers.yaml`` and the like). Three waiver lists
live inside files the Designer or the Verifier still write, and the gates honoured them:

* ``cdc_waivers`` in ``architecture.yaml`` (the CDC structure gate),
* ``crossings`` in ``architecture.yaml`` (brief 323: the declared crossing types that set the skew and latency bounds of the CDC margin check; a type the agent adds
  can loosen a bound),
* ``depth`` in each ``*.rigour.yaml`` sidecar (brief 323: the written argument that a bounded depth is enough; one the agent writes is a self-waiver of depth),
* ``waivers`` in ``verif/testplan.yaml`` (functional bins and cover properties left out of the V3 coverage figure),
* ``waive`` in each FSM of ``verif/fsm.yaml`` (states and transitions left out of FSM coverage).

The rule: an agent run takes a **baseline** of the three lists before the first role speaks (:func:`snapshot`, called by the run, written to
``build/waiver_baseline.json``, which no role can write). An entry is **trusted** when it is in the baseline (it came with the design, the user's package or a
person's edit before the run) or in ``approved_waivers.yaml`` (the owner's file, which no role can write). Any other entry is **ignored** by the gate and
reported by it as an agent-written waiver; what the agent would waive goes to ``waiver_proposals.yaml`` (brief 316), which no gate reads.

With no baseline (a person running the flow by hand, the CI tests, every design before this brief) every entry is trusted, as before: the rule binds the
agent's runs, and does not rewrite the history of designs a person wrote. A fresh run in a design directory that an earlier agent run already changed takes
its baseline from what is there: waivers an earlier run wrote are then trusted by the later one. Review ``waivers_in_force`` in the run record when a design
has been through more than one agent run.

**translate_off (brief 323: superseded).** xvlog compiles the lines inside a region (measured), so ``standards_check.drop_translate_off`` now hides nothing and the
baseline count below no longer changes a result; it is kept for the record. Earlier text: ``// synthesis translate_off`` ... ``translate_on`` hides the lines between from the standards and portability scans. In an agent run the
baseline also records, per ``rtl/*`` file present at the start, how many such pragmas it holds (:func:`translate_off_hidden`). A region hides lines only
when the file was there at the start and has no more pragmas than it had; in a file the agent wrote (or added a pragma to) the lines inside are scanned
and any finding is reported. Files outside the design's own ``rtl/`` (vendor, shell and the user's ``data/`` files) are never scanned by those rules
and are unaffected; ``*sim_stubs*`` files are exempt, as they are from the style rules. Lint itself (Verilator, Icarus, xvlog) is not changed: how each
treats the pragma is a tool question this brief could not measure (no Verilator on the workstation), recorded in the report.

``approved_waivers.yaml``::

    cdc_waivers: [{cell: <regex>, reason: <text>}, ...]
    testplan_waivers: {functional_bins: [{item: ..., reason: ...}], cover_properties: [...]}
    fsm_waive: [{item: ..., reason: ...}, ...]
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

BASELINE = ("build", "waiver_baseline.json")
APPROVED = "approved_waivers.yaml"
KINDS = ("cdc_waivers", "testplan_waivers", "fsm_waive", "crossings", "rigour_depth")


def _key(entry: Any) -> str:
    return json.dumps(entry, sort_keys=True, default=str)


_PRAGMA = re.compile(r"//\s*(?:synopsys|synthesis|pragma)\s+translate_off", re.I)


def _rtl_pragmas(design: Path) -> dict[str, int]:
    """``{rtl file (design-relative): number of translate_off pragmas}`` for the design's own rtl directory."""
    out: dict[str, int] = {}
    rtl = design / "rtl"
    if rtl.is_dir():
        for p in sorted(rtl.rglob("*")):
            if p.is_file() and p.suffix.lower() in (".sv", ".v", ".svh", ".vh", ".vhd", ".vhdl"):
                out[p.relative_to(design).as_posix()] = len(_PRAGMA.findall(p.read_text(errors="replace")))
    return out


def _yaml(p: Path) -> Any:
    try:
        return yaml.safe_load(p.read_text()) if p.is_file() else None
    except (yaml.YAMLError, OSError):
        return None


def _current(design: Path) -> dict[str, list[str]]:
    """The entries now in the three agent-writable files, as canonical strings per kind."""
    arch = _yaml(design / "architecture.yaml")
    plan = _yaml(design / "verif" / "testplan.yaml")
    fsm = _yaml(design / "verif" / "fsm.yaml")
    cdc = [_key(w) for w in (arch.get("cdc_waivers") or [])] if isinstance(arch, dict) else []
    tp: list[str] = []
    if isinstance(plan, dict) and isinstance(plan.get("waivers"), dict):
        tp = [_key([cat, w]) for cat, ws in plan["waivers"].items() for w in (ws or [])]
    fw: list[str] = []
    if isinstance(fsm, dict):
        fw = [_key(w) for f in (fsm.get("fsms") or []) if isinstance(f, dict) for w in (f.get("waive") or [])]
    xs = [_key(c) for c in (arch.get("crossings") or [])] if isinstance(arch, dict) else []
    return {"cdc_waivers": cdc, "testplan_waivers": tp, "fsm_waive": fw, "crossings": xs, "rigour_depth": _rigour_depth(design)}


def _rigour_depth(design: Path) -> list[str]:
    """Brief 323: every ``depth`` entry of every ``*.rigour.yaml`` sidecar under the design, as ``[sidecar path, task, entry]`` (a written argument that a bmc depth is enough)."""
    out: list[str] = []
    for p in sorted(Path(design).rglob("*.rigour.yaml")):
        d = _yaml(p)
        dep = d.get("depth") if isinstance(d, dict) else None
        for t, e in (dep.items() if isinstance(dep, dict) else []):
            out.append(_key([p.relative_to(design).as_posix(), t, e]))
    return out


def snapshot(design: Path) -> dict[str, Any]:
    """Write the baseline unless one exists (a resumed run keeps its first). Returns the baseline."""
    design = Path(design)
    p = design.joinpath(*BASELINE)
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        pass
    rec = {"schema": 2, "entries": _current(design), "rtl_pragmas": _rtl_pragmas(design)}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec, indent=1, sort_keys=True))
    return rec


def _baseline(design: Path) -> dict[str, Any] | None:
    try:
        rec = json.loads(Path(design).joinpath(*BASELINE).read_text())
        return rec if isinstance(rec, dict) and isinstance(rec.get("entries"), dict) else None
    except (OSError, ValueError):
        return None


def _approved(design: Path) -> dict[str, list[str]]:
    d = _yaml(Path(design) / APPROVED)
    d = d if isinstance(d, dict) else {}
    tp = d.get("testplan_waivers")
    return {"cdc_waivers": [_key(w) for w in (d.get("cdc_waivers") or [])],
            "testplan_waivers": [_key([cat, w]) for cat, ws in (tp.items() if isinstance(tp, dict) else []) for w in (ws or [])],
            "fsm_waive": [_key(w) for w in (d.get("fsm_waive") or [])],
            "crossings": [_key(w) for w in (d.get("crossings") or [])]}


def trusted(design: Path, kind: str, entry: Any, category: str | None = None) -> bool:
    """True when the entry may excuse a finding: no baseline (not an agent run), or the entry is in the baseline or the owner's approved file."""
    base = _baseline(design)
    if base is None:
        return True
    if kind not in base["entries"]:
        return True                                     # a baseline taken before the kind was tracked (brief 323): its history is not rewritten
    k = _key([category, entry]) if kind == "testplan_waivers" else _key(entry)
    return k in (base["entries"].get(kind) or []) or k in _approved(design).get(kind, [])


def filter_list(design: Path, kind: str, entries: list[Any]) -> tuple[list[Any], list[Any]]:
    """``(trusted entries, ignored entries)`` of a flat list (``cdc_waivers``, ``fsm_waive``)."""
    ok, bad = [], []
    for w in entries:
        (ok if trusted(design, kind, w) else bad).append(w)
    return ok, bad


def design_of(path: Path | str) -> Path | None:
    """The agent run's design directory above ``path`` (the one that holds ``build/waiver_baseline.json``), or None when there is none (not an agent run)."""
    for d in Path(path).resolve().parents:
        if d.joinpath(*BASELINE).is_file():
            return d
    return None


def filter_rigour_depth(sidecar: Path, depth: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Brief 323: the ``depth`` mapping of a ``*.rigour.yaml`` with the entries the agent wrote after the baseline removed (a claim that a bounded depth is enough is a
    self-waiver of verification depth), and the ignored ones as ``{task, entry}``. With no baseline every entry counts."""
    sidecar = Path(sidecar).resolve()
    design = design_of(sidecar)
    if design is None:
        return dict(depth or {}), []
    ok: dict[str, Any] = {}
    bad: list[dict[str, Any]] = []
    rel_ = sidecar.relative_to(design).as_posix()
    for t, e in (depth or {}).items():
        base = _baseline(design)
        k = _key([rel_, t, e])
        if base is None or "rigour_depth" not in base["entries"] or k in base["entries"]["rigour_depth"]:
            ok[t] = e
        else:
            bad.append({"task": t, "entry": e})
    return ok, bad


def filter_plan(design: Path, waivers: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The testplan's ``waivers`` mapping (category -> entries), with the entries no person approved removed, and the ignored ones as ``{category, entry}``."""
    out: dict[str, Any] = {}
    ignored: list[dict[str, Any]] = []
    for cat, ws in (waivers or {}).items():
        keep = []
        for w in ws or []:
            if trusted(design, "testplan_waivers", w, cat):
                keep.append(w)
            else:
                ignored.append({"category": cat, "entry": w})
        out[cat] = keep
    return out, ignored


def translate_off_hidden(design: Path, path: Path | str, text: str | None = None) -> bool:
    """May a ``translate_off`` region in this file hide lines from the standards and portability scans? True with no baseline (not an agent run), for a
    ``*sim_stubs*`` file, and for a file that was in ``rtl/`` when the run started and holds no more pragmas than it did then."""
    design = Path(design).resolve()
    base = _baseline(design)
    if base is None or "sim_stubs" in Path(path).name:
        return True
    try:
        rel = Path(path).resolve().relative_to(design).as_posix()
    except ValueError:
        return True                                     # not the design's own file (vendor, shell, data): other rules, other owners
    start = (base.get("rtl_pragmas") or {}).get(rel)
    if start is None:
        return False
    try:
        now = len(_PRAGMA.findall(text if text is not None else (design / rel).read_text(errors="replace")))
    except OSError:
        return False
    return now <= start


def drop_translate_off_for(path: Path | str, raw: str, drop) -> str:
    """``drop(raw)`` (the scan's own ``drop_translate_off``) when the file's pragmas may hide lines, else ``raw`` unchanged. The design is found by walking up from the
    file to the directory that holds ``build/waiver_baseline.json``; with none (not an agent run) the pragmas hide lines as before."""
    p = Path(path)
    p = (p if p.is_absolute() else Path(__file__).resolve().parents[1] / p).resolve()      # the portable scan gives repo-relative names
    for d in p.parents:
        if d.joinpath(*BASELINE).is_file():
            return drop(raw) if translate_off_hidden(d, p, raw) else raw
    return drop(raw)
