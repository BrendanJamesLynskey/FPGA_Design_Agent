"""Change a finished design from the page (brief 477): which runs can be taken up again, what the agent would do with a request, and what a change run changed.

The start is the agent's own ``python -m agent resume <design> "<change>"`` and the plan is that command's ``--dry-run`` report put in plain words, so the page
holds no rule of its own about where a change enters. The browser sends a run's id, looked up in the list built here, and never a path.
"""

from __future__ import annotations

import difflib
import fnmatch
import json
import re
from pathlib import Path
from typing import Any

from navigator import constraints_diff as CD
from navigator import progress as PG
from navigator import redact
from navigator import sources as S

MIN_CHARS, MAX_CHARS = 8, 1000
LAST_STAGE = 8                                       # a run from the page stops before the board (runctl.NAV_STOP_AFTER)
#: the stages in plain words, in the graph's order
STAGE_NAMES = ("Requirements", "Architecture", "Design and tests", "Constraints", "Synthesis", "Place and route", "Timing", "Power", "Design-rule checks", "Board test")
KIND_PLAIN = {"spec": "what the design must do", "arch": "the architecture", "retarget": "the board or device", "latency": "the latency", "area": "the size",
              "language": "the RTL language", "mapping": "which FPGA resources are used", "rtl": "the RTL or its tests", "constraints": "the constraints",
              "fmax": "the clock speed", "power": "the power", "timing": "timing closure", "board": "the board test", "docs": "the documents"}
#: written by the flow for a reader, not part of the design
NOT_DESIGN = ("docs/*", "BUILD_NOTE.md", "REQUIREMENTS_REPORT.md", "lab_steps.yaml", "BRINGUP.md")
GROUPS = (("RTL", ("rtl/*",)), ("model and tests", ("model.py", "tests/*", "verif/*")), ("constraints", ("*.xdc", "*.sdc")),
          ("requirements and architecture", ("spec.md", "spec.yaml", "architecture.yaml", "ARCHITECTURE.md")))
MAX_DIFF_LINES = 120


def _json(p: Path) -> dict[str, Any]:
    try:
        d = json.loads(p.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


# -- the list ----------------------------------------------------------------------------------------------------------------------
def design_dir(runs_dir: Path, rid: str) -> Path | None:
    name = _json(Path(runs_dir) / rid / "config.json").get("name")
    d = Path(runs_dir) / rid / name if isinstance(name, str) and PG.RUN_ID.match(name) else None
    return d if d and d.is_dir() and not d.is_symlink() else None


def cannot_change(runs_dir: Path, rid: str, boards: list[str]) -> str | None:
    """Why this run's design cannot be changed from the page, or None. What the agent needs is the agent's own rule (``pickup``)."""
    rd, d = Path(runs_dir) / rid, design_dir(runs_dir, rid)
    if not (rd / "summary.json").is_file():
        return "it has no end record: it is still running, or it was stopped"
    if d is None:
        return "it has no design folder"
    if not (d / "handover.yaml").is_file() or not (d / "AGENT.md").is_file():
        return "it ended before there was a design to hand over"
    why = S.cannot_resume(d)
    if why:
        return why
    board = _json(rd / "config.json").get("board")
    return None if board in boards else f"its board ({board}) cannot be built for from this page"


def finished(runs_dir: Path, boards: list[str], limit: int = 200) -> list[dict[str, Any]]:
    """Every run on this PC, newest first, each with the reason when its design cannot be changed."""
    out = []
    for rid in PG.run_ids(runs_dir, limit):
        cfg = _json(Path(runs_dir) / rid / "config.json")
        if not isinstance(cfg.get("name"), str):
            continue
        s = _json(Path(runs_dir) / rid / "summary.json")
        out.append({"id": rid, "name": cfg["name"][:80], "board": str(cfg.get("board") or "")[:40], "built": (s.get("gates_last") or {}).get("drc-closure") is True,
                    "cannot": cannot_change(runs_dir, rid, boards)})
    return out


def stage_choices() -> list[dict[str, Any]]:
    return [{"value": i, "label": n} for i, n in enumerate(STAGE_NAMES[:LAST_STAGE + 1])]


# -- the request and the command ----------------------------------------------------------------------------------------------------
def words(v: Any) -> str:
    """The request as one line of text; ValueError with the reason."""
    if not isinstance(v, str):
        raise ValueError("say in words what to change")
    t = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", v).split())
    if len(t) < MIN_CHARS:
        raise ValueError("say in words what to change")
    if len(t) > MAX_CHARS or t.startswith("-"):
        raise ValueError(f"the change is at most {MAX_CHARS} characters and cannot start with '-'")
    return t


def start_stage(v: Any) -> int | None:
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= LAST_STAGE:
        raise ValueError("pick where to start from the list")
    return v


def command(root: Path, design: Path, change: str, stage: int | None) -> list[str]:
    """``resume <design> "<change>" [--from-stage N]``: the plan and the start are both built from this one list."""
    d, r = design.resolve(), Path(root).resolve()
    return ["resume", (d.relative_to(r) if d.is_relative_to(r) else d).as_posix(), change, *(["--from-stage", str(stage)] if stage is not None else [])]


# -- the plan, in plain words --------------------------------------------------------------------------------------------------------
def _plain(why: str, where: str = "") -> str:
    m = re.match(r"change request is a (\w+) change(?: \(matched: (.*)\))?$", why)
    if m:
        found = [w for w in (m.group(2) or "").split(", ") if w and not w.startswith(("(", "--"))]
        verb = ", and to add or change something that may reach the RTL" if "a change verb" in why or "more than constraints" in why else ""
        return f"your words ask for a change to {KIND_PLAIN.get(m.group(1), m.group(1))}" + (f" (seen in: {', '.join(found)})" if found else "") + verb
    m = re.match(r"file changed since the handover: (.*)$", why)
    if m:
        return "this file is not as the earlier run left it: " + m.group(1).removeprefix(where + "/")
    m = re.match(r"stale record: (.*)$", why)
    if m:
        return "a result of the earlier run no longer fits the files: " + m.group(1)
    if why.startswith("build ID of today's sources"):
        return "the build must be made again: its identity differs from the one recorded"
    m = re.match(r"continuation: stage (\S+) is (\S+) in the handover$", why)
    if m:
        from agent.graph.document import STAGE_NAMES as KEYS
        return f"the earlier run did not pass this stage: {STAGE_NAMES[KEYS.index(m.group(1))] if m.group(1) in KEYS else m.group(1)}"
    return "you chose this stage" if why.startswith("--from-stage given") else why


def _plain_note(note: str, where: str = "") -> str:
    m = re.match(r"--from-stage \d+ is later than the rule's stage (\d+): skipped reasons: (.*)$", note, re.S)
    if m:
        n = int(m.group(1))
        skipped = re.split(r"; (?=change request|file changed|stale record|continuation|build ID|the recorded)", m.group(2))
        return (f"You start later than the agent would: it would start at {STAGE_NAMES[n] if n < len(STAGE_NAMES) else n}. What you skip is not checked again: "
                + "; ".join(_plain(x, where) for x in skipped) + ".")
    m = re.match(r"knowledge-bank pin (\S+) -> (\S+)", note)
    return f"The agent's library of advice has changed since the earlier run ({m.group(1)} to {m.group(2)}); its advice may differ." if m else note


def plan(code: int, out: str, err: str) -> dict[str, Any]:
    """The ``--dry-run`` report as the page shows it: {ok, stage, enters, why, again, kept, notes} or {ok: False, refused | asks}."""
    try:
        d = json.loads(out)
    except ValueError:
        d = None
    if not isinstance(d, dict):
        return {"ok": False, "refused": redact.brief(re.sub(r"^resume: ", "", err.strip()), 400) or f"the agent gave no plan (exit status {code})"}
    if d.get("errors"):
        return {"ok": False, "refused": "the earlier run's records do not hold together: " + redact.text("; ".join(map(str, d["errors"])))[:600]}
    if isinstance(d.get("question"), str):
        return {"ok": False, "asks": "The agent cannot tell what kind of change this is. Name the thing to change (for example a behaviour, the RTL, a pin, the constraints "
                                     "or the clock speed), or choose where to start."}
    e = d.get("entry")
    if code != 0 or not isinstance(e, dict) or not isinstance(e.get("stage"), int):
        return {"ok": False, "refused": redact.text(str(d.get("resume") or f"the agent gave no plan (exit status {code})"))[:400]}
    n = e["stage"]
    if n > LAST_STAGE:
        return {"ok": False, "refused": "nothing would run again before the board test, and a run from this page stops before the board"}
    where = str(d.get("design") or "")
    rs = [r for r in e.get("reasons") or [] if isinstance(r, dict) and isinstance(r.get("stage"), int)]
    say = lambda rows: list(dict.fromkeys(redact.text(_plain(str(r.get("why")), where))[:300] for r in rows))          # noqa: E731
    return {"ok": True, "stage": n, "enters": STAGE_NAMES[n], "why": say([r for r in rs if r["stage"] == n])[:12],
            "later": say([r for r in rs if n < r["stage"] <= LAST_STAGE])[:12], "again": list(STAGE_NAMES[n:LAST_STAGE + 1]), "kept": list(STAGE_NAMES[:n]),
            "notes": [redact.text(_plain_note(str(x), where))[:900] for x in e.get("notes") or []]
            + (["New points in the requirements are settled with the agent's own proposal and listed on the Result page; it does not stop to ask."] if n == 0 else [])
            + (["Only the clock constraint and the build are looked at again. Parts of the design that count clocks to measure time (a baud rate, a blink, a debounce) are not "
                "worked out again: if there are any, start at Design and tests."] if e.get("kind") == "fmax" and n > 2 else [])}


def first_interview(run_dir: Path, summary: dict[str, Any] | None) -> dict[str, Any] | None:
    """The summary of the run that settled the requirements: this one, or, when a change was made to an earlier design and asked nothing, that design's run
    (and so on back), because only that record says which answers the customer gave."""
    from flow import handover as H
    s, rd = summary, run_dir
    for _ in range(10):
        if ((s or {}).get("questions") or {}).get("questions"):
            return s
        src = _json(rd / "resume.json").get("design")
        if not isinstance(src, str):
            break
        rd = (H.ROOT / src).parent
        s = _json(rd / "summary.json")
    return summary


# -- what a change run changed -------------------------------------------------------------------------------------------------------
def _files(d: Path, skip: tuple[str, ...]) -> dict[str, Path]:
    out = {}
    for p in sorted(d.rglob("*")):
        r = p.relative_to(d).as_posix()
        if p.is_file() and not p.is_symlink() and not any(fnmatch.fnmatch(r, x) for x in skip):
            out[r] = p
    return out


def _diff(a: bytes, b: bytes) -> list[str]:
    try:
        x, y = a.decode().splitlines(), b.decode().splitlines()
    except UnicodeDecodeError:
        return ["(not a text file)"]
    rows = list(difflib.unified_diff(x, y, lineterm="", n=1))[2:]
    return [redact.text(ln)[:300] for ln in rows[:MAX_DIFF_LINES]] + ([f"({len(rows) - MAX_DIFF_LINES} more lines)"] if len(rows) > MAX_DIFF_LINES else [])


def changed(run_dir: Path, design: Path | None) -> dict[str, Any] | None:
    """For a run that began as a change of an earlier design: what was asked, where it entered, and each design file compared, byte for byte, with the
    earlier design (whose own folder path is rewritten in the copy, as the agent does). None for any other run."""
    from agent.graph.pickup import COPY_SKIP, moved
    from flow import handover as H
    rec = _json(run_dir / "resume.json")
    e = rec.get("entry")
    if not isinstance(rec.get("design"), str) or not isinstance(e, dict) or design is None:
        return None
    n = e.get("stage")
    out: dict[str, Any] = {"before": rec["design"], "asked": redact.text(str(rec.get("change") or ""))[:MAX_CHARS],
                           "entered": STAGE_NAMES[n] if isinstance(n, int) and n < len(STAGE_NAMES) else "", "files": [], "groups": [], "constraints": None, "missing": False}
    src = H.ROOT / rec["design"]
    if not src.is_dir():
        return {**out, "missing": True}
    skip = (*COPY_SKIP, *NOT_DESIGN)
    old, new = _files(src, skip), _files(design, skip)
    was = {r: moved(p, H.rel(src.resolve()), H.rel(design.resolve())) for r, p in old.items()}
    for r in sorted({*old, *new}):
        now = new[r].read_bytes() if r in new else b""
        state = "removed" if r not in new else "new" if r not in old else "changed" if now != was[r] else None
        if state:
            out["files"].append({"file": r, "state": state, "lines": _diff(was.get(r, b""), now)})
    diff = {f["file"] for f in out["files"]}
    for g, pats in GROUPS:
        mine = [r for r in {*old, *new} if any(fnmatch.fnmatch(r, x) for x in pats)]
        if mine:
            out["groups"].append({"group": g, "files": len(mine), "changed": sum(r in diff for r in mine)})
    if e.get("kind") == "constraints":                       # brief 481: a change of the constraints only: each command that differs, beside what was asked
        text = lambda b: b.decode(errors="replace")          # noqa: E731
        xdc = lambda r: any(fnmatch.fnmatch(r, x) for x in CD.FILES)                                                       # noqa: E731
        out["constraints"] = CD.compare({r: text(was[r]) for r in old if xdc(r)}, {r: text(p.read_bytes()) for r, p in new.items() if xdc(r)},
                                        str(rec.get("change") or ""), CD.closing_message(run_dir))
    return out
