"""Brief 376: run a command of the agent (normally the whole live ``python -m agent run ...``) with ``claude_standin.py`` in place of ``claude``.

    python tools/rehearsal/rehearse.py --out DIR [--files DIR --ref DIR --records DIR] -- python -m agent run <spec.md> ...

Run it from the root of the tree the agent is to run from; the command is unchanged. ``--out`` (a new folder outside that tree) receives the wrapper, the
log of every scripted call and the command's output. ``--files``, ``--ref`` and ``--records`` hold what the scripted roles write; they default to the
soft-processor console's, beside this file, and may be outside the tree the agent sees (the agent never reads them). No model is called and no token is
needed: the arm is given a dummy one, which only the stand-in receives.

Exit status: 0 when the command reached the programming approval pause and the log holds no harness fault; 1 otherwise. The summary is in
``DIR/verdict.json``.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def wrapper(out: Path, files: Path, ref: Path, records: Path) -> Path:
    """``out/bin/claude``: the stand-in with its configuration (the arm gives its children an empty HOME and few variables, so nothing comes by env)."""
    cfg = {"log": str(out / "calls.jsonl"), "files": str(files), "ref": str(ref), "questions": str(records / "questions.json"),
           "replies": str(records / "oracle_calls.jsonl"), "stage9": str(HERE / "mbv_console" / "stage9")}
    (out / "bin").mkdir(parents=True, exist_ok=True)
    (out / "standin.json").write_text(json.dumps(cfg, indent=1))
    exe = out / "bin" / "claude"
    exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "claude_standin.py"}" --standin-config "{out / "standin.json"}" "$@"\n')
    exe.chmod(0o755)
    return exe


def paused_at_approval(runs: Path, since: float) -> bool:
    """The run record written since ``since`` says the run waits for the owner's approval to program the board (``agent.graph.run.write_paused_record``)."""
    for f in runs.glob("*/summary.json"):
        if f.stat().st_mtime >= since:
            try:
                if (json.loads(f.read_text()).get("paused") or {}).get("kind") == "hardware approval":
                    return True
            except (OSError, ValueError, AttributeError):
                pass
    return False


def verdict(out: Path, returncode: int, paused: bool) -> dict:
    log = out / "calls.jsonl"
    rows = [json.loads(x) for x in log.read_text().splitlines()] if log.is_file() else []
    stages: dict[str, list[str]] = {}
    for r in rows:
        if r.get("kind") == "start":
            stages.setdefault(r["stage"], []).append(r["role"])
    faults = [{k: r.get(k) for k in ("role", "stage", "fault")} for r in rows if r.get("fault")]
    failed = [{k: r.get(k) for k in ("role", "stage", "tool", "arg", "out")} for r in rows
              if r.get("kind") == "call" and not r.get("ok") and not r.get("rule")]
    return {"returncode": returncode, "reached_approval_pause": paused, "calls": sum(r.get("kind") == "call" for r in rows),
            "roles_by_stage": stages, "faults": faults, "tool_errors": failed, "ok": paused and not faults}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--files", type=Path, default=REPO / "results/337b3_first_attempt/scripted/files")
    ap.add_argument("--ref", type=Path, default=REPO / "pilots/337/mbv_console/ref")
    ap.add_argument("--records", type=Path, default=REPO / "results/337b3_first_attempt/run1b")
    cut = argv.index("--")
    a = ap.parse_args(argv[:cut])
    command = argv[cut + 1:]
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    wrapper(out, a.files.resolve(), a.ref.resolve(), a.records.resolve())
    env = {**os.environ, "PATH": f"{out / 'bin'}{os.pathsep}{os.environ['PATH']}", "CLAUDE_CODE_OAUTH_TOKEN": "rehearsal-no-token"}
    env.pop("ANTHROPIC_API_KEY", None)
    since = time.time() - 1
    with (out / "output.log").open("w") as f:
        p = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in p.stdout:
            f.write(line)
            f.flush()
        p.wait()
    v = verdict(out, p.returncode, paused_at_approval(Path("runs"), since))
    (out / "verdict.json").write_text(json.dumps(v, indent=1) + "\n")
    print(json.dumps(v, indent=1))
    return 0 if v["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
