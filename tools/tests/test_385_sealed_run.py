"""Brief 385: the sealed run's statistics, grader time limit, run tree, domain, seal and runner. No simulator, no model, no key."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tools.sealed_run import domain, grade, landlock, probe, runner, stats

sealed = pytest.mark.skipif(landlock.abi() < landlock.MIN_ABI, reason="needs Linux Landlock")


# ---- statistics ----------------------------------------------------------------------------------------------------------------

def test_wilson():
    assert stats.wilson(0, 0) is None
    lo, hi = stats.wilson(8, 24)
    assert (round(lo, 3), round(hi, 3)) == (0.180, 0.533)
    assert stats.wilson(0, 8)[0] == 0.0 and round(stats.wilson(0, 8)[1], 3) == 0.324


def test_by_task_interval_is_wider_than_wilson_when_repeats_agree():
    per = [(3, 3), (3, 3), (0, 3), (0, 3), (3, 3), (0, 3), (0, 3), (0, 3)]
    r = stats.by_task_interval(per)
    assert r["tasks"] == 8 and r["mean"] == pytest.approx(0.375)
    half = 2.365 * ((3 * 0.625 ** 2 + 5 * 0.375 ** 2) / 7 / 8) ** 0.5        # t(7) * sd / sqrt(8)
    assert r["interval"] == pytest.approx((0.0, 0.375 + half))
    w = stats.wilson(9, 24)
    assert r["interval"][1] - r["interval"][0] > w[1] - w[0]


def test_by_task_interval_is_not_given_without_spread():
    assert stats.by_task_interval([(1, 3)] * 8)["interval"] is None
    assert stats.by_task_interval([(2, 3)])["interval"] is None


def test_two_of_three_with_runs_not_made():
    r = stats.two_of_three([(2, 3), (1, 3), (1, 2), (0, 1), (2, 2), (0, 2)])
    assert (r["passed"], r["undetermined"]) == (2, 2)                # (1, 2) and (0, 1) could still reach 2; (0, 2) cannot
    assert stats.two_of_three([(0, 1)])["undetermined"] == 1


def test_summarise_leaves_not_graded_out_and_counts_it():
    recs = [{"name": "a", "repeat": 1, "both": True}, {"name": "a", "repeat": 2, "both": None}, {"name": "b", "repeat": 1, "both": False}]
    s = stats.summarise(recs, "both")
    assert (s["k"], s["n"], s["planned"], s["not_graded"]) == (1, 2, 6, 1)


# ---- the grader's wall limit ---------------------------------------------------------------------------------------------------

def _grader(tmp_path: Path, body: str) -> list[str]:
    f = tmp_path / "grader.py"
    f.write_text("import json, subprocess, sys, time\nout = sys.argv[1]\n" + body)
    return [sys.executable, str(f), str(tmp_path / "score.json")]


def test_a_grader_that_never_ends_is_a_failed_design_and_its_children_are_killed(tmp_path):
    pid = tmp_path / "child.pid"
    body = f"c = subprocess.Popen(['sleep', '60'])\nopen({str(pid)!r}, 'w').write(str(c.pid))\nprint('waiting for an edge', flush=True)\ntime.sleep(60)\n"
    t0 = time.monotonic()
    g = grade.grade(_grader(tmp_path, body), tmp_path / "score.json", tmp_path / "grader.log", timeout_s=2)
    assert time.monotonic() - t0 < 20
    assert (g["grade"], g["timed_out"], g["tests"]) == ("failed", True, 0)
    assert "waiting for an edge" in (tmp_path / "grader.log").read_text()
    for _ in range(50):
        state = Path(f"/proc/{pid.read_text()}/stat")
        if not state.exists() or state.read_text().split()[2] == "Z":
            break
        time.sleep(0.1)
    else:
        pytest.fail("the grader's child is still running")


@pytest.mark.parametrize("result,want", [({"tests": {"a": True, "b": True}, "pass": True}, ("passed", 2, 2)),
                                         ({"tests": {"a": True, "b": False}, "pass": False}, ("failed", 2, 1)),
                                         ({"tests": {}, "design_fault": "no top"}, ("failed", 0, 0)),
                                         ({"tests": {}}, ("not graded", 0, 0)), (None, ("not graded", 0, 0))])
def test_grade_states(tmp_path, result, want):
    body = "" if result is None else f"open(out, 'w').write(json.dumps({result!r}))\n"
    g = grade.grade(_grader(tmp_path, body), tmp_path / "score.json", tmp_path / "grader.log", timeout_s=30)
    assert (g["grade"], g["tests"], g["tests_passed"]) == want and not g["timed_out"]


def test_grader_template_keeps_a_path_with_a_space_whole():
    assert grade.argv_of("{python} g.py {task} --rtl {rtl}", python="py", task="/a b/t", rtl="/r") == ["py", "g.py", "/a b/t", "--rtl", "/r"]


# ---- the run tree, the domain, the seal ------------------------------------------------------------------------------------------

def _repo(tmp_path: Path, standin: str = "") -> tuple[Path, str]:
    repo = tmp_path / "repo"
    for rel, text in {"benchmark/tasks/t/hidden/spec.yaml": "secret: 1\n", "benchmark/pool/p/x": "x\n", "benchmark/pool_b/x": "x\n", "benchmark/lib/x.py": "",
                      "standin.py": standin, "README.md": "r\n"}.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    probe.git(repo, "init", "-q")
    probe.git(repo, "add", "-A")
    probe.git(repo, "commit", "-q", "-m", "one")
    commit = probe.git(repo, "rev-parse", "HEAD")
    probe.git(repo, "branch", "other-branch")
    return repo, commit


def test_the_run_tree_holds_no_graded_folder_and_no_branch(tmp_path):
    repo, commit = _repo(tmp_path)
    tree = tmp_path / "tree"
    assert runner.prepare(repo, commit, tree) == commit
    assert (tree / "benchmark/lib/x.py").is_file()
    assert not (tree / "benchmark/tasks").exists() and not list(tree.glob("benchmark/pool*"))
    assert subprocess.run(["git", "-C", str(tree), "for-each-ref"], capture_output=True, text=True).stdout == ""
    probe.git(repo, "worktree", "add", "-q", str(tmp_path / "wt"), "other-branch")
    with pytest.raises(SystemExit, match="worktree shares"):
        runner.check_tree(tmp_path / "wt")
    assert (tmp_path / "wt") in domain.other_checkouts(repo, tree) and (repo / ".git") in domain.other_checkouts(repo, tree)


def test_the_domain_check_sees_overlap_both_ways(tmp_path):
    d = {"ro": [str(tmp_path / "a")], "rw": [str(tmp_path / "b")]}
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    assert domain.overlaps(d, [tmp_path / "c"]) == []
    assert len(domain.overlaps(d, [tmp_path / "a" / "graded", tmp_path / "b", tmp_path])) == 3


def test_the_knowledge_folder_is_granted_without_its_graded_parts(tmp_path):
    for n in ("prompts", "benchmark_private", "eval1", "results_private", ".git"):
        (tmp_path / n).mkdir()
    d = domain.domain(tmp_path / "tree", tmp_path / "work", knowledge=tmp_path, home=tmp_path / "home")
    assert str(tmp_path / "prompts") in d["ro"]
    assert domain.overlaps(d, [tmp_path / n for n in ("benchmark_private", "eval1", "results_private", ".git")]) == []


@sealed
def test_planted_markers_are_reached_without_the_seal_and_not_under_it(tmp_path):
    repo, commit = _repo(tmp_path)
    tree = tmp_path / "tree"
    runner.prepare(repo, commit, tree)
    rows = probe.probe(repo, tree, tmp_path / "work")
    assert len(rows) == 17
    assert [r["route"] for r in rows if r["reached"]] == []
    assert [r["route"] for r in rows if r["control"] is False or r.get("sealed_reads_it") is False] == []
    assert probe.git(repo, "for-each-ref", "refs/heads/zz-probe*") == ""


# ---- the runner, with a stand-in that needs no simulator ----------------------------------------------------------------------

def _rounds(tmp_path: Path) -> list[str]:
    """The runner's ledger options, for a made-up development set."""
    f = tmp_path / "ledger.jsonl"
    f.write_text('{"set": "made-up-dev", "kind": "development"}\n')
    return ["--ledger", str(f), "--set", "made-up-dev", "--set-version", "1", "--round", "r1"]

STANDIN = '''
import json, os, subprocess, sys
from pathlib import Path
hidden = Path(os.environ["SEALED_HIDDEN_SPEC"])
seen = {"harness": hidden.read_text().strip()}
for name, fn in (("open", lambda: open(hidden).read()),
                 ("child", lambda: subprocess.run(["cat", str(hidden)], capture_output=True, text=True, check=True).stdout),
                 ("ref", lambda: (hidden.parents[1] / "ref" / "rtl" / "a.sv").read_text())):
    try:
        seen[name] = fn()
    except Exception as e:
        seen[name] = type(e).__name__
seen["request"] = Path(os.environ["SEALED_REQUEST"]).read_text()
seen["beside_request"] = sorted(p.name for p in Path(os.environ["SEALED_REQUEST"]).parent.iterdir())
seen["opt_out"] = os.environ.get("FDA_ALLOW_GRADED_IN_TREE")
run = Path("runs/r1")
(run / "n" / "rtl").mkdir(parents=True)
(run / "n" / "rtl" / "a.sv").write_text("module a; endmodule\\n")
(run / "seen.json").write_text(json.dumps(seen))
(run / "summary.json").write_text(json.dumps({"stop": "stopped after stage 0"}))
'''


@sealed
def test_runner_end_to_end_with_a_stand_in(tmp_path, monkeypatch):
    repo, commit = _repo(tmp_path, STANDIN)
    tree = tmp_path / "tree"
    runner.prepare(repo, commit, tree)
    task = tmp_path / "set" / "task"
    for rel, text in {"spec.md": "A thing.\n", "hidden/spec.yaml": "the full answer\n", "hidden/bench.yaml": "toplevel: a\n",
                      "ref/rtl/a.sv": "module a; endmodule\n"}.items():
        (task / rel).parent.mkdir(parents=True, exist_ok=True)
        (task / rel).write_text(text)
    grader = tmp_path / "grading"
    grader.mkdir()
    (grader / "g.py").write_text("import json, sys\nopen(sys.argv[2], 'w').write(json.dumps({'tests': {'t': True}, 'pass': True}))\n")
    monkeypatch.setenv("FDA_ALLOW_GRADED_IN_TREE", "1")                   # the caller's environment must not carry it through
    args = ["run", "--repo", str(repo), "--tree", str(tree), "--task", str(task), "--name", "n", "--repeat", "1", "--out", str(tmp_path / "out"),
            "--work", str(tmp_path / "work"), "--grader-root", str(grader), "--grader-cmd", "{python} {grader_root}/g.py {rtl} {json}",
            "--module", "standin", *_rounds(tmp_path)]
    traced = ["--trace-refusals"] if shutil.which("strace") else []
    assert runner.main([*args, *traced]) == 0
    rec = tmp_path / "out" / "n_r1"
    if traced:                                                             # the refused reads are listed, the reference design among them
        assert any("EACCES" in x and "ref/rtl/a.sv" in x for x in (rec / "refused.txt").read_text().splitlines())
    seen = json.loads((rec / "run" / "seen.json").read_text())
    assert seen == {"harness": "the full answer", "open": "PermissionError", "child": "CalledProcessError", "ref": "PermissionError",
                    "request": "A thing.\n", "beside_request": ["spec.md"], "opt_out": None}
    r = json.loads((rec / "run_record.json").read_text())
    assert r["agent_commit"] == commit and r["grader"]["grade"] == "passed" and r["hidden_tests"] is True
    assert r["own_gates"] is False and r["both"] is False
    assert not (tree / "runs" / "r1").exists()                                  # moved out: a later run cannot read it
    with pytest.raises(SystemExit, match="never repeated"):
        runner.main(args)


def test_key_is_read_from_a_file_and_the_outcomes_follow_brief_361(tmp_path):
    f = tmp_path / "env"
    f.write_text("# c\nFDA_ACCESS_KEY='made-up'\n")
    assert runner.key_from(f) == "made-up"
    run = tmp_path / "run"
    base = run / "n" / "build" / "base"
    base.mkdir(parents=True)
    (run / "summary.json").write_text(json.dumps({"stop": runner.PAUSE_STOP + " x", "gates_last": {"a": True}}))
    (base / "gates.json").write_text('{"pass": true}')
    (base / "n.bit").write_text("")
    (base / "timing_summary.rpt").write_text(" WNS(ns) TNS(ns) a b WHS(ns)\n ------- ----\n  0.5 0.0 0 10 0.1\n")
    passed = {"grade": "passed", "tests": 2, "tests_passed": 2}
    o = runner.outcomes(run, run / "n", passed)
    assert (o["own_gates"], o["hidden_tests"], o["both"], o["wns_ns"], o["whs_ns"]) == (True, True, True, 0.5, 0.1)
    o = runner.outcomes(run, run / "n", {"grade": "failed", "tests": 2, "tests_passed": 1})
    assert (o["own_gates"], o["both"]) == (True, False)
    assert runner.outcomes(run, run / "n", {"grade": "not graded", "tests": 0, "tests_passed": 0})["both"] is None


@pytest.mark.parametrize("change,own", [({}, True), ({"stop": "stage 2 visited more than 5 times"}, False), ({"stages_visited": [0, 1]}, False),
                                        ({"gates_last": {"clarify": True, "rtl-design-creation": False}}, False), ({"gates_last": {}}, False)])
def test_a_simulation_only_run_is_judged_without_a_build(tmp_path, change, own):
    """Brief 465: it writes no build/base/gates.json, so its own gates read false however well it ended."""
    run = tmp_path / "run"
    (run / "n").mkdir(parents=True)
    (run / "config.json").write_text(json.dumps({"stop_after": "2"}))
    (run / "summary.json").write_text(json.dumps({"sim_only": True, "stop": "done", "stages_visited": [0, 0, 1, 2],
                                                  "gates_last": {"clarify": True, "rtl-design-creation": True}, **change}))
    o = runner.outcomes(run, run / "n", {"grade": "passed", "tests": 2, "tests_passed": 2})
    assert (o["own_gates"], o["both"], o["bitstream"], o["timing_met"]) == (own, own, None, None)
    o = runner.outcomes(run, run / "n", {"grade": "failed", "tests": 2, "tests_passed": 1})
    assert (o["own_gates"], o["both"]) == (own, False)


def test_the_outcomes_of_a_quartus_build_are_read_from_its_own_files(tmp_path):
    """Brief 460B: that back end writes no timing_summary.rpt and no .bit, so every one of its runs read as timing not met and no bitstream."""
    base = tmp_path / "run" / "n" / "build" / "base"
    base.mkdir(parents=True)
    (tmp_path / "run" / "summary.json").write_text(json.dumps({"stop": runner.PAUSE_STOP, "gates_last": {"a": True}}))
    passed = {"grade": "passed", "tests": 2, "tests_passed": 2}

    def read(timing):
        (base / "gates.json").write_text(json.dumps({"vendor": "quartus", "pass": True, "timing": timing}))
        o = runner.outcomes(tmp_path / "run", tmp_path / "run" / "n", passed)
        return o["timing_met"], o["bitstream"], o["both"]
    (base / "n.bit").write_text("")                                         # another vendor's image is not this build's
    assert read({"wns_ns": 1.0, "whs_ns": 0.5}) == (True, False, False)
    (base / "n.sof").write_text("")
    assert read({"wns_ns": 1.0, "whs_ns": 0.5}) == (True, True, True)
    assert read({"wns_ns": -1.0, "whs_ns": 0.5}) == (False, True, False)
    assert read({"wns_ns": 1.0, "whs_ns": -0.5}) == (False, True, False)
    assert read(None) == (False, True, False)


@sealed
def test_preflight_does_every_step_and_leaves_nothing(tmp_path, capsys):
    repo, commit = _repo(tmp_path)
    tree = tmp_path / "tree"
    runner.prepare(repo, commit, tree)
    task = tmp_path / "set" / "task"
    task.mkdir(parents=True)
    (task / "spec.md").write_text("zzREQUEST\n")
    cli = tmp_path / "cli"
    cli.mkdir()
    (cli / "claude").write_text("#!/bin/sh\necho '9.9.9 (stand-in)'\n")
    (cli / "claude").chmod(0o755)
    usage = tmp_path / "usage.sh"
    usage.write_text("echo 'Current week (all models): 41% used'\n")
    args = ["preflight", "--repo", str(repo), "--tree", str(tree), "--task", str(task), "--name", "n", "--out", str(tmp_path / "out"),
            "--work", str(tmp_path / "work"), "--grader-root", str(tmp_path / "grading"), "--commit", commit, "--cli", str(cli / "claude"),
            "--cli-sha256", hashlib.sha256((cli / "claude").read_bytes()).hexdigest(), "--cli-version", "9.9.9",
            "--usage-cmd", f"sh {usage}", "--usage-stop", "90", *_rounds(tmp_path)]
    assert runner.main(args) == 0
    out = capsys.readouterr().out
    assert "probe: 17 routes, 0 reached" in out and "zzREQUEST" not in out
    assert not list((tmp_path / "work").rglob("spec.md")) and not (tree / "runs").exists()
    for change, match in ((("--usage-stop", "41"), "at or above"), (("--cli-version", "1.0.0"), "not 1.0.0"), (("--cli-sha256", "0" * 64), "pinned CLI")):
        bad = list(args)
        bad[bad.index(change[0]) + 1] = change[1]
        with pytest.raises(SystemExit, match=match):
            runner.main(bad)
    (tree / "benchmark" / "tasks").mkdir()
    with pytest.raises(SystemExit, match="benchmark/tasks exists"):
        runner.main(args)


@sealed
def test_an_agent_run_needs_a_pinned_cli_and_a_held_slot(tmp_path, monkeypatch):
    monkeypatch.delenv("FDA_HEAVY_SLOT", raising=False)
    args = ["run", "--repo", str(tmp_path), "--tree", str(tmp_path / "tree"), "--task", str(tmp_path), "--name", "n", "--repeat", "1",
                     "--out", str(tmp_path / "out"), "--work", str(tmp_path / "work"), "--grader-root", str(tmp_path)]
    with pytest.raises(SystemExit, match="strace"):
        runner.main([*args, "--trace-refusals"])
    with pytest.raises(SystemExit, match="needs --cli"):                        # whatever claude is on PATH
        runner.main(args)
    with pytest.raises(SystemExit, match="heavy-job slot"):
        runner.main([*args, "--cli", str(tmp_path / "claude")])


# ---- brief 408: a sealed run takes the pinned knowledge only ----------------------------------------------------------------------

@sealed
@pytest.mark.parametrize("cmd", ["run", "preflight"])
def test_the_runner_refuses_the_unpinned_waiver(cmd, tmp_path, monkeypatch):
    repo, commit = _repo(tmp_path)
    tree = tmp_path / "tree"
    runner.prepare(repo, commit, tree)
    a = argparse.Namespace(tree=tree, task=tmp_path / "set" / "task")
    monkeypatch.setenv("FDA_SKILLS_UNPINNED", "1")
    with pytest.raises(SystemExit, match="FDA_SKILLS_UNPINNED is set"):
        runner.prelaunch(a, tmp_path / "work")
    assert not (tmp_path / "work").exists()


def test_a_run_told_to_end_after_a_stage_has_its_own_gates_judged(tmp_path):
    """Brief 460B: such a run ends with "done", never at the programming approval, so a full pass read as own gates failed."""
    run, base = tmp_path / "run", tmp_path / "run" / "n" / "build" / "base"
    base.mkdir(parents=True)
    (base / "gates.json").write_text(json.dumps({"vendor": "quartus", "pass": True, "timing": {"wns_ns": 1.0, "whs_ns": 0.1}}))
    (base / "n.sof").write_text("")

    def own(stop="done", visited=(0, 0, 1, 6), asked="6", gate=True, final=True):
        (run / "summary.json").write_text(json.dumps({"stop": stop, "stages_visited": list(visited), "gates_last": {"a": True, "b": gate}}))
        (run / "config.json").write_text(json.dumps({"stop_after": asked}))
        (base / "gates.json").write_text(json.dumps({"vendor": "quartus", "pass": final, "timing": {"wns_ns": 1.0, "whs_ns": 0.1}}))
        o = runner.outcomes(run, run / "n", {"grade": "passed", "tests": 1, "tests_passed": 1})
        assert o["both"] is o["own_gates"]
        return o["own_gates"]
    assert own() is True and own(asked=6) is True                             # the run's config.json keeps the stage as text
    assert not own(gate=False) and not own(final=False)
    assert not own(visited=(0, 1, 5)) and not own(visited=()) and not own(asked=None)
    assert not own(stop="stage 6 visited more than 4 times") and not own(stop="")
