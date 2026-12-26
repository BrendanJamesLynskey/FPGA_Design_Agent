"""Brief 361: round 2's recorder and paired comparison (results/361_rate_round2). The faults of round 1 first: a run that was not graded must not read as a failed
design, a paused run made before brief 355 must count the visit that waits, and a record must name its commit. No simulator, no model."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import TypedDict

import pytest

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "results" / "361_rate_round2"


def load(name):
    spec = importlib.util.spec_from_file_location(f"r361_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rec361, cmp361 = load("record_run"), load("compare")
CLASH = {"built": False, "tests": {}, "pass": False, "error": "build failed: iverilog ... already declared"}      # a score file from before 356: no grade


def outcome(score, primary, timing=True, bit=True):
    g = rec361.grader_record(score, 0, "")
    return g, rec361.bench_outcome({"grader": g, "primary_success": primary, "timing_met": timing, "bitstream_built": bit})


@pytest.mark.parametrize("score", [CLASH, {**CLASH, "grade": "not graded", "reason": "the design compiles alone but not with the grader's files"}])
def test_not_graded_carries_built_and_error_and_is_not_a_failed_design(score):
    g, got = outcome(score, primary=True)
    assert (g["grade"], g["built"], g["tests"]) == ("not graded", False, 0) and "already declared" in g["error"]
    assert got == (None, None)
    assert outcome(score, primary=False)[1] == (None, False)          # "both" needs the own gates, whatever the grader says


def test_grades_that_count():
    fault = {"built": False, "tests": {}, "pass": False, "grade": "failed", "design_fault": "its own RTL does not compile"}
    assert outcome(fault, True)[1] == (False, False)
    ok = {"built": True, "tests": {"a": True, "b": True}, "pass": True, "grade": "passed", "replaced_modules": [{"module": "STARTUPE2"}]}
    g, got = outcome(ok, True)
    assert got == (True, True) and g["replaced_modules"] == ok["replaced_modules"]
    assert outcome(ok, True, bit=False)[1] == (False, False) and outcome(ok, True, timing=False)[1] == (False, False)
    assert outcome({**ok, "tests": {"a": True, "b": False}, "pass": False, "grade": "failed"}, True)[1] == (False, False)
    assert outcome(None, True)[1] == (None, None)                     # the grader wrote nothing


class S(TypedDict, total=False):
    history: list
    stage: int
    fails: list
    stop: str


def checkpoint(run: Path, state: dict):
    """A real checkpoint database holding ``state``, as a run leaves it."""
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph
    run.mkdir(parents=True, exist_ok=True)
    g = StateGraph(S)
    g.add_node("n", lambda s: {})
    g.add_edge(START, "n")
    g.add_edge("n", END)
    con = sqlite3.connect(run / "checkpoints.sqlite", check_same_thread=False)
    g.compile(checkpointer=SqliteSaver(con)).invoke(state, {"configurable": {"thread_id": "t"}})
    con.close()


def waiting_state(fails=None):
    from agent.graph import run as gr
    failed_earlier = {"n": 9, "stage": "configuration-and-debug", "passed": False}
    return {"history": [failed_earlier], "stage": 9, "fails": [gr.HW_AWAITING] if fails is None else fails, "stop": ""}


def paused_summary(**paused):
    return {"stop": "paused: awaiting the owner's approval to program the board (stage 9)", "gates_last": {"constraints": True, "configuration-and-debug": False},
            "paused": {"kind": "hardware approval", **paused}}


def test_pause_counts_the_waiting_visit_of_a_run_from_before_355(tmp_path):
    checkpoint(tmp_path, waiting_state())
    before = (tmp_path / "checkpoints.sqlite").read_bytes()
    gates, source = rec361.gates_at_pause(paused_summary(), tmp_path)
    assert gates == {"constraints": True, "configuration-and-debug": True} and "355" in source
    assert (tmp_path / "checkpoints.sqlite").read_bytes() == before           # the run folder is only read


def test_pause_leaves_everything_else_alone(tmp_path):
    checkpoint(tmp_path / "other", waiting_state(fails=["something else"]))
    assert rec361.gates_at_pause(paused_summary(), tmp_path / "other")[0]["configuration-and-debug"] is False
    s = paused_summary(approval="pending")                                    # written by code with 355: trusted, no checkpoint read
    assert rec361.gates_at_pause(s, tmp_path / "none") == (s["gates_last"], "summary")
    s = {**paused_summary(), "stop": "stage 9 visited more than 4 times"}
    assert rec361.gates_at_pause(s, tmp_path / "none") == (s["gates_last"], "summary")
    with pytest.raises(SystemExit):
        rec361.gates_at_pause(paused_summary(), tmp_path / "none")


def run_recorder(tmp_path: Path, env_extra: dict):
    """The script itself, in a tree whose grader writes a "not graded" score."""
    tools = tmp_path / "benchmark" / "tools"
    tools.mkdir(parents=True)
    (tools / "run_task.py").write_text("import json, sys\n"
                                       "json.dump({'built': False, 'tests': {}, 'pass': False, 'grade': 'not graded', 'error': 'clash'},"
                                       " open(sys.argv[sys.argv.index('--json') + 1], 'w'))\nraise SystemExit(2)\n")
    run = tmp_path / "runs" / "20260101-000000-abcd"
    (run / "t_x_r1" / "rtl").mkdir(parents=True)
    (run / "summary.json").write_text(json.dumps({"stop": "stage 2 visited more than 5 times", "stages_visited": [0, 2], "gates_last": {"clarify": True}}))
    env = {k: v for k, v in os.environ.items() if k != "R361_COMMIT"}
    env.update(R361_OUT=str(tmp_path / "out"), **env_extra)
    return subprocess.run([sys.executable, str(HERE / "record_run.py"), "bench", "t_x", "1", str(run)], cwd=tmp_path, env=env, capture_output=True, text=True)


def test_recorder_needs_the_commit(tmp_path):
    r = run_recorder(tmp_path, {})
    assert r.returncode != 0 and "R361_COMMIT" in r.stderr


def test_recorder_writes_the_grade(tmp_path):
    r = run_recorder(tmp_path, {"R361_COMMIT": "abc"})
    assert r.returncode == 0, r.stderr
    d = json.loads((tmp_path / "out" / "records" / "t_x_r1" / "run_record.json").read_text())
    assert (d["agent_commit"], d["grader"]["grade"], d["grader"]["built"], d["grader"]["error"]) == ("abc", "not graded", False, "clash")
    assert d["grader_pass"] is None and d["bench_success"] is False and "NOT GRADED" in r.stderr


def test_the_record_itself_is_cut_of_prompt_wording():
    tx = json.dumps({"stop": "failing line: Please confirm the register map (offset 0x0) SCRATCH registers. (0x02)"})     # made-up filler, one of the cut patterns
    assert "Please confirm" not in rec361.redact(tx) and "omitted: private prompt" in rec361.redact(tx)
    # the wording found in round 2's t2_qspi_sfdp record: a made-up middle in place of the private one, wrapped as a YAML copy wraps it
    tx = "- question: What is the register map (offset, colour and shoe size of\n    every row), and how is the start command given?\n  answer: 'CTRL: offset 0x00'"
    out = rec361.redact(tx)
    assert "shoe size" not in out and "omitted: private prompt" in out and "answer: 'CTRL: offset 0x00'" in out


@pytest.mark.parametrize("regressed,needed", [(0, 6), (1, 8), (2, 10)])
def test_improvements_needed_are_the_briefs(regressed, needed):
    assert cmp361.needed(regressed, 11) == needed
    assert cmp361.verdict(needed, regressed) == "gain" and cmp361.verdict(needed - 1, regressed) == "not separable"


def test_three_regressions_cannot_be_offset_by_eleven_failures():
    assert cmp361.needed(3, 11) is None


def test_pairs_leave_out_what_has_no_value():
    before = {f"t{i}": {"kind": "bench", "bench_success": False} for i in range(8)}
    after = {f"t{i}": {"bench_success": True} for i in range(6)}
    after["t6"] = {"bench_success": None}                                     # not graded; t7 not run
    out = cmp361.paired(before, after, "bench_success", "bench")
    assert (out["pairs"], out["before"], out["after"], out["verdict"], out["excluded"]) == (6, 0, 6, "gain", ["t6", "t7"])


@pytest.mark.parametrize("cell,want", [("**89%**", "89"), ("89% until 24 Dec", "89"), ("**89%** until the reset on 24 Dec, then 90%", "89"), ("100%", "100"),
                                       ("until 24 Dec", None), ("0%", None), ("850%", None), ("", None)])
def test_the_usage_stop_is_the_first_percentage_in_the_cell(tmp_path, cell, want):
    f = tmp_path / "usage_stops.md"
    f.write_text(f"| Session | Stop | Its executors stop at | Set by |\n| Partner planner (x) | **90%** | **70%** | a |\n| FPGA Force (session 11) | **90%** | {cell} | b 22 Dec 17:21 |\n")
    r = subprocess.run(["bash", str(HERE / "stop_pct.sh"), str(f)], capture_output=True, text=True)
    assert (r.returncode, r.stdout.strip()) == ((0, want) if want else (1, ""))
