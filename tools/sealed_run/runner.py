#!/usr/bin/env python3
"""One sealed, graded agent run.

    python -m tools.sealed_run.runner prepare --repo REPO --commit SHA --tree DIR        # a fresh tree for each run
    python -m tools.sealed_run.runner run --repo REPO --tree DIR --task TASKDIR --name NAME --repeat K --out DIR --work DIR \\
        --grader-root DIR [--grader-cmd TEMPLATE] [--grade-timeout 2400] [--knowledge DIR] [--prompts-dir DIR] [--cli-dir DIR]
        [--env-file FILE] [--forbid PATH ...] [--allow-ro PATH ...] -- <arguments of `python -m agent run`, after the request>

``prepare`` makes a run tree: a shallow clone of one commit, without the graded folders and with no other branch. ``run`` copies the request
(spec.md, and data/ if the task has one) out of the task folder, starts the agent sealed (shim.py, domain.py), moves the run folder out of the
tree and grades its RTL with the grader given, under a wall-clock limit. The task folder and the grader are arguments; nothing here names a task.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

from tools.sealed_run import domain as dom_
from tools.sealed_run import grade as grade_
from tools.sealed_run import landlock

HERE = Path(__file__).resolve().parent
#: folders a run tree does not hold
NOT_IN_TREE = ("benchmark/tasks", "benchmark/pool*", "benchmark/course", "benchmark/v2", "benchmark/drills",
               "benchmark/review", "benchmark/results", "benchmark_private")
PAUSE_STOP = "paused: awaiting the owner's approval to program the board"


def git(where: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, check=True).stdout


def prepare(repo: Path, commit: str, tree: Path) -> str:
    if tree.exists() and any(tree.iterdir()):
        raise SystemExit(f"{tree} exists and is not empty")
    tree.mkdir(parents=True, exist_ok=True)
    full = git(repo, "rev-parse", f"{commit}^{{commit}}").strip()
    git(tree, "init", "-q")
    git(tree, "-c", "protocol.version=2", "fetch", "-q", "--depth", "1", "--no-tags", f"file://{repo.resolve()}", full)
    git(tree, "sparse-checkout", "set", "--no-cone", "/*", *(f"!/{d}/" for d in NOT_IN_TREE))
    git(tree, "checkout", "-q", "--detach", full)
    check_tree(tree, full)
    return full


def check_tree(tree: Path, commit: str | None = None) -> None:
    """The run tree is what ``prepare`` makes: its own .git, no branch or other ref, no graded folder, the commit asked."""
    problems = []
    if not (tree / ".git").is_dir():
        problems.append("its .git is not its own folder (a worktree shares the other branches)")
    else:
        if git(tree, "for-each-ref").strip():
            problems.append("it has a branch or another ref")
        if commit and git(tree, "rev-parse", "HEAD").strip() != commit:
            problems.append("HEAD is not the frozen commit")
        if git(tree, "status", "--porcelain", "--untracked-files=no").strip():
            problems.append("a tracked file was changed")
    problems += [f"{p.relative_to(tree)} exists" for d in NOT_IN_TREE for p in tree.glob(d)]
    if problems:
        raise SystemExit(f"{tree} is not a clean run tree: {'; '.join(problems)}")


def copy_request(task: Path, work: Path, name: str) -> Path:
    """The customer's request and the data files that come with it, and nothing else of the task."""
    dest = work / "request" / name
    dest.mkdir(parents=True)
    shutil.copyfile(task / "spec.md", dest / "spec.md")
    if (task / "data").is_dir():
        shutil.copytree(task / "data", dest / "data")
    return dest / "spec.md"


def cli_wrapper(work: Path, cli: Path) -> Path:
    """A ``claude`` that keeps its temporary files in the run's scratch folder. The agent starts the CLI with an environment of its own, without
    TMPDIR, and /tmp is outside the seal."""
    tmp = shlex.quote(str(work / "tmp"))
    f = work / "bin" / "claude"
    f.parent.mkdir(exist_ok=True)
    f.write_text(f'#!/bin/sh\nTMPDIR={tmp} CLAUDE_CODE_TMPDIR={tmp} XDG_CACHE_HOME={shlex.quote(str(work / "cache"))} exec {shlex.quote(str(cli))} "$@"\n')
    f.chmod(0o755)
    return f.parent


def key_from(env_file: Path) -> str:
    """``FDA_ACCESS_KEY`` of an env file, for the child's environment: the file stays outside what the run can read. Never printed."""
    for line in env_file.read_text().splitlines():
        if line.startswith("FDA_ACCESS_KEY="):
            return line.split("=", 1)[1].strip().strip("\"'")
    raise SystemExit(f"{env_file}: no FDA_ACCESS_KEY line")


def outcomes(run: Path, design: Path, grade: dict) -> dict:
    """The measures of brief 361: own gates (paused at the programming approval, every gate passing), hidden tests, and both."""
    def load(p: Path) -> dict:
        try:
            return json.loads(p.read_text())
        except (OSError, ValueError):
            return {}

    s = load(run / "summary.json")
    gates, final = s.get("gates_last") or {}, load(design / "build" / "base" / "gates.json")
    customer = load(design / "build" / "trace" / "customer_gate.json")
    timing = design / "build" / "base" / "timing_summary.rpt"
    wns, whs = None, None
    if timing.is_file():
        rows = timing.read_text(errors="replace").splitlines()
        for i, line in enumerate(rows):
            if "WNS(ns)" in line:
                v = rows[i + 2].split() if i + 2 < len(rows) else []
                if len(v) > 4:
                    wns, whs = float(v[0]), float(v[4])
                break
    stop = str(s.get("stop") or "")
    own = bool(stop.startswith(PAUSE_STOP) and gates and all(gates.values()) and final.get("pass") is True and customer.get("ok", True) is not False)
    timing_met = wns is not None and wns >= 0 and (whs is None or whs >= 0)
    bit = bool(list((design / "build").glob("base/*.bit")))
    hidden = None if grade["grade"] == "not graded" else bool(grade["grade"] == "passed" and grade["tests"] and grade["tests_passed"] == grade["tests"])
    if hidden is None:
        both = None if own else False
    else:
        both = bool(own and hidden and timing_met and bit)
    return {"stop": s.get("stop"), "own_gates": own, "hidden_tests": hidden, "both": both, "timing_met": timing_met, "wns_ns": wns, "whs_ns": whs,
            "bitstream": bit, "stages_visited": s.get("stages_visited"), "wall_s_agent": s.get("wall_s"), "harness_fault": s.get("harness_fault")}


def new_run(tree: Path, before: set[str], name: str) -> Path | None:
    got = [p for p in sorted((tree / "runs").glob("*")) if p.name not in before and (p / name).is_dir()]
    return got[-1] if got else None


def run(a: argparse.Namespace, agent_args: list[str]) -> int:
    tree, task, out = a.tree.resolve(), a.task.resolve(), a.out.resolve()
    record = out / f"{a.name}_r{a.repeat}"
    if record.exists():
        raise SystemExit(f"{record} exists: a run is never repeated over its record")
    used = [n for n in ("runs", "build") if (tree / n).exists()]
    if used:
        raise SystemExit(f"{tree} has been used ({', '.join(used)} exists): each run gets a fresh tree from `prepare`")
    commit = git(tree, "rev-parse", "HEAD").strip()
    check_tree(tree)
    grader_root = a.grader_root.resolve()
    work = a.work.resolve() / f"{a.name}_r{a.repeat}"
    (work / "tmp").mkdir(parents=True)
    (work / "cache").mkdir()
    request = copy_request(task, work, a.name)
    hidden = task / "hidden" / "spec.yaml"
    env = {k: v for k, v in os.environ.items() if k != "FDA_ALLOW_GRADED_IN_TREE"}
    env.update(TMPDIR=str(work / "tmp"), XDG_CACHE_HOME=str(work / "cache"), PYTHONPATH=str(tree), FDA_CALL_HINTS=str(work / "call_hints.jsonl"),
               PYTHONDONTWRITEBYTECODE="1")
    ro = [Path(sys.prefix), request.parent, *a.allow_ro]                     # not this checkout: the shim reads its own files before sealing
    if a.prompts_dir:
        env["FDA_PROMPTS_DIR"] = str(a.prompts_dir.resolve())
        ro.append(a.prompts_dir.resolve())
    if a.knowledge:
        env["FDA_KNOWLEDGE"] = str(a.knowledge.resolve())
    cli = (a.cli_dir.resolve() / "claude") if a.cli_dir else (Path(shutil.which("claude")).resolve() if shutil.which("claude") else None)
    if cli:
        env["PATH"] = f"{cli_wrapper(work, cli)}{os.pathsep}{env['PATH']}"
        ro.append(cli.parent)
    d = dom_.domain(tree, work, knowledge=a.knowledge, ro=ro, rw=a.allow_rw)
    forbidden = [task, grader_root, out, *dom_.other_checkouts(a.repo.resolve(), tree), *a.forbid]
    if a.env_file:
        forbidden.append(a.env_file.resolve())
    reach = dom_.overlaps(d, forbidden)
    if reach:
        raise SystemExit("the run does not start:\n  " + "\n  ".join(reach))
    if a.env_file:
        env["FDA_ACCESS_KEY"] = key_from(a.env_file)
    plan = work / "plan.json"
    plan.write_text(json.dumps({"tree": str(tree), **d, "preload": [str(hidden), str(task / "hidden" / "bench.yaml")], "module": a.module}, indent=1))
    argv = [sys.executable, str(HERE / "shim.py"), str(plan), "--"]
    if a.module == "agent":
        argv += ["run", str(request), "--name", a.name, "--interview", "oracle", "--hidden-spec", str(hidden), *agent_args]
    else:                                                                     # a scripted stand-in for the model: it gets the same paths
        argv += [*agent_args]
        env.update(SEALED_REQUEST=str(request), SEALED_HIDDEN_SPEC=str(hidden), SEALED_NAME=a.name)
    before = {p.name for p in (tree / "runs").glob("*")}
    started = time.strftime("%F %T")
    with (work / "agent.log").open("w") as log:
        rc = subprocess.run(argv, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
    found = new_run(tree, before, a.name)
    record.mkdir(parents=True)
    shutil.copyfile(work / "agent.log", record / "agent.log")
    rec = {"name": a.name, "repeat": a.repeat, "agent_commit": commit, "started": started, "ended": time.strftime("%F %T"), "agent_exit": rc}
    if found is None:
        rec.update(run_id=None, own_gates=None, hidden_tests=None, both=None, not_run=f"no run folder (exit {rc}); see agent.log")
        (record / "run_record.json").write_text(json.dumps(rec, indent=1) + "\n")
        return 1
    kept = record / "run"
    shutil.move(str(found), kept)                                              # out of the tree: a later run cannot read it
    for extra in sorted((tree / "runs").iterdir()):
        shutil.move(str(extra), record / f"other_{extra.name}")
    design = kept / a.name
    if (design / "rtl").is_dir():
        values = {"python": sys.executable, "grader_root": str(grader_root), "task": str(task), "rtl": str(design / "rtl"),
                  "json": str(record / "grader_score.json")}
        genv = {"FDA_GRADER_SHELL": str(a.grader_shell.resolve())} if a.grader_shell else {}
        g = grade_.grade(grade_.argv_of(a.grader_cmd, **values), record / "grader_score.json", record / "grader.log", a.grade_timeout, genv)
    else:
        g = {"grade": "failed", "tests": 0, "tests_passed": 0, "timed_out": False, "design_fault": "the run wrote no rtl/"}
    rec.update(run_id=found.name, grader=g, **outcomes(kept, design, g))
    (record / "run_record.json").write_text(json.dumps(rec, indent=1) + "\n")
    print(f"recorded {record.name}: agent exit {rc}, grade {g['grade']}{' (time-out)' if g.get('timed_out') else ''}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    rest: list[str] = []
    if "--" in argv:
        argv, rest = argv[:argv.index("--")], argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    r = sub.add_parser("run")
    for s in (p, r):
        s.add_argument("--repo", type=Path, required=True, help="the repository the frozen commit and the other worktrees belong to")
        s.add_argument("--tree", type=Path, required=True)
    p.add_argument("--commit", required=True)
    r.add_argument("--task", type=Path, required=True)
    r.add_argument("--name", required=True)
    r.add_argument("--repeat", type=int, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--grader-root", type=Path, required=True, help="a checkout that holds the grader, outside the run tree")
    r.add_argument("--grader-cmd", default=grade_.DEFAULT_GRADER)
    r.add_argument("--grader-shell", type=Path)
    r.add_argument("--grade-timeout", type=float, default=grade_.DEFAULT_TIMEOUT_S)
    r.add_argument("--knowledge", type=Path)
    r.add_argument("--prompts-dir", type=Path)
    r.add_argument("--cli-dir", type=Path)
    r.add_argument("--env-file", type=Path, help="holds FDA_ACCESS_KEY; passed in the environment, never copied into the tree")
    r.add_argument("--forbid", type=Path, action="append", default=[], help="a further path the run must not reach (repeatable)")
    r.add_argument("--allow-ro", type=Path, action="append", default=[])
    r.add_argument("--allow-rw", type=Path, action="append", default=[])
    r.add_argument("--module", default="agent", help="the module the sealed process runs (tests use a scripted stand-in)")
    a = ap.parse_args(argv)
    if a.cmd == "prepare":
        print(f"run tree at {a.tree} on {prepare(a.repo.resolve(), a.commit, a.tree.resolve())}")
        return 0
    if landlock.abi() < landlock.MIN_ABI:
        raise SystemExit("this kernel has no usable Landlock: the run cannot be sealed")
    return run(a, rest)


if __name__ == "__main__":
    raise SystemExit(main())
