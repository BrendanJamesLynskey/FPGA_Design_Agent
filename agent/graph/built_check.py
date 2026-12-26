"""Brief 316 (review 315 F1 and F3): what stage 2 verified is what gets built, and the agent cannot excuse its own findings.

F1. Only the stage 2 gate runs lint, the simulation and the verification gates, but the Designer may write ``rtl/*`` at every stage. A passing
stage 2 gate writes ``build/verified_sources.json`` (a hash of every file those gates read). A later gate (stages 3 to 9, so also the pause for the
board) compares the files now on disk with it; when they differ, the gate first runs stage 2's own checks on the current files (``run._reverify``),
and a failure goes back to stage 2 the way a stage 2 failure does. A board test (``board_test``) is not among them: no stage 2 check runs it, stage 9 judges it. ``build/`` is read-only to every role, so the record is the harness's.

F3. A waiver counts only when a person or the planner wrote it. The roles may not write a file the gates read to excuse a finding
(``AGENT_WAIVER_FILES``) nor add a waiver comment to a source file; what the agent would waive goes to ``waiver_proposals.yaml``, which no gate reads.
Every run record keeps the waivers file in force (``waivers_in_force.yaml``) and its hash, and the proposals.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

#: where the passing stage 2 gate's hash of the verified sources is kept (build/ is read-only to the roles)
RECORD = ("build", "verified_sources.json")
#: the run record's log of re-checks (one JSON row per re-check)
LOG = "reverify_built.jsonl"
#: what the agent proposes to waive: a file no gate reads (a person may copy an entry into lint/waivers.yaml)
PROPOSALS_FILE = "waiver_proposals.yaml"

#: what stage 2's gates read (relative to the design): the RTL, the build list, the tests and model, the verification plan, the lint stubs, the supplied data
_SOURCE_DIRS = ("rtl", "tests", "verif", "lint", "data")
_SOURCE_FILES = ("build.yaml", "model.py", "spec.yaml", "architecture.yaml")
_SOURCE_SUFFIXES = {".sv", ".v", ".vhd", ".vhdl", ".svh", ".vh", ".py", ".yaml", ".yml", ".json", ".txt", ".md", ".sby", ".mem", ".hex", ".csv", ".vlt"}
_SKIP_PARTS = {"__pycache__", "sim_build", ".pytest_cache", "build"}

#: files a role may never write: the flow reads them to excuse a finding. ``lint/*.sv`` stubs are not here (they are RTL, and are hashed as sources).
AGENT_WAIVER_FILES = ("lint/waivers.yaml", "lint/*.vlt", "lint/*.yaml", "lint/*.yml", "waivers.yaml", "verif/waivers.yaml", "verif/justifications.yaml", "approved_waivers.yaml", "build/waiver_baseline.json")
#: a waiver written inside a source file; the count in a file may not rise. Simulation stubs (``*sim_stubs*``) are exempt, as they are from the style rules.
INLINE_WAIVER = re.compile(r"std-waive\s*:|verilator\s+lint_off|cdc-waive", re.I)


def is_waiver_file(rel: str) -> bool:
    rel = rel.strip("/")
    return any(fnmatch.fnmatch(rel, p) for p in AGENT_WAIVER_FILES)


def waiver_refusal(rel: str) -> str | None:
    if is_waiver_file(rel):
        return (f"{rel} is a file the gates read to excuse a finding: a waiver counts only when a person or the planner wrote it, so no role writes it. "
                f"Fix the finding. If you believe a waiver is justified, write the entry (rule, match, reason) to {PROPOSALS_FILE}: no gate reads that file, "
                f"it is kept in the run record, and a person decides")
    return None


def inline_waiver_refusal(rel: str, content: str, old: str | None) -> str | None:
    """A source file may not gain a waiver comment (std-waive, verilator lint_off, cdc-waive)."""
    if not rel.lower().endswith((".v", ".sv", ".svh", ".vh", ".vhd", ".vhdl")) or "sim_stubs" in Path(rel).name:
        return None
    if len(INLINE_WAIVER.findall(content)) > len(INLINE_WAIVER.findall(old or "")):
        return (f"{rel} adds a waiver comment (std-waive, verilator lint_off, cdc-waive): a waiver counts only when a person or the planner wrote it. "
                f"Fix the finding in the code, or write the proposal to {PROPOSALS_FILE} (no gate reads it) for a person to decide")
    return None


# ---- F1 --------------------------------------------------------------------------------------------------------------------------------------
def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def board_test(design: Path, rel: str) -> bool:
    """Brief 420: is ``rel`` a board test (``tests/test_*_hw.py``) that no simulation reads? The simulator runs ``test_*_rtl.py`` only, so such a file is
    stage 9's: ``bringup_ready`` judges it there (complete, scanned, imports) and its writer mends it. One that another Python file of the design names is
    read by a bench, and stays among the verified files."""
    if not fnmatch.fnmatch(rel, "tests/test_*_hw.py") or rel.count("/") != 1:
        return False
    name = re.compile(rf"\b{re.escape(Path(rel).stem)}\b")
    others = [p for p in design.rglob("*.py") if not (_SKIP_PARTS & set(p.relative_to(design).parts)) and p.relative_to(design).as_posix() not in (rel, "hw_checks.py")]
    return not any(name.search(p.read_text(errors="replace")) for p in others)


def digest(design: Path) -> dict[str, Any]:
    """``{"sha256": <over the list>, "files": {relative path: file sha256}}`` of the files stage 2's gates read, by content (a rewrite with the same bytes is no change)."""
    design = Path(design)
    paths: list[Path] = [design / f for f in _SOURCE_FILES if (design / f).is_file()]
    for d in _SOURCE_DIRS:
        if (design / d).is_dir():
            paths += [p for p in (design / d).rglob("*") if p.is_file() and p.suffix.lower() in _SOURCE_SUFFIXES
                      and not (_SKIP_PARTS & set(p.relative_to(design).parts))]
    files = {rel: _sha(p) for p in sorted(set(paths)) if not board_test(design, rel := p.relative_to(design).as_posix())}
    return {"sha256": hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(), "files": files}


def _record_path(design: Path) -> Path:
    return Path(design).joinpath(*RECORD)


def load_record(design: Path) -> dict | None:
    try:
        r = json.loads(_record_path(design).read_text())
        return r if isinstance(r, dict) and "sha256" in r else None
    except (OSError, ValueError):
        return None


def record_pass(design: Path, visit: int | None = None, stage: int = 2) -> dict:
    """A stage 2 gate passed (or a re-check did): these files are what was verified."""
    d = digest(design)
    rec = {**d, "stage": stage, "visit": visit, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    p = _record_path(design)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def changed_since(design: Path, rec: dict | None) -> list[str]:
    """The verified files that differ from the record (added, removed or changed), sorted. A record with no file list gives every current file."""
    cur = digest(design)["files"]
    old = (rec or {}).get("files") or {}
    return sorted(k for k in {*cur, *old} if cur.get(k) != old.get(k) and not board_test(Path(design), k))      # an older record may list a board test


def log_recheck(run_dir: Path, **row: Any) -> None:
    with (Path(run_dir) / LOG).open("a") as f:
        f.write(json.dumps({**row, "time": time.strftime("%Y-%m-%d %H:%M:%S")}) + "\n")


def recheck_summary(run_dir: Path) -> list[dict]:
    p = Path(run_dir) / LOG
    try:
        return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    except (OSError, ValueError):
        return []


# ---- F3 --------------------------------------------------------------------------------------------------------------------------------------
def _keep(src: Path, dst: Path) -> dict | None:
    if not src.is_file():
        return None
    data = src.read_bytes()
    dst.write_bytes(data)
    return {"path": src.name if src.parent.name != "lint" else "lint/" + src.name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "kept_as": dst.name}


def waiver_record(design: Path, run_dir: Path) -> dict[str, Any]:
    """Copy the waivers file in force (``lint/waivers.yaml``) and the agent's proposals into the run record; return their hashes for ``summary.json``.
    The waivers file can only have come from a person or the planner (no role may write it); ``None`` when the design has none."""
    design, run_dir = Path(design), Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    return {"waivers": _keep(design / "lint" / "waivers.yaml", run_dir / "waivers_in_force.yaml"),
            "approved_waivers": _keep(design / "approved_waivers.yaml", run_dir / "approved_waivers_in_force.yaml"),     # brief 320
            "waiver_baseline": _keep(design / "build" / "waiver_baseline.json", run_dir / "waiver_baseline.json"),
            "proposals": _keep(design / PROPOSALS_FILE, run_dir / PROPOSALS_FILE)}
