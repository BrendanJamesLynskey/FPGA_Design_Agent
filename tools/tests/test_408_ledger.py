"""Brief 408: the ledger of rounds, and the sealed runner's refusal of a further round. Made-up set names only; no simulator, model or key."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from tools.sealed_run import landlock, ledger, runner
from tools.tests.test_385_sealed_run import _repo

sealed = pytest.mark.skipif(landlock.abi() < landlock.MIN_ABI, reason="needs Linux Landlock")

DECLARED = [{"set": "made-up-graded", "kind": "held-out"}, {"set": "made-up-pool", "kind": "pool"}, {"set": "made-up-dev", "kind": "development"}]


def write(tmp_path: Path, *rows) -> Path:
    f = tmp_path / "ledger.jsonl"
    f.write_text("".join(json.dumps(r) + "\n" for r in (*DECLARED, *rows)))
    return f


def done(name: str, set_id: str = "made-up-graded", version: str = "1", commit: str = "c0") -> dict:
    return {"set": set_id, "version": version, "round": name, "date": "2000-01-01", "commit": commit, "tasks_seen": 1}


def ask(f, set_id="made-up-graded", version="1", round_id="new", commit="c0") -> str:
    return ledger.check(f, set_id, version, round_id, commit)


@pytest.mark.parametrize("set_id", ["made-up-graded", "made-up-pool"])
def test_a_third_round_is_refused_with_the_count(tmp_path, set_id):
    one = write(tmp_path, done("a", set_id))
    assert "has had 1 round(s)" in ask(one, set_id)                                             # twin: the second may start
    two = write(tmp_path, done("a", set_id), done("b", set_id, commit="c1"))
    with pytest.raises(ledger.Refused, match=r"has had 2 round\(s\).*spent"):
        ask(two, set_id)
    assert "one of them" in ask(two, set_id, round_id="b", commit="c1")                         # the second may be finished


def test_rounds_are_counted_across_set_versions_and_a_round_name_is_not_reused_for_another(tmp_path):
    f = write(tmp_path, done("a"), done("b", version="2"))
    with pytest.raises(ledger.Refused, match="spent"):
        ask(f, version="3")
    for changed in ({"version": "3"}, {"commit": "c9"}):
        with pytest.raises(ledger.Refused, match="would be a new round"):
            ask(f, **{"round_id": "a", "version": "1", "commit": "c0", **changed})


def test_a_development_set_is_not_limited(tmp_path):
    f = write(tmp_path, *(done(n, "made-up-dev") for n in "abc"))
    assert "has had 3 round(s)" in ask(f, "made-up-dev")


def test_an_unsettled_count_refuses_a_graded_set(tmp_path):
    f = write(tmp_path, {"set": "made-up-graded", "rounds": "unknown", "note": "x"})
    with pytest.raises(ledger.Refused, match="does not settle"):
        ask(f)
    assert "has had 0" in ask(f, "made-up-pool")


@pytest.mark.parametrize("line", ["not json", "[1]", '{"set": "made-up-graded"}', '{"set": "made-up-graded", "round": ""}',
                                  '{"set": "made-up-graded", "rounds": 1}', '{"set": "made-up-graded", "kind": "heldout"}',
                                  '{"set": "made-up-graded", "kind": "development"}', '{"set": "made-up-gradde", "round": "a"}'])
def test_a_line_that_is_not_understood_refuses_the_whole_file(tmp_path, line):
    f = write(tmp_path)
    ask(f)                                                                                      # twin
    f.write_text(f.read_text() + line + "\n")
    with pytest.raises(ledger.Refused, match="unreadable"):
        ask(f, "made-up-dev")


def test_no_ledger_no_file_an_unreadable_file_and_an_undeclared_set_are_refused(tmp_path):
    with pytest.raises(ledger.Refused, match="no round ledger"):
        ask(None)
    with pytest.raises(ledger.Refused, match="missing or unreadable"):
        ask(tmp_path / "absent.jsonl")
    with pytest.raises(ledger.Refused, match="missing or unreadable"):
        ask(tmp_path)
    f = write(tmp_path)
    f.write_bytes(b"\xff\xfe")
    with pytest.raises(ledger.Refused, match="missing or unreadable"):
        ask(f)
    with pytest.raises(ledger.Refused, match="does not declare"):
        ask(write(tmp_path), "made-up-other")
    if os.geteuid():
        f = write(tmp_path)
        f.chmod(0)
        with pytest.raises(ledger.Refused, match="missing or unreadable"):
            ask(f)


def test_record_adds_one_line_without_the_task_name_and_judges_again(tmp_path):
    f = write(tmp_path, done("a"))
    f.write_text(f.read_text().rstrip("\n"))                                                    # edited by hand, no final newline
    ledger.record(f, "made-up-graded", "1", "b", "c1", "zz_task_name", "tester")
    ledger.record(f, "made-up-graded", "1", "b", "c1", "zz_task_name", "tester")
    ledger.record(f, "made-up-graded", "1", "b", "c1", "zz_other", "tester")
    assert "zz_" not in f.read_text() and "2 task(s) recorded" in ask(f, round_id="b", commit="c1")
    before = f.read_text()
    with pytest.raises(ledger.Refused, match="spent"):                                          # another run took the last round meanwhile
        ledger.record(f, "made-up-graded", "1", "c", "c2", "t", "tester")
    assert f.read_text() == before
    with pytest.raises(ledger.Refused, match="missing"):
        ledger.record(tmp_path / "absent.jsonl", "made-up-graded", "1", "a", "c0", "t", "x")
    assert not (tmp_path / "absent.jsonl").exists()


# ---- the runner ----------------------------------------------------------------------------------------------------------------

def made(tmp_path: Path) -> tuple[list[str], list[str], str]:
    """A run tree, a task and a stand-in CLI: the arguments of ``run`` and of ``preflight`` without the ledger's, and the commit."""
    repo, commit = _repo(tmp_path, "import sys\nsys.exit(3)\n")
    tree = tmp_path / "tree"
    runner.prepare(repo, commit, tree)
    task = tmp_path / "set" / "task"
    task.mkdir(parents=True)
    (task / "spec.md").write_text("A thing.\n")
    cli = tmp_path / "cli" / "claude"
    cli.parent.mkdir()
    cli.write_text("#!/bin/sh\necho '9.9.9 (stand-in)'\n")
    cli.chmod(0o755)
    usage = tmp_path / "usage.sh"
    usage.write_text("echo 'Current week (all models): 41% used'\n")
    common = ["--repo", str(repo), "--tree", str(tree), "--task", str(task), "--name", "n", "--out", str(tmp_path / "out"),
              "--work", str(tmp_path / "work"), "--grader-root", str(tmp_path / "grading"), "--commit", commit]
    run = ["run", *common, "--repeat", "1", "--module", "standin"]
    pre = ["preflight", *common, "--cli", str(cli), "--cli-sha256", hashlib.sha256(cli.read_bytes()).hexdigest(), "--cli-version", "9.9.9",
           "--usage-cmd", f"sh {usage}", "--usage-stop", "90"]
    return run, pre, commit


def asked(f: Path, round_id: str = "new", set_id: str = "made-up-graded") -> list[str]:
    return ["--ledger", str(f), "--set", set_id, "--set-version", "1", "--round", round_id]


@sealed
def test_preflight_refuses_a_third_round_prints_the_count_and_only_reads(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv(ledger.ENV, raising=False)
    _, pre, _ = made(tmp_path)
    f = write(tmp_path, done("a"))
    before = f.read_bytes()
    assert runner.main([*pre, *asked(f)]) == 0
    assert "has had 1 round(s); 'new' is a new one" in capsys.readouterr().out and f.read_bytes() == before
    write(tmp_path, done("a"), done("b"))
    with pytest.raises(SystemExit, match=r"has had 2 round\(s\)"):
        runner.main([*pre, *asked(f)])
    monkeypatch.setenv(ledger.ENV, str(f))                                                      # the path by the variable
    with pytest.raises(SystemExit, match=r"has had 2 round\(s\)"):
        runner.main([*pre, "--set", "made-up-graded", "--set-version", "1", "--round", "new"])


@sealed
@pytest.mark.parametrize("which", ["run", "preflight"])
@pytest.mark.parametrize("fault,match", [("third", "spent"), ("missing", "missing or unreadable"), ("garbled", "unreadable"),
                                         ("none", "no round ledger"), ("unnamed", "needs --set")])
def test_the_runner_does_not_start_without_a_ledger_that_allows_it(tmp_path, monkeypatch, which, fault, match):
    monkeypatch.delenv(ledger.ENV, raising=False)
    run, pre, _ = made(tmp_path)
    f = write(tmp_path, *((done("a"), done("b")) if fault == "third" else ()))
    extra = asked(f)
    if fault == "missing":
        f.unlink()
    elif fault == "garbled":
        f.write_text("{\n")
    elif fault == "none":
        extra = extra[2:]
    elif fault == "unnamed":
        extra = extra[:2]
    with pytest.raises(SystemExit, match=match):
        runner.main([*(run if which == "run" else pre), *extra])
    assert not list((tmp_path / "tree").glob("runs"))


@sealed
def test_the_line_is_in_the_ledger_before_the_agent_starts(tmp_path, monkeypatch):
    run, _, commit = made(tmp_path)
    f = write(tmp_path)
    real, seen = subprocess.run, {}

    def cut(argv, *a, **k):
        if any(str(x).endswith("shim.py") for x in argv):
            seen["rows"] = [json.loads(x) for x in f.read_text().splitlines()][len(DECLARED):]
            seen["env"] = k["env"]
            raise KeyboardInterrupt                                                             # the machine stops here
        return real(argv, *a, **k)
    monkeypatch.setattr(runner.subprocess, "run", cut)
    monkeypatch.setenv(ledger.ENV, str(f))
    with pytest.raises(KeyboardInterrupt):
        runner.main([*run, *asked(f)])
    (row,) = seen["rows"]
    assert (row["set"], row["round"], row["version"], row["commit"], row["by"]) == ("made-up-graded", "new", "1", commit, "unknown")
    assert ledger.ENV not in seen["env"]
    assert "has had 1 round(s)" in ask(f, round_id="next")


@sealed
def test_a_run_whose_agent_fails_still_counts(tmp_path):
    run, _, _ = made(tmp_path)
    f = write(tmp_path)
    assert runner.main([*run, *asked(f)]) == 1                                                  # no run folder
    assert "has had 1 round(s)" in ask(f, round_id="next")


@sealed
def test_a_ledger_where_the_run_could_reach_it_stops_the_run(tmp_path):
    run, _, _ = made(tmp_path)
    inside = tmp_path / "tree" / "ledger.jsonl"
    inside.write_text(write(tmp_path).read_text())
    with pytest.raises(SystemExit, match="does not start"):
        runner.main([*run, *asked(inside)])
