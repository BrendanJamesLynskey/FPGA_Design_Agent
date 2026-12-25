"""``python -m navigator.bitstream <run_dir>/<design>``: after a run that passed DRC closure, write the bitstream (brief 388).

A run started from the page stops after stage 8, because stage 9 is the one with board tools. The stages before it build up to routing only,
so no bitstream exists. This step runs the flow's own build (``flow/run_vivado.sh <design> base``, which resumes from the routed checkpoint)
and records the file's SHA-256. It **never programs a board**: it calls no ``program`` variant and no board tool. The navigator holds the run's
heavy slot while it runs.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = "navigator_bitstream.json"


def _gated(build: Path, started: float) -> list[Path]:
    """The bitstream the gates of THIS call passed. When the run's own build already wrote it, the flow reuses that build (same inputs), so the
    file is older than this call; ``gates.json``, which the call rewrites, is what says it belongs to these sources."""
    g = build / "gates.json"
    try:
        d = json.loads(g.read_text())
        name = d["bitstream"]["file"]
        ok = d["pass"] is True and d["stages"]["bitstream"]["pass"] is True and g.stat().st_mtime >= started - 2
    except (OSError, ValueError, KeyError, TypeError):
        return []
    f = build / str(name)
    return [f] if ok and Path(str(name)).name == name and f.is_file() else []


def record(design: Path, code: int, started: float) -> dict:
    build = design / "build" / "base"
    bits = _gated(build, started) or sorted(p for p in build.glob("*.bit") if p.is_file() and not p.name.endswith(".nofw.bit") and p.stat().st_mtime >= started - 2)
    out = {"ok": code == 0 and bool(bits), "exit_code": code, "seconds": round(time.time() - started), "when": time.strftime("%Y-%m-%d %H:%M:%S"),
           "file": str(bits[0]) if code == 0 and bits else None, "sha256": hashlib.sha256(bits[0].read_bytes()).hexdigest() if code == 0 and bits else None}
    (design.parent / RECORD).write_text(json.dumps(out, indent=1) + "\n")
    return out


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m navigator.bitstream <run folder>/<design>", file=sys.stderr)
        return 2
    design = Path(args[0]).resolve()
    if not (design / "build.yaml").is_file():
        print("no build.yaml: nothing to build", file=sys.stderr)
        return 2
    from agent import access
    access.require_or_exit("python -m navigator.bitstream")
    started = time.time()
    (design.parent / RECORD).write_text(json.dumps({"ok": False, "building": True}) + "\n")
    env = {**os.environ, "FDA_STOP_AFTER": "bitstream", "FDA_VIVADO_MAX": os.environ.get("FDA_VIVADO_MAX", "2")}
    code = subprocess.run([str(ROOT / "flow" / "run_vivado.sh"), str(design), "base"], cwd=ROOT, env=env).returncode
    out = record(design, code, started)
    print(json.dumps(out))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
