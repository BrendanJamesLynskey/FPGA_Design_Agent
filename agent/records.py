"""Brief 280: the record set a results folder keeps for a live run, extracted from the run directory.

``python -m agent records <run-dir> --out <dir> [--file PATH ...] [--files-from FILE]`` writes, into ``<dir>``:

* ``summary.json``, ``resume.json`` (when there is one) and ``role_usage.jsonl``: copied as they are;
* ``tool_audit.jsonl``: one row per tool call of the run's audit log (``<design>/build/audit.jsonl``), reduced to the time, role, stage, tool,
  the path argument, and ``ok`` / ``refused`` (+ the rule). Never the arguments' content or the results: file contents are not copied. With
  ``--file`` / ``--files-from`` only the calls whose path is one of the named files (an exact path, or a bare file name matching the last
  path element) are kept, so a reviewer can recompute "which role read which file" without the run folder;
* ``audit_counts.json``: for each role and file, the calls by tool and outcome, recomputed from the rows above;
* ``records_manifest.json``: the source files with their SHA-256, the filter and the row counts.

Plain Python: no model, no Vivado, no network. Like every command except the few listed in ``agent.newcomer.ungated`` it needs the access key.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any, Iterable

COPIED = ("summary.json", "resume.json", "role_usage.jsonl")


def _norm(p: str) -> str:
    p = str(p or "").replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


def path_matches(path: str, wanted: Iterable[str]) -> bool:
    """True when ``path`` is one of ``wanted``: the same path (leading ``/`` and ``./`` ignored), or ``wanted`` is a bare name equal to the last element."""
    p = _norm(path)
    for w in wanted:
        n = _norm(w)
        if p == n or ("/" not in n and p.rsplit("/", 1)[-1] == n):
            return True
    return False


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def audit_file(run_dir: Path) -> Path | None:
    """The run's tool audit: ``<design>/build/audit.jsonl`` (the design named by summary.json, else the only directory that has one)."""
    try:
        d = json.loads((run_dir / "summary.json").read_text()).get("design")
    except (OSError, ValueError):
        d = None
    if d and (run_dir / d / "build" / "audit.jsonl").is_file():
        return run_dir / d / "build" / "audit.jsonl"
    found = sorted(run_dir.glob("*/build/audit.jsonl"))
    return found[0] if len(found) == 1 else None


def reduce_row(r: dict[str, Any]) -> dict[str, Any] | None:
    """One audit row as the extract keeps it, or None for a row that is not a tool call (an event row)."""
    if "tool" not in r:
        return None
    args = r.get("arguments") if isinstance(r.get("arguments"), dict) else {}
    t = r.get("t")
    out: dict[str, Any] = {
        "t": t, "time_utc": _dt.datetime.fromtimestamp(float(t), _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if isinstance(t, (int, float)) else None,
        "role": r.get("role"), "stage": r.get("stage"), "tool": r.get("tool"), "path": args.get("path"),
        "outcome": "refused" if r.get("refused") else ("ok" if r.get("ok") else "error"),
    }
    if r.get("refused"):
        out["rule"] = r.get("rule")
    return out


def extract(run_dir: Path, out: Path, files: list[str] | None = None) -> dict[str, Any]:
    """Write the record set; returns the manifest. Raises ``FileNotFoundError`` when ``run_dir`` has no summary.json."""
    run_dir, out = Path(run_dir), Path(out)
    if not (run_dir / "summary.json").is_file():
        raise FileNotFoundError(f"{run_dir}: no summary.json (not a run directory)")
    out.mkdir(parents=True, exist_ok=True)
    sources: dict[str, str] = {}
    for n in COPIED:
        if (run_dir / n).is_file():
            shutil.copyfile(run_dir / n, out / n)
            sources[n] = _sha(run_dir / n)
    af = audit_file(run_dir)
    rows: list[dict[str, Any]] = []
    total = 0
    if af is not None:
        sources[str(af.relative_to(run_dir))] = _sha(af)
        for line in af.read_text().splitlines():
            try:
                r = reduce_row(json.loads(line))
            except ValueError:
                continue
            if r is None:
                continue
            total += 1
            if files and not (r["path"] and path_matches(r["path"], files)):
                continue
            rows.append(r)
    (out / "tool_audit.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    counts: dict[str, dict[str, dict[str, int]]] = {}
    for r in rows:
        k = f"{r['tool']}:{r['outcome']}"
        c = counts.setdefault(str(r["role"]), {}).setdefault(_norm(r["path"] or ""), {})
        c[k] = c.get(k, 0) + 1
    (out / "audit_counts.json").write_text(json.dumps(counts, indent=1, sort_keys=True))
    manifest = {"run_dir": run_dir.name, "sources_sha256": sources, "files_filter": sorted(files) if files else None,
                "audit_tool_calls": total, "rows_kept": len(rows), "audit_found": af is not None,
                "note": "tool_audit.jsonl holds time, role, stage, tool, path and outcome only; no file contents and no arguments other than the path"}
    (out / "records_manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


def records_cmd(a) -> int:
    import sys
    files = list(a.file or [])
    if a.files_from:
        files += [x.strip() for x in Path(a.files_from).read_text().splitlines() if x.strip() and not x.startswith("#")]
    try:
        m = extract(a.run_dir, a.out, files or None)
    except FileNotFoundError as e:
        print(f"records: {e}", file=sys.stderr)
        return 2
    print(json.dumps(m, indent=1))
    return 0
