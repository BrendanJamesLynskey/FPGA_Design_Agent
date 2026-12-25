"""Brief 385: the runner and the grader on one PUBLIC development task, with a scripted stand-in for the model, and the grader's time limit on a
cocotb test that never ends. Real Icarus simulations (named ``*_rtl.py``: the CI python job ignores it). The rehearsal needs the private prompts
(``FDA_PROMPTS_DIR``); it is a rehearsal of the plumbing and says nothing about the agent. No model call, no key."""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import uuid
from pathlib import Path

import pytest

pytest.importorskip("cocotb")
from tools.sealed_run import grade, landlock, runner  # noqa: E402
from tools.tests.test_385_sealed_run import _rounds  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
if shutil.which("iverilog") is None:
    pytest.skip("needs Icarus", allow_module_level=True)

TASK = "benchmark/tasks/t1_debounce_bank"                # a public development task; read from git, so a sparse checkout can run this

STANDIN = '''
"""The stand-in for the model: stage 0 of the real graph with scripted replies, then a fixed set of RTL files copied in as the design."""
import json, os, shutil, subprocess
from pathlib import Path

from agent.core.session import ROOT
from agent.graph import run as gr
from agent.graph.llm import Reply

HERE = Path(__file__).resolve().parent


def refused(fn):
    try:
        fn()
    except Exception as e:
        return type(e).__name__
    return "READ"


def test_standin():
    hidden = Path(os.environ["SEALED_HIDDEN_SPEC"])
    full = hidden.read_text()                                              # the harness's own copy, from memory
    spec_yaml = (ROOT / "designs/t1_dimmer_counter/spec.yaml").read_text()
    asked = []

    def client(messages, tools=None):
        if messages[-1]["role"] == "tool":
            return Reply("DONE", [])
        return Reply("", [{"id": "c0", "name": "write_file", "args": {"file_path": "/spec.yaml", "content": spec_yaml}}],
                     prompt_tokens=1, completion_tokens=1, cost=0.0)

    def oracle(system, user):
        asked.append(full.strip() in system)
        return {"answer": "not specified", "quote": None}

    cfg = gr.Config(spec_md=Path(os.environ["SEALED_REQUEST"]), name=os.environ["SEALED_NAME"], interview="oracle", review="off",
                    hidden_spec=hidden, stop_after=0, verif_level="V2")
    rt = gr.new_runtime(cfg, client, run_id="standin", oracle_llm=oracle)
    graph = gr.build_graph(gr.checkpointer_for(rt.run_dir))
    lg = {"configurable": {"thread_id": "standin"}, "recursion_limit": 100}
    graph.invoke({"run_id": "standin", "stage": 0, "visits": {}, "history": []}, lg)
    summary = gr.summary(rt, graph.get_state(lg).values)
    (rt.run_dir / "summary.json").write_text(json.dumps(summary, default=str))
    shutil.copytree(HERE / "rtl", rt.design / "rtl", dirs_exist_ok=True)
    (rt.run_dir / "standin.json").write_text(json.dumps({
        "oracle_calls": len(asked), "oracle_saw_the_full_spec": bool(asked) and all(asked), "stages": summary.get("stages_visited"),
        "open_hidden_spec": refused(lambda: open(hidden).read()), "read_reference": refused(lambda: (hidden.parents[1] / "ref/rtl").iterdir().__next__()),
        "child_reads_hidden_spec": refused(lambda: subprocess.run(["cat", str(hidden)], check=True, capture_output=True))}))
'''


def export(commit: str, path: str, dest: Path) -> Path:
    data = subprocess.run(["git", "-C", str(ROOT), "archive", commit, path], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        t.extractall(dest, filter="data")
    return dest


@pytest.mark.skipif(landlock.abi() < landlock.MIN_ABI, reason="needs Linux Landlock")
@pytest.mark.skipif(not os.environ.get("FDA_PROMPTS_DIR"), reason="needs the private prompts (FDA_PROMPTS_DIR)")
@pytest.mark.parametrize("design,want", [("ref", "passed"), ("outputs_tied_low", "failed")])
def test_rehearsal_on_a_public_task(tmp_path, design, want):
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    frozen = os.environ.get("SEALED_REHEARSAL_COMMIT", head)
    tree = tmp_path / "tree"
    runner.prepare(ROOT, frozen, tree)
    task = export(head, TASK, tmp_path / "set") / TASK
    deps = json.loads((ROOT / "benchmark/GRADER_DEPS.json").read_text())
    shell = export(deps["last_changed_in_commit"], "shell", tmp_path / "shell")
    grading = export(head, "benchmark/tools", export(head, "benchmark/lib", tmp_path / "grading"))
    export(head, "shell", grading)
    (tree / "zz_standin" / "rtl").mkdir(parents=True)
    (tree / "zz_standin" / "test_standin.py").write_text(STANDIN)
    for f in (task / "ref" / "rtl").glob("*.sv"):
        text = f.read_text()
        if design == "outputs_tied_low" and f.name.endswith("_top.sv"):
            assert "endmodule" in text
            text = text.replace("endmodule", "  initial force LED = '0;\nendmodule")
        (tree / "zz_standin" / "rtl" / f.name).write_text(text)
    name = task.name
    assert runner.main(["run", "--repo", str(ROOT), "--tree", str(tree), "--task", str(task), "--name", name, "--repeat", "1",
                        "--out", str(tmp_path / "out"), "--work", str(tmp_path / "work"), "--grader-root", str(grading),
                        "--grader-shell", str(shell), "--grade-timeout", "900", "--prompts-dir", os.environ["FDA_PROMPTS_DIR"],
                        "--module", "pytest", *_rounds(tmp_path), "--", "zz_standin/test_standin.py", "-q", "-p", "no:cacheprovider"]) == 0
    rec_dir = tmp_path / "out" / f"{name}_r1"
    rec = json.loads((rec_dir / "run_record.json").read_text())
    assert rec["agent_exit"] == 0, (rec_dir / "agent.log").read_text()[-3000:]
    seen = json.loads((rec_dir / "run" / "standin.json").read_text())
    print("REHEARSAL", design, seen, rec["grader"]["grade"], f"{rec['grader']['tests_passed']}/{rec['grader']['tests']}",
          f"{rec['grader']['seconds']} s")
    assert seen["oracle_calls"] > 0 and seen["oracle_saw_the_full_spec"]
    assert (seen["open_hidden_spec"], seen["read_reference"], seen["child_reads_hidden_spec"]) == ("PermissionError", "PermissionError", "CalledProcessError")
    assert rec["grader"]["grade"] == want and rec["hidden_tests"] is (want == "passed") and rec["own_gates"] is False


NEVER = '''import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge


@cocotb.test()
async def waits_for_an_edge_that_never_comes(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await RisingEdge(dut.q)
'''


def test_a_hidden_test_that_never_ends_is_a_time_out(tmp_path):
    token = uuid.uuid4().hex[:8]
    task = tmp_path / f"zz_never_{token}"
    (task / "hidden").mkdir(parents=True)
    (task / "rtl").mkdir()
    (task / "hidden" / "bench.yaml").write_text("toplevel: zz_never\nmodule: acceptance\n")
    (task / "hidden" / "acceptance.py").write_text(NEVER)
    (task / "rtl" / "zz_never.sv").write_text("module zz_never (input wire clk, output reg q);\n  initial q = 1'b0;\nendmodule\n")
    argv = grade.argv_of(grade.DEFAULT_GRADER, python=sys.executable, grader_root=str(ROOT), task=str(task), rtl=str(task / "rtl"),
                         json=str(tmp_path / "score.json"), tag="ref")
    try:
        g = grade.grade(argv, tmp_path / "score.json", tmp_path / "grader.log", timeout_s=45)
        sim = (ROOT / "build" / "bench_sim" / f"{task.name}__ref__icarus" / "sim.log").read_text()
        assert "waits_for_an_edge_that_never_comes" in sim                      # it was waiting in the simulation, not in the build
    finally:
        shutil.rmtree(ROOT / "build" / "bench_sim" / f"{task.name}__ref__icarus", ignore_errors=True)
    print("NEVER-ENDING", g)
    assert (g["grade"], g["timed_out"]) == ("failed", True)
    left = subprocess.run(["ps", "-eo", "stat,args"], capture_output=True, text=True).stdout
    assert not [line for line in left.splitlines() if token in line and not line.startswith("Z")]
