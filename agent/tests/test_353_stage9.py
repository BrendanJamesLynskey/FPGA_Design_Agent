"""Brief 353, item 5: stage 9 of a DE10-Lite run after the approval: program, check and record; with no board, stop with a plain reason. Written before the code.
A fake programmer and a fake serial port (flow/tests/de10_fakes.py); no board, no Quartus, no model call."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("langgraph")

from langgraph.types import Command

from agent.core import permissions as P
from agent.core.runner import RunResult
from agent.graph import run as gr
from agent.graph.stages import MACHINE, not_judged_lines
from agent.tests.test_352_quartus_stages import _pause_graph, good, rt  # noqa: F401 (fixtures)
from flow import bringup, hw
from flow.quartus import project as qp
from flow.quartus import serial_port as sp
from flow.tests import de10_fakes as f

ROOT = Path(__file__).resolve().parents[2]
DID = 0x44453130
RTL = """module t352_top #(parameter logic [31:0] BUILD_STAMP = 0) (input logic MAX10_CLK1_50, output logic [9:0] LEDR);
  logic q = 1'b0;
  always_ff @(posedge MAX10_CLK1_50) q <= ~q;
  assign LEDR = {9'h0, q};
  fpga_shell #(.DESIGN_ID(32'h4445_3130), .BUILD_STAMP(BUILD_STAMP)) u_shell ();
endmodule
"""
HW_TEST = """import pytest
from shell.host.fpga_shell import FpgaShell
pytestmark = pytest.mark.hw


def test_x(request):
    with FpgaShell.open(request.config.getoption('--hw-port'), timeout_s=0.5) as sh:
        assert sh.identify()["build_stamp"] == int(request.config.getoption('--hw-stamp'), 16) {more}
"""


@pytest.fixture
def bench(rt, tmp_path, monkeypatch):  # noqa: F811
    """``rt`` with a build that looks like a real one, and a board on the fake cable. ``bench(...)`` returns the scenario."""
    boards, inner = [], rt.session.runner

    class Flow:
        kinds = inner.kinds
        spoil = None

        def run(self, kind, argv, cwd, env=None, timeout=600):
            if kind == "bringup":
                self.kinds.append((kind, *[str(a) for a in argv]))
                assert str(argv[1]).endswith("flow/bringup.py")
                if self.spoil:
                    self.spoil()
                rc = bringup.main([str(a) for a in argv[2:]])
                return RunResult(rc, "bringup: done", "", 0.1)
            r = inner.run(kind, argv, cwd, env=env, timeout=timeout)
            b = rt.design / "build" / "base"
            if kind == "build":
                (b / "top.sof").write_bytes(f.sof_bytes())
                stamp = qp.sources_sha256([rt.design / "rtl" / "t352_top.sv", rt.design / "design.sdc"])
                (b / "prepare.json").write_text(json.dumps({"top": "top", "part": f.DEVICE, "sources_sha256": stamp, "build_stamp": stamp[:8],
                                                            "generics": {"BUILD_STAMP": str(int(stamp[:8], 16))}}))
            return r

    (rt.design / "rtl" / "t352_top.sv").write_text(RTL)
    (rt.design / "tests" / "test_a_hw.py").write_text(HW_TEST.format(more=""))
    monkeypatch.setattr(hw, "HwServer", lambda *a, **k: pytest.fail("a Vivado hardware server was started"))
    monkeypatch.setenv("BOARD_LOCK", str(tmp_path / "board.lock"))
    monkeypatch.delenv("HIL_LOCK_HELD", raising=False)

    def make(design_id=DID, mode="ok", entry=True, **scenario):
        t = f.fake_tools(tmp_path, **scenario)
        stamp = int(qp.sources_sha256([rt.design / "rtl" / "t352_top.sv", rt.design / "design.sdc"])[:8], 16)
        b = f.FakeBoard(t.loaded, design_id, stamp, mode)
        boards.append(b)
        monkeypatch.setenv("FDA_QUARTUS_PGM_BIN", str(t.bin))
        monkeypatch.setattr(sp, "list_ports", lambda: [b.port()])
        bf = tmp_path / "boards.yaml"
        bf.write_text(json.dumps({"boards": {"de10_lite": {"cable": f.CABLE, "uart": b.path}} if entry else {}}))
        monkeypatch.setattr(hw, "BOARDS_FILE", bf)
        rt.session.runner = t.flow = Flow()
        t.board = b
        return t
    yield make
    for b in boards:
        b.close()


def approve(rt, monkeypatch, stop_after=False):  # noqa: F811
    """Run to the pause, approve as the owner, return the state after the next stage-9 visit (``stop_after``: end the test graph after that visit)."""
    if stop_after:
        real, n = gr.node_gate, []

        def once(s):
            n.append(1)
            return {"stop": "done"} if len(n) == 3 else real(s)
        monkeypatch.setattr(gr, "node_gate", once)
    g, cfg, _, pending = _pause_graph(rt, monkeypatch, False)
    assert len(pending) == 1 and pending[0]["hardware"]
    rt.session.permissions_run_dir = str(rt.run_dir)
    g.invoke(Command(resume={"decision": "approve", "by": "owner"}), cfg)
    if stop_after:                                  # stage 9 passed: the ordinary end-of-stage question of the ask mode is next
        ask = [i.value for t in g.get_state(cfg).tasks for i in (t.interrupts or [])]
        assert ask and not ask[0]["hardware"], ask
        g.invoke(Command(resume={"decision": "approve", "by": "owner"}), cfg)
    return g.get_state(cfg).values


def test_after_the_approval_the_board_is_programmed_checked_and_recorded(bench, rt, monkeypatch):  # noqa: F811
    """The synthetic design has no requirements table, so the sign-off gate's answer is given here; every other gate of the stage is judged as in a run."""
    t = bench()
    real = gr.dispatch
    monkeypatch.setattr(gr, "dispatch", lambda s, n, a=None: {"gates": {"stages": {"SIGNOFF": {"pass": True}}}} if (n, (a or {}).get("kind")) == ("gates", "verif") else real(s, n, a))
    v = approve(rt, monkeypatch, stop_after=True)
    br = v["evidence"]["bringup"]
    assert br["pass"] and br["steps"]["program_base"]["sha256"] == __import__("hashlib").sha256(f.sof_bytes()).hexdigest()
    call = next(k for k in t.flow.kinds if k[0] == "bringup")
    assert call[call.index("--board") + 1] == "de10_lite" and call[call.index("--approved-sha256") + 1] == br["steps"]["program_base"]["sha256"]
    assert v["fails"] == [] and v["history"][1]["passed"] is True, v["fails"]
    s = gr.summary(rt, {**v, "history": v["history"][:2]})
    assert s["gates_last"][MACHINE[9].name] is True and s["bringup"] is True and s["clean_stop"] is True
    assert P.read_hw_approval(rt.run_dir)["used"] is True
    assert "board bring-up" not in {r["check"] for r in not_judged_lines({**v["evidence"]})}


@pytest.mark.parametrize("scn, words", [
    ({"cables": []}, ["no USB-Blaster"]),
    ({"entry": False}, ["de10_lite"]),
    ({"cables": [{"cable": f.CABLE, "ids": ["020F30DD"]}]}, ["020F30DD"]),
    ({"omit": "Configuration succeeded"}, ["did not report"]),
    ({"mode": "silent"}, ["no answer"]),
])
def test_a_bench_problem_stops_the_run_with_its_plain_reason_and_no_repair_visit(bench, rt, monkeypatch, scn, words):  # noqa: F811
    bench(**scn)
    v = approve(rt, monkeypatch)
    assert v.get("stop") and all(w in v["stop"] for w in words), v.get("stop")
    s = gr.summary(rt, v)
    assert s["gates_last"][MACHINE[9].name] is False and s["clean_stop"] is False and s["bringup"] is False


def test_a_failing_design_test_is_a_failure_of_the_stage_not_a_stop(bench, rt, monkeypatch):  # noqa: F811
    (rt.design / "tests" / "test_a_hw.py").write_text(HW_TEST.format(more="+ 1"))
    bench()
    monkeypatch.setattr(gr, "hw_authorised", lambda *a, **k: True)
    rt.policy = P.Policy("ask", {"run_vivado": P.ALLOW}, "test", run_dir=rt.run_dir)
    P.approve_hardware(rt.policy, rt.run_dir, rt.design, rt.run_id, "owner", hashes={"base/top.sof": __import__("hashlib").sha256(f.sof_bytes()).hexdigest()})
    rt.session.permissions_run_dir = str(rt.run_dir)
    out = gr.node_gate({"run_id": rt.run_id, "stage": 9, "visits": {"9": 1}, "evidence": {}, "history": []})
    assert not out.get("stop") and any("uart_tests" in x for x in out["fails"]), (out.get("stop"), out["fails"])


def test_a_build_that_fails_its_gates_is_repaired_not_stopped_as_a_bench_problem(bench, rt, monkeypatch):  # noqa: F811
    t = bench()
    monkeypatch.setattr(gr, "hw_authorised", lambda *a, **k: True)
    real = gr._build
    monkeypatch.setattr(gr, "_build", lambda *a, **k: {**(b := real(*a, **k)), "gates": {**b["gates"], "pass": False}})
    out = gr.node_gate({"run_id": rt.run_id, "stage": 9, "visits": {"9": 1}, "evidence": {}, "history": []})
    assert not out.get("stop") and not t.calls()


def test_the_file_swapped_after_the_approval_is_not_loaded(bench, rt, monkeypatch):  # noqa: F811
    t = bench()
    t.flow.spoil = lambda: (rt.design / "build" / "base" / "top.sof").write_bytes(f.sof_bytes(fill=b"\x11"))
    v = approve(rt, monkeypatch)
    assert "not the approved" in v["stop"] and not t.loaded.exists()


@pytest.mark.parametrize("br, bench_side, says", [
    ({"pass": False, "steps": {}, "failed_step": "discover", "image_loaded": False}, True, "nothing was sent"),
    ({"pass": False, "steps": {}, "failed_step": "program_base", "image_loaded": None}, True, "not known"),
    ({"pass": False, "failed_step": "bringup", "why": "timeout"}, True, "not known"),              # killed: no record, so nothing is claimed
    ({"pass": False, "failed_step": "hardware-board", "image_loaded": False}, True, "nothing was sent"),
    ({"pass": False, "steps": {}, "failed_step": "uart_tests", "design_fault": True}, False, ""),
    ({"pass": False, "failed_step": "hardware-bringup"}, False, ""),                               # missing test files: their writer repairs them
    ({"pass": False, "failed_step": "source-scan"}, False, ""),
])
def test_what_counts_as_the_benchs_problem(br, bench_side, says):
    assert gr.bench_problem(br) is bench_side and says in gr.bench_stop(br)


def test_a_spent_approval_without_a_readable_policy_is_refused(bench, rt):  # noqa: F811
    from agent.core import tools as T
    from agent.core.security import SecurityError
    t = bench()
    rt.session.runner.run("build", ["x", str(rt.design), "base"], ROOT)
    (rt.design / "build" / "base" / "gates.json").write_text(json.dumps({"pass": True}))
    P.approve_hardware(None, rt.run_dir, rt.design, rt.run_id, "owner")
    P.mark_hw_approval_used(rt.run_dir)
    (rt.run_dir / "permissions.json").unlink(missing_ok=True)
    rt.session.stage, rt.session.permissions_run_dir = "configuration-and-debug", str(rt.run_dir)
    with pytest.raises(SecurityError, match="permissions record"):
        T.bringup(rt.session)
    assert not t.calls()


@pytest.mark.parametrize("line", ["import subprocess", "CMD = 'quartus_pgm -o p;x'", "F = 'top.pof'"])
def test_a_hardware_test_that_could_reach_the_programmer_is_refused(bench, rt, line):  # noqa: F811
    from agent.core import tools as T
    from agent.core.security import SecurityError
    t = bench()
    p = rt.design / "tests" / "test_a_hw.py"
    p.write_text(line + "\n" + p.read_text())
    rt.session.stage = "configuration-and-debug"
    with pytest.raises(SecurityError, match="refused"):
        T.bringup(rt.session)
    assert not t.calls()


def test_the_runner_passes_the_board_settings_on():
    from agent.core.runner import ENV_KEEP
    assert {"FDA_BOARDS_FILE", "FDA_QUARTUS_ROOT", "BOARD_LOCK", "HIL_LOCK_HELD"} <= set(ENV_KEEP) and "FDA_QUARTUS_PGM_BIN" not in ENV_KEEP


@pytest.mark.parametrize("tool", ["program", "bringup"])
def test_the_board_tools_need_an_approval_on_record(bench, rt, tool):  # noqa: F811
    from agent.core import tools as T
    from agent.core.security import SecurityError
    t = bench()
    rt.session.runner.run("build", ["x", str(rt.design), "base"], ROOT)
    (rt.design / "build" / "base" / "gates.json").write_text(json.dumps({"pass": True}))
    rt.session.stage = "configuration-and-debug"
    rt.session.permissions_run_dir = None
    with pytest.raises(SecurityError, match="approval"):
        getattr(T, tool)(rt.session)
    assert not t.calls()


def test_the_record_still_says_what_was_not_judged_before_a_bring_up():
    rows = not_judged_lines({"gates_base": {"vendor": "quartus", "stages": {}, "gates": {}}})
    why = next(r["why"] for r in rows if r["check"] == "board bring-up")
    assert "not in the flow" not in why and "approv" in why
