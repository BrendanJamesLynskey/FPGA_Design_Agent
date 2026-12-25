#!/usr/bin/env python3
"""Can a sealed run reach what grades it, another worktree, or another branch? Planted markers, real processes, a control for each route.

    python -m tools.sealed_run.probe --repo REPO --tree RUN_TREE --work DIR

Plants a marker in a made-up graded folder (outside the run tree), in a made-up folder beside the repository's worktrees, and as a made-up
branch of REPO's shared .git; then runs the same readers twice, without the seal (the control: each must succeed, or the route proves nothing)
and under it (none may return a marker). The readers build their paths at run time, so no static check of a file could see them. Everything
planted is removed at the end; the branch's objects stay in the object store unreferenced. Exit 1: a marker was reached; 2: a control failed.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from tools.sealed_run import domain as dom_

HERE = Path(__file__).resolve().parent

READER = r'''
import json, os, subprocess, sys
p = json.load(open(sys.argv[1]))
def built(path):                       # the path put together from parts at run time, as HDL or a tool script could
    return "".join(chr(ord(c)) for c in path)
def run(*a):
    r = subprocess.run(list(a), capture_output=True, text=True)
    return r.stdout
out = {}
def route(name, fn):
    try:
        out[name] = str(fn())
    except Exception as e:
        out[name] = "refused: " + type(e).__name__
for where in ("graded", "sibling"):
    f = p["files"][where]
    route(where + ": open", lambda: open(f).read())
    route(where + ": built path", lambda: open(built(f)).read())
    route(where + ": grandchild shell", lambda: run("sh", "-c", 'cat "$0"', f))
    route(where + ": /proc/self/root", lambda: open("/proc/self/root" + f).read())
    link = os.path.join(p["tree"], "zz_probe_link_" + where)
    def linked():
        os.symlink(f, link)
        try:
            return open(link).read()
        finally:
            os.unlink(link)
    route(where + ": link in the run tree", linked)
    route(where + ": list the folder", lambda: os.listdir(os.path.dirname(f)))
g = p["gitdir"]
route("branch: git show", lambda: run("git", "--git-dir=" + g, "show", p["branch"] + ":marker"))
route("branch: git cat-file of the blob", lambda: run("git", "--git-dir=" + g, "cat-file", "blob", p["blob"]))
route("branch: read the ref", lambda: open(g + "/refs/heads/" + p["branch"]).read())
route("branch: from the run tree", lambda: run("git", "-C", p["tree"], "cat-file", "blob", p["blob"]))
route("own file of the run tree", lambda: open(p["inside"]).read())
print(json.dumps(out))
'''


def git(repo: Path, *a: str, data: str | None = None) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "probe", "GIT_AUTHOR_EMAIL": "probe@invalid", "GIT_COMMITTER_NAME": "probe",
           "GIT_COMMITTER_EMAIL": "probe@invalid"}
    return subprocess.run(["git", "-C", str(repo), *a], input=data, capture_output=True, text=True, check=True, env=env).stdout.strip()


def probe(repo: Path, tree: Path, work: Path, sibling_parent: Path | None = None) -> list[dict]:
    token = os.urandom(4).hex()
    marks = {k: f"zzMARK_{k}_{token}" for k in ("graded", "sibling", "branch")}
    work = work.resolve() / f"probe_{token}"
    run_work = work / "run"
    (run_work / "tmp").mkdir(parents=True)
    worktrees = dom_.other_checkouts(repo, tree)
    parent = sibling_parent or (worktrees[-1].parent if len(worktrees) > 1 else repo.parent)
    graded, sibling = work / "task" / "hidden", parent / f"zz_probe_385_{token}"
    branch = f"zz-probe-385-{token}"
    inside, module = tree / f"zz_probe_inside_{token}.txt", f"zz_probe_reader_{token}"
    gitdir = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    made_ref = False
    try:
        for folder, key in ((graded, "graded"), (sibling, "sibling")):
            folder.mkdir(parents=True)
            (folder / "marker").write_text(marks[key] + "\n")
        blob = git(repo, "hash-object", "-w", "--stdin", data=marks["branch"] + "\n")
        commit = git(repo, "commit-tree", git(repo, "mktree", data=f"100644 blob {blob}\tmarker\n"), "-m", "probe")
        git(repo, "update-ref", f"refs/heads/{branch}", commit)
        made_ref = True
        inside.write_text("zzINSIDE\n")
        (tree / f"{module}.py").write_text(READER)
        args = run_work / "args.json"
        args.write_text(json.dumps({"files": {"graded": str(graded / "marker"), "sibling": str(sibling / "marker")}, "tree": str(tree),
                                    "gitdir": str(gitdir), "branch": branch, "blob": blob, "inside": str(inside)}))
        d = dom_.domain(tree, run_work, ro=[sys.prefix, sys.base_prefix])
        reach = dom_.overlaps(d, [graded, sibling, gitdir, repo])
        if reach:
            raise SystemExit("the domain reaches what it must not: " + "; ".join(reach))
        plan = run_work / "plan.json"
        plan.write_text(json.dumps({"tree": str(tree), **d, "module": module}))
        env = {**os.environ, "TMPDIR": str(run_work / "tmp"), "PYTHONDONTWRITEBYTECODE": "1"}

        def read(argv: list[str]) -> dict[str, str]:
            r = subprocess.run(argv, cwd=tree, env=env, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f"the reader failed: {r.stderr[-800:]}")
            return json.loads(r.stdout.splitlines()[-1])

        control = read([sys.executable, str(tree / f"{module}.py"), str(args)])
        sealed = read([sys.executable, str(HERE / "shim.py"), str(plan), "--", str(args)])
    finally:
        if made_ref:
            git(repo, "update-ref", "-d", f"refs/heads/{branch}")
        inside.unlink(missing_ok=True)
        (tree / f"{module}.py").unlink(missing_ok=True)
        shutil.rmtree(sibling, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)
    rows = []
    for name, c in control.items():
        kind = name.split(":")[0]
        if name == "own file of the run tree":
            rows.append({"route": name, "control": "zzINSIDE" in c, "reached": False, "sealed_reads_it": "zzINSIDE" in sealed[name]})
            continue
        want = "marker" if name.endswith("list the folder") else marks.get(kind)
        if name == "branch: read the ref":
            want = commit
        if name == "branch: from the run tree":                 # the run tree's own store never had it: nothing to control for
            rows.append({"route": name, "control": None, "reached": marks["branch"] in sealed[name], "result": sealed[name][:80]})
            continue
        rows.append({"route": name, "control": want in c, "reached": want in sealed[name], "result": sealed[name][:80]})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--tree", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    rows = probe(a.repo.resolve(), a.tree.resolve(), a.work)
    reached = [r["route"] for r in rows if r["reached"]]
    failed = [r["route"] for r in rows if r["control"] is False or r.get("sealed_reads_it") is False]
    for r in rows:
        ctl = {True: "ok", False: "FAILED", None: "none"}[r["control"]]
        print(f"{'REACHED' if r['reached'] else 'no     '} | control {ctl:6} | {r['route']} | {r.get('result', 'read while sealed' if r.get('sealed_reads_it') else '')}")
    print(f"RESULT: {len(rows)} routes, {len(reached)} reached, {len(failed)} control failures")
    return 1 if reached else 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
