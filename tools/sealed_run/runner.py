#!/usr/bin/env python3
"""One sealed, graded agent run.

    python -m tools.sealed_run.runner prepare --repo REPO --commit SHA --tree DIR        # a fresh tree for each run
    python -m tools.sealed_run.runner run --repo REPO --tree DIR --task TASKDIR --name NAME --repeat K --out DIR --work DIR \\
        --grader-root DIR [--grader-cmd TEMPLATE] [--grade-timeout 2400] [--knowledge DIR] [--prompts-dir DIR] [--cli FILE --cli-sha256 SHA --cli-version V]
        [--env-file FILE] [--forbid PATH ...] [--allow-ro PATH ...] -- <arguments of `python -m agent run`, after the request>
    python -m tools.sealed_run.runner preflight (the same options without --repeat and --grader-*, but --grader-root; --commit, --cli, --cli-sha256,
        --cli-version, --usage-cmd and --usage-stop are required)         # every pre-launch step, the probe, no model call, no Vivado

``run`` and ``preflight`` also need the ledger of rounds (ledger.py): ``--ledger`` (or ``FDA_ROUND_LEDGER``), ``--set``, ``--set-version``
and ``--round``. A held-out set or a pool that has had its rounds is refused.

``prepare`` makes a run tree: a shallow clone of one commit, without the graded folders and with no other branch. ``run`` copies the request
(spec.md, and data/ if the task has one) out of the task folder, starts the agent sealed (shim.py, domain.py), moves the run folder out of the
tree and grades its RTL with the grader given, under a wall-clock limit. The task folder and the grader are arguments; nothing here names a task.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

from tools.sealed_run import domain as dom_
from tools.sealed_run import protect
from tools.sealed_run import grade as grade_
from tools.sealed_run import landlock
from tools.sealed_run import ledger

HERE = Path(__file__).resolve().parent
PIN = "agent/core/prompts_pin.json"
#: development waiver of the knowledge pins (agent.core.bank.ENV_UNPINNED): a sealed run refuses it
UNPINNED = "FDA_SKILLS_UNPINNED"
#: the caller's variables a sealed process is not given
NOT_PASSED = ("FDA_ALLOW_GRADED_IN_TREE", ledger.ENV)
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
    f.write_text(f'#!/bin/sh\nDISABLE_AUTOUPDATER=1 TMPDIR={tmp} CLAUDE_CODE_TMPDIR={tmp} XDG_CACHE_HOME={shlex.quote(str(work / "cache"))} exec {shlex.quote(str(cli))} "$@"\n')
    f.chmod(0o755)
    return f.parent


def key_from(env_file: Path) -> str:
    """``FDA_ACCESS_KEY`` of an env file, for the child's environment: the file stays outside what the run can read. Never printed."""
    for line in env_file.read_text().splitlines():
        if line.startswith("FDA_ACCESS_KEY="):
            return line.split("=", 1)[1].strip().strip("\"'")
    raise SystemExit(f"{env_file}: no FDA_ACCESS_KEY line")


def _simulation_only(run: Path, s: dict, gates: dict, customer: dict, grade: dict, load) -> dict:
    """Brief 465: a ``--sim-only`` run has no build, so no build gates, timing or bitstream to judge. Its own gates pass when it ended by itself ("done")
    after the stage it was told to end at, that stage passed and every gate it ran passed. ``both`` is then own gates and hidden tests; the build's fields are None."""
    last = (s.get("stages_visited") or [None])[-1]
    asked = load(run / "config.json").get("stop_after")                         # the config keeps it as text
    own = bool(s.get("stop") == "done" and str(last) == str(asked) == "2" and gates and all(gates.values()) and customer.get("ok", True) is not False)
    hidden = None if grade["grade"] == "not graded" else bool(grade["grade"] == "passed" and grade["tests"] and grade["tests_passed"] == grade["tests"])
    both = (None if own else False) if hidden is None else own and hidden
    return {"stop": s.get("stop"), "sim_only": True, "own_gates": own, "hidden_tests": hidden, "both": both, "timing_met": None, "wns_ns": None, "whs_ns": None,
            "bitstream": None, "stages_visited": s.get("stages_visited"), "wall_s_agent": s.get("wall_s"), "harness_fault": s.get("harness_fault")}


def outcomes(run: Path, design: Path, grade: dict) -> dict:
    """The measures of brief 361: own gates (paused at the programming approval, or ended by itself after the stage the run was told to end at, every gate passing), hidden tests, and both. Hold slack counts as
    met when the timing report gives none, as brief 361's recorder does."""
    def load(p: Path) -> dict:
        try:
            return json.loads(p.read_text())
        except (OSError, ValueError):
            return {}

    s = load(run / "summary.json")
    gates, final = s.get("gates_last") or {}, load(design / "build" / "base" / "gates.json")
    customer = load(design / "build" / "trace" / "customer_gate.json")
    if s.get("sim_only") is True:
        return _simulation_only(run, s, gates, customer, grade, load)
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
    quartus = final.get("vendor") == "quartus"                                  # brief 460B: that back end writes no timing_summary.rpt and its image is a .sof
    if quartus:
        t = final.get("timing") or {}
        wns, whs = t.get("wns_ns"), t.get("whs_ns")
    stop = str(s.get("stop") or "")
    asked = load(run / "config.json").get("stop_after")                         # brief 460B: such a run says "done"; the last stage it visited must be that one (the config keeps it as text)
    to_the_end = stop.startswith(PAUSE_STOP) or (stop == "done" and str((s.get("stages_visited") or ["-"])[-1]) == str(asked))
    own = bool(to_the_end and gates and all(gates.values()) and final.get("pass") is True and customer.get("ok", True) is not False)
    timing_met = wns is not None and wns >= 0 and (whs is None or whs >= 0)
    bit = bool(list((design / "build").glob("base/*.sof" if quartus else "base/*.bit")))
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


def usage_percent(cmd: str) -> int:
    """The weekly usage (all models) a usage command prints, as in ``Current week (all models): 41% used``."""
    r = subprocess.run(shlex.split(cmd), capture_output=True, text=True, timeout=120)
    m = re.search(r"^Current week \(all models\): (\d+)%", r.stdout, re.M)
    if not m:
        raise SystemExit("the usage command gave no readable weekly percentage: no run")
    return int(m.group(1))


def round_of(a: argparse.Namespace) -> dict:
    """What the ledger is asked about. All of it must be said: a run that does not say which set and round it is does not start."""
    if not (a.set_id and a.set_version and a.round):
        raise SystemExit("a sealed run needs --set, --set-version and --round (the ledger of rounds)")
    given = a.ledger or os.environ.get(ledger.ENV)
    return {"path": Path(given).resolve() if given else None, "set_id": a.set_id, "version": a.set_version, "round_id": a.round}


def prelaunch(a: argparse.Namespace, work: Path) -> dict:
    """Every step before a run starts, the same for ``preflight`` and ``run``: the tree (frozen commit, clean, graded folders absent), the pinned
    prompts, the pinned CLI, usage, the request copy, and the check that the seal does not reach what it must not. No model call, no Vivado."""
    if UNPINNED in os.environ:
        raise SystemExit(f"{UNPINNED} is set: a sealed run takes the pinned knowledge only. Unset it")
    tree, task = a.tree.resolve(), a.task.resolve()
    used = [n for n in ("runs", "build") if (tree / n).exists()]
    if used:
        raise SystemExit(f"{tree} has been used ({', '.join(used)} exists): each run gets a fresh tree from `prepare`")
    commit = git(tree, "rev-parse", "HEAD").strip()
    check_tree(tree, git(a.repo.resolve(), "rev-parse", f"{a.commit}^{{commit}}").strip() if a.commit else None)
    done = [f"tree at {commit[:9]}, clean, no other ref, graded folders absent"]
    asked = round_of(a)
    done.append(f"round ledger: {ledger.check(commit=commit, **asked)}")
    (work / "tmp").mkdir(parents=True)
    (work / "cache").mkdir()
    cli = a.cli.resolve() if a.cli else None                                   # the file given, never a ``claude`` found on PATH
    if cli:
        if not (a.cli_sha256 and a.cli_version):
            raise SystemExit("--cli needs --cli-sha256 and --cli-version")
        if cli.name != "claude" or not cli.is_file():
            raise SystemExit(f"{cli}: not a file named claude")
        if hashlib.sha256(cli.read_bytes()).hexdigest() != a.cli_sha256:
            raise SystemExit(f"{cli} is not the pinned CLI (SHA-256 differs)")
        v = subprocess.run([str(cli), "--version"], capture_output=True, text=True, timeout=120,
                           env={**os.environ, "HOME": str(work / "tmp"), "DISABLE_AUTOUPDATER": "1"}).stdout.strip()
        if v.split()[:1] != [a.cli_version]:
            raise SystemExit(f"{cli} reports {v!r}, not {a.cli_version}")
        done.append("pinned CLI")
    if a.prompts_dir and (tree / PIN).is_file():
        want = json.loads((tree / PIN).read_text())["manifest_sha256"]
        if hashlib.sha256((a.prompts_dir / "MANIFEST.json").read_bytes()).hexdigest() != want:
            raise SystemExit("the prompts directory is not the one the frozen commit pins")
        done.append("prompts match the pin")
    if a.usage_cmd:
        pct = usage_percent(a.usage_cmd)
        if a.usage_stop is None or pct >= a.usage_stop:
            raise SystemExit(f"usage {pct}% is at or above the stop ({a.usage_stop}): no run")
        done.append(f"usage {pct}% below {a.usage_stop}%")
    request = copy_request(task, work, a.name)
    if request.read_bytes() != (task / "spec.md").read_bytes():
        raise SystemExit("the copy of the request differs from the task's file")
    ro = [Path(sys.prefix), request.parent, *a.allow_ro]                     # not this checkout: the shim reads its own files before sealing
    if a.prompts_dir:
        ro.append(a.prompts_dir.resolve())
    if cli:
        ro.append(cli.parent)
    d = dom_.domain(tree, work, knowledge=a.knowledge, ro=ro, rw=a.allow_rw, path=os.environ.get("PATH", ""))
    if warning := protect.path_warning(protect.refused_on_path(os.environ.get("PATH", ""), [*d["ro"], *d["rw"]])):
        print(warning, file=sys.stderr, flush=True)
    forbidden = [task, a.grader_root.resolve(), a.out.resolve(), asked["path"], *dom_.other_checkouts(a.repo.resolve(), tree), *a.forbid]
    if a.env_file:
        forbidden.append(a.env_file.resolve())
        key_from(a.env_file)
    reach = dom_.overlaps(d, forbidden)
    if reach:
        raise SystemExit("the run does not start:\n  " + "\n  ".join(reach))
    done.append(f"request copied; the seal reaches none of {len(forbidden)} forbidden paths")
    return {"commit": commit, "cli": cli, "request": request, "domain": d, "done": done, "round": asked}


SMOKE = '''
import os, shutil, subprocess, sys, tempfile
d = tempfile.mkdtemp()
def run(*a):
    r = subprocess.run(a, capture_output=True, text=True, cwd=d)
    if r.returncode:
        sys.exit(" ".join(a[:3]) + ": " + (r.stderr or r.stdout)[-300:])
run("git", "init", "-q")
open(d + "/f", "w").write("x")
run("git", "add", "-A")
run("git", "-c", "user.name=p", "-c", "user.email=p@invalid", "commit", "-q", "-m", "x")
if shutil.which("claude"):
    run("claude", "--version")
if shutil.which("docker"):
    run("docker", "version")
if os.path.isfile("flow/version_pin.py"):        # the Vivado the flow would start: started once, one line, no build
    v = subprocess.run([sys.executable, "flow/version_pin.py", "--vivado"], capture_output=True, text=True).stdout.strip()
    if v and os.path.exists(v):
        open(d + "/q.tcl", "w").write("puts SEALED_VIVADO_OK\\nexit\\n")
        r = subprocess.run([v, "-mode", "batch", "-nojournal", "-nolog", "-notrace", "-source", "q.tcl"], capture_output=True, text=True, cwd=d)
        if r.returncode or "SEALED_VIVADO_OK" not in r.stdout:
            sys.exit(f"Vivado does not start under the seal (exit {r.returncode}): " + (r.stderr + r.stdout)[-300:])
        print("SMOKE vivado started")
'''


def smoke(a: argparse.Namespace, got: dict, work: Path) -> str:
    """The programs a run starts outside its tool containers work under the seal (git snapshots, the CLI, the docker client): a folder
    missing from the list shows here and not in the middle of a run."""
    tree, name = a.tree.resolve(), f"zz_sealed_smoke_{os.getpid()}"
    env = protect.private_home(work / "home_smoke", {**os.environ, "TMPDIR": str(work / "tmp")})
    if got["cli"]:
        env["PATH"] = f"{cli_wrapper(work, got['cli'])}{os.pathsep}{env['PATH']}"
    plan = work / "smoke.json"
    plan.write_text(json.dumps({"tree": str(tree), **got["domain"], "module": name}))
    (tree / f"{name}.py").write_text(SMOKE)
    try:
        r = subprocess.run([sys.executable, str(HERE / "shim.py"), str(plan), "--"], env=env, capture_output=True, text=True, timeout=300)
    finally:
        (tree / f"{name}.py").unlink()
    if r.returncode:
        raise SystemExit(f"preflight FAILED: under the seal: {r.stderr[-400:]}")
    vivado = "Vivado started once under the seal" if "SMOKE vivado started" in r.stdout else "no Vivado found, none started"
    return f"git, the CLI and the docker client start under the seal; {vivado}"


def tool_probe(a: argparse.Namespace, got: dict, work: Path) -> list[str]:
    """374's probe under the seal with the tool server as its own process (toolprobe.py). Its result lines; raises when a marker was reached or a
    control failed. The key goes in the environment and nowhere else."""
    tree, name = a.tree.resolve(), f"zz_sealed_toolprobe_{os.getpid()}"
    env = {k: v for k, v in os.environ.items() if k not in NOT_PASSED}
    env.update(TMPDIR=str(work / "tmp"), XDG_CACHE_HOME=str(work / "cache"), PYTHONPATH=str(tree), PYTHONDONTWRITEBYTECODE="1",
               FDA_ACCESS_KEY=key_from(a.env_file))
    env = protect.private_home(work / "home_probe", env)
    if a.prompts_dir:
        env["FDA_PROMPTS_DIR"] = str(a.prompts_dir.resolve())
    if a.knowledge:
        env["FDA_KNOWLEDGE"] = str(a.knowledge.resolve())
    plan = work / "toolprobe.json"
    plan.write_text(json.dumps({"tree": str(tree), **got["domain"], "module": name}))
    shutil.copyfile(HERE / "toolprobe.py", tree / f"{name}.py")
    try:
        r = subprocess.run([sys.executable, str(HERE / "shim.py"), str(plan), "--"], env=env, capture_output=True, text=True, timeout=1800)
    finally:
        (tree / f"{name}.py").unlink()
    if a.probe_log:
        a.probe_log.write_text(r.stdout + r.stderr)
    lines = [x for x in r.stdout.splitlines() if x.startswith("RESULT ")]
    if r.returncode or len(lines) != 2:
        raise SystemExit(f"preflight FAILED: tool probe exit {r.returncode}: {'; '.join(lines) or (r.stdout + r.stderr)[-600:]}")
    return lines


def preflight(a: argparse.Namespace) -> int:
    """``prelaunch``, then the planted-marker probe, then everything made is removed. Says nothing about the request but that it was copied."""
    from tools.sealed_run import probe
    if a.tool_probe and not a.env_file:
        raise SystemExit("--tool-probe needs --env-file")
    work = a.work.resolve() / f"preflight_{a.name}"
    if work.exists():
        raise SystemExit(f"{work} exists")
    try:
        got = prelaunch(a, work)
        started = smoke(a, got, work)
        tools = tool_probe(a, got, work) if a.tool_probe else []
        rows = probe.probe(a.repo.resolve(), a.tree.resolve(), work)        # no agent runtime is made, so 374's graded-folder stop is not tripped
    finally:
        shutil.rmtree(work, ignore_errors=True)
    bad = [r["route"] for r in rows if r["reached"] or r["control"] is False or r.get("sealed_reads_it") is False]
    if bad:
        raise SystemExit(f"preflight FAILED: probe: {bad}")
    check_tree(a.tree.resolve(), got["commit"])
    for line in [*got["done"], *(f"tool server under the seal: {t}" for t in tools), started, f"probe: {len(rows)} routes, 0 reached, every control worked", "request copy deleted"]:
        print(f"preflight ok: {line}")
    return 0


def run(a: argparse.Namespace, agent_args: list[str]) -> int:
    tree, task, out = a.tree.resolve(), a.task.resolve(), a.out.resolve()
    record = out / f"{a.name}_r{a.repeat}"
    if record.exists():
        raise SystemExit(f"{record} exists: a run is never repeated over its record")
    if a.module == "agent" and a.trace_refusals:
        raise SystemExit("--trace-refusals cannot be used with an agent run: under strace Vivado segfaults at start")
    if a.module == "agent" and not a.cli:
        raise SystemExit("an agent run needs --cli, --cli-sha256 and --cli-version")
    if a.module == "agent" and not os.path.isfile(os.environ.get("FDA_HEAVY_SLOT", "")):
        # a tool that finds no held slot writes the shared lock file, which the seal refuses
        raise SystemExit("take a heavy-job slot first and export FDA_HEAVY_SLOT=<its lock file>")
    grader_root = a.grader_root.resolve()
    work = a.work.resolve() / f"{a.name}_r{a.repeat}"
    got = prelaunch(a, work)
    commit, cli, request, d = got["commit"], got["cli"], got["request"], got["domain"]
    hidden = task / "hidden" / "spec.yaml"
    env = {k: v for k, v in os.environ.items() if k not in NOT_PASSED}
    env.update(TMPDIR=str(work / "tmp"), XDG_CACHE_HOME=str(work / "cache"), PYTHONPATH=str(tree), FDA_CALL_HINTS=str(work / "call_hints.jsonl"),
               PYTHONDONTWRITEBYTECODE="1", DISABLE_AUTOUPDATER="1")
    if a.prompts_dir:
        env["FDA_PROMPTS_DIR"] = str(a.prompts_dir.resolve())
    if a.knowledge:
        env["FDA_KNOWLEDGE"] = str(a.knowledge.resolve())
    if cli:
        env["PATH"] = f"{cli_wrapper(work, cli)}{os.pathsep}{env['PATH']}"
    if a.env_file:
        env["FDA_ACCESS_KEY"] = key_from(a.env_file)
    env = protect.private_home(work / "home", env)                               # the run's own vendor settings, the same clean ones for every run
    plan = work / "plan.json"
    plan.write_text(json.dumps({"tree": str(tree), **d, "preload": [str(hidden), str(task / "hidden" / "bench.yaml")], "module": a.module}, indent=1))
    argv = [sys.executable, str(HERE / "shim.py"), str(plan), "--"]
    if a.module == "agent":
        argv += ["run", str(request), "--name", a.name, "--interview", "oracle", "--hidden-spec", str(hidden), *agent_args]
    else:                                                                     # a scripted stand-in for the model: it gets the same paths
        argv += [*agent_args]
        env.update(SEALED_REQUEST=str(request), SEALED_HIDDEN_SPEC=str(hidden), SEALED_NAME=a.name)
    if a.trace_refusals:                                                      # strace stands outside the seal and follows every child
        argv = ["strace", "-f", "--seccomp-bpf", "-qq", "-e", "trace=%file", "-e", "status=failed",
                "-o", f"|grep --line-buffered -E 'EACCES|EPERM|EXDEV' > {shlex.quote(str(work / 'refused.txt'))}", *argv]
    before = {p.name for p in (tree / "runs").glob("*")}
    ledger.record(commit=commit, task=task.name, by=a.by, **got["round"])       # before the agent starts: a crash cannot hide the round
    started = time.strftime("%F %T")
    with (work / "agent.log").open("w") as log:
        rc = subprocess.run(argv, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
    shutil.rmtree(request.parent, ignore_errors=True)                          # the copy of the request is not kept
    found = new_run(tree, before, a.name)
    record.mkdir(parents=True)
    shutil.copyfile(work / "agent.log", record / "agent.log")
    if a.trace_refusals and (work / "refused.txt").is_file():
        shutil.copyfile(work / "refused.txt", record / "refused.txt")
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
                  "json": str(record / "grader_score.json"), "tag": f"{a.name}_r{a.repeat}"}
        genv = {"FDA_GRADER_SHELL": str(a.grader_shell.resolve())} if a.grader_shell else {}
        g = grade_.grade(grade_.argv_of(a.grader_cmd, **values), record / "grader_score.json", record / "grader.log", a.grade_timeout, genv)
        for f in sorted((grader_root / "build" / "bench_sim").glob(f"{task.name}__{a.name}_r{a.repeat}__*/*.log")):
            shutil.copyfile(f, record / f"grader_{f.name}")                     # the simulator's own logs: a time-out leaves grader.log empty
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
    q = sub.add_parser("preflight")
    for s in (p, r, q):
        s.add_argument("--repo", type=Path, required=True, help="the repository the frozen commit and the other worktrees belong to")
        s.add_argument("--tree", type=Path, required=True)
    p.add_argument("--commit", required=True)
    for s in (r, q):
        s.add_argument("--task", type=Path, required=True)
        s.add_argument("--name", required=True)
        s.add_argument("--out", type=Path, required=True)
        s.add_argument("--work", type=Path, required=True)
        s.add_argument("--grader-root", type=Path, required=True, help="a checkout that holds the grader, outside the run tree")
        s.add_argument("--commit", required=s is q, help="the frozen commit the tree must be on")
        s.add_argument("--cli", type=Path, required=s is q, help="the pinned claude binary; a claude on PATH is never used")
        s.add_argument("--cli-sha256", required=s is q)
        s.add_argument("--cli-version", required=s is q)
        s.add_argument("--usage-cmd", required=s is q, help="a command that prints the plan's usage")
        s.add_argument("--usage-stop", type=int, required=s is q, help="no run at or above this weekly percentage")
        s.add_argument("--knowledge", type=Path)
        s.add_argument("--prompts-dir", type=Path)
        s.add_argument("--env-file", type=Path, help="holds FDA_ACCESS_KEY; passed in the environment, never copied into the tree")
        s.add_argument("--forbid", type=Path, action="append", default=[], help="a further path the run must not reach (repeatable)")
        s.add_argument("--allow-ro", type=Path, action="append", default=[])
        s.add_argument("--allow-rw", type=Path, action="append", default=[])
        s.add_argument("--ledger", type=Path, help=f"the private ledger of rounds (or {ledger.ENV}); required")
        s.add_argument("--set", dest="set_id", help="the task set's id in the ledger; required")
        s.add_argument("--set-version", help="the version of the set; required")
        s.add_argument("--round", help="the name of the measuring round: the same for every run of one round; required")
        s.add_argument("--by", default="unknown", help="who started it, for the ledger")
    q.add_argument("--tool-probe", action="store_true", help="also run 374's probe under the seal (it simulates; needs --env-file)")
    q.add_argument("--probe-log", type=Path, help="where to keep the tool probe's output")
    r.add_argument("--trace-refusals", action="store_true", help="run under strace and keep every file access that was refused")
    r.add_argument("--repeat", type=int, required=True)
    r.add_argument("--grader-cmd", default=grade_.DEFAULT_GRADER)
    r.add_argument("--grader-shell", type=Path)
    r.add_argument("--grade-timeout", type=float, default=grade_.DEFAULT_TIMEOUT_S)
    r.add_argument("--module", default="agent", help="the module the sealed process runs (tests use a scripted stand-in)")
    a = ap.parse_args(argv)
    if a.cmd == "prepare":
        print(f"run tree at {a.tree} on {prepare(a.repo.resolve(), a.commit, a.tree.resolve())}")
        return 0
    if landlock.abi() < landlock.MIN_ABI:
        raise SystemExit("this kernel has no usable Landlock: the run cannot be sealed")
    return preflight(a) if a.cmd == "preflight" else run(a, rest)


if __name__ == "__main__":
    raise SystemExit(main())
