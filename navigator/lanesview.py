"""Brief 265: the two lanes of a run with concurrent roles, side by side, with their checkpoints and the notes between roles.

Read-only, from ``<design>/build/checkpoints/`` (the bus's own logs: ``<role>.jsonl``, ``lanes.jsonl``, ``refused.jsonl``). The page shows the owner's view, so every checkpoint
is shown as the bus holds it; what each role could see is the wall matrix of ``agent.graph.bus`` (also returned, generated from the read lists). Key names avoid the words
``redact.scrub`` drops (text, message, key ...): a note's words are under ``note``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent.graph import bus as B
from agent.graph import lanes as L
from navigator import docsview as DV
from navigator import redact

#: which lane's column a poster's checkpoints are shown in; the flow and the requirements are the shared row
LANE_OF = {"modeller": "verification", "verifier": "verification", "designer": "design", "flow": "flow", "requirements": "flow", "user": "flow"}
MAX_ROWS = 300


def view(runs_dir: Path, run_id: str, since: float = 0.0) -> dict[str, Any] | None:
    d = DV.design_dir(runs_dir, run_id)
    if d is None:
        return None
    bus = B.Bus(d)
    rows = bus.read_all()
    phases = L.read(d)
    out_rows = []
    for r in [x for x in rows if x["ts"] > since][-MAX_ROWS:]:
        f = dict(r["fields"])
        note = f.pop("text", None) if r["kind"] == "note" else None
        out_rows.append({"id": r["id"], "ts": r["ts"], "at": r.get("date", ""), "by": r["role"], "lane": LANE_OF.get(r["role"], "flow"), "kind": r["kind"], "snapshot": r.get("snapshot", ""),
                         "to": r.get("to", ""), "detail": {k: v for k, v in f.items()}, **({"note": redact.text(str(note))} if note is not None else {})})
    live = [p for p in phases if p.get("phase", "").startswith("stage2")]
    snaps = [r.get("snapshot") for r in rows if r["kind"] == "rtl_snapshot"]
    return {"id": run_id, "enabled": bool(rows or phases), "checkpoints": out_rows, "phases": phases[-20:], "summary": bus.summary() if rows else {},
            "lanes": {"verification": "Verification lane (the Modeller and the Verifier)", "design": "Design lane (the Designer)", "flow": "The flow and the requirements"},
            "current_snapshot": snaps[-1] if snaps else "", "superseded": sorted(bus.superseded()), "overlap_s": sum(p.get("overlap_s", 0) for p in live),
            "matrix": {"kinds": B.matrix(), "readers": list(B.ACTORS)}}
