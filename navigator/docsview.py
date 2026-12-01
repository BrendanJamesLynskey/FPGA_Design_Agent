"""Brief 267: the three generated documents of a run (requirements, verification plan, design specification), their status, a structured view, and the approve action.

Reading: ``listing`` (status of each, and its gate's problems) and ``view`` (the document as plain-string blocks the page turns into elements). Writing: ``approve`` records the user's approval of the version on
screen (``agent.graph.gendocs.approve``, which only the Navigator calls) and nothing else is written. Approving the requirements document is the freeze; approving the
verification plan is advisory (a run can continue without it, and its summary says the plan was unapproved).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from agent.graph import gendocs
from navigator import progress as PG
from navigator import redact

NAME_MAX = 60


class DocViewError(ValueError):
    """The request was refused before anything was written; the message is the reason."""


def design_dir(runs_dir: Path, run_id: str) -> Path | None:
    """The design folder inside a run (``runs/<id>/<design name>/``), found from config.json, else the one folder that holds a spec or documents."""
    if not isinstance(run_id, str) or not PG.RUN_ID.match(run_id):
        return None
    rd = Path(runs_dir) / run_id
    cfg = PG._json(rd / "config.json") or {}
    name = cfg.get("name") if isinstance(cfg.get("name"), str) else None
    cands = [rd / name] if name and PG.RUN_ID.match(name) else []
    cands += sorted(p for p in rd.glob("*") if p.is_dir() and ((p / "spec.md").is_file() or (p / "spec.yaml").is_file() or (p / "docs").is_dir()))
    for c in cands:
        if c.is_dir() and not c.is_symlink():
            return c
    return None


def listing(runs_dir: Path, run_id: str) -> dict[str, Any] | None:
    d = design_dir(runs_dir, run_id)
    if d is None:
        return None
    docs = []
    for k in gendocs.KINDS:
        s = gendocs.doc_status(d, k)
        s["problems"] = [redact.text(str(x))[:300] for x in s.get("problems", [])]
        s["what_approval_means"] = ("approving this is the freeze of the requirements" if k == "requirements" else
                                    "advisory: the run can continue unapproved; its summary says the plan was unapproved" if k == "verification_plan" else
                                    "records that you read this version of the design specification")
        docs.append(s)
    return {"id": run_id, "documents": docs, "summary": gendocs.summary_block(d)}


def view(runs_dir: Path, run_id: str, kind: str) -> dict[str, Any] | None:
    d = design_dir(runs_dir, run_id)
    if d is None or kind not in gendocs.KINDS:
        return None
    p = d / gendocs.FILES[kind]
    if not p.is_file():
        return {"kind": kind, "exists": False, "blocks": [], "status": "not generated yet"}
    st = gendocs.doc_status(d, kind)
    return {"kind": kind, "exists": True, "blocks": gendocs.to_blocks(p.read_text()), "status": st["status"], "version": st["version"], "approved": st["approved"],
            "problems": [redact.text(str(x))[:300] for x in st["problems"]]}


def approve(runs_dir: Path, run_id: str, kind: str, name: Any, version: Any) -> dict[str, Any]:
    """The user's approval of ``version`` of the document. The version must be the one on disk (the page sends the version it showed), the name is the person's, and the
    document must pass its gate."""
    d = design_dir(runs_dir, run_id)
    if d is None:
        raise DocViewError("no design folder in that run")
    if kind not in gendocs.KINDS:
        raise DocViewError("pick one of the three documents")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > NAME_MAX or re.search(r"[\x00-\x1f]", name):
        raise DocViewError(f"type your name (up to {NAME_MAX} characters)")
    cur = gendocs.current_version(d, kind)
    if cur is None:
        raise DocViewError("that document has not been generated yet")
    if version != cur:
        raise DocViewError("the document changed since the page showed it; reload and read the new version before approving")
    try:
        rec = gendocs.approve(d, kind, name.strip(), via="navigator")
    except (ValueError, PermissionError) as e:
        raise DocViewError(str(e)) from e
    return {"ok": True, "approved": {k: rec[k] for k in ("by", "date", "version")}, "kind": kind,
            "frozen": kind == "requirements"}
