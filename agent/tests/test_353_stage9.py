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
  // the shell: fpga_shell #(.DESIGN_ID(32'h4445_3130))
  localparam logic [31:0] DESIGN_ID = 32'h4445_3130;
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


def approve(rt, monkeypatch):  # noqa: F811
    """Run to the pause, approve as the owner, return the state after the next stage-9 visit."""
    g, cfg, _, pending = _pause_graph(rt, monkeypatch, False)
    assert len(pending) == 1 and pending[0]["hardware"]
    rt.session.permissions_run_dir = str(rt.run_dir)
    g.invoke(Command(resume={"decision": "approve", "by": "owner"}), cfg)
    return g.get_state(cfg).values


def test_after_the_approval_the_board_is_programmed_checked_and_recorded(bench, rt, monkeypatch):  # noqa: F811
    t = bench()
    v = approve(rt, monkeypatch)
    br = v["evidence"]["bringup"]
    assert br["pass"] and br["steps"]["program_base"]["sha256"] == __import__("hashlib").sha256(f.sof_bytes()).hexdigest()
    call = next(k for k in t.flow.kinds if k[0] == "bringup")
    assert call[call.index("--board") + 1] == "de10_lite" and call[call.index("--approved-sha256") + 1] == br["steps"]["program_base"]["sha256"]
    assert not any("signoff" not in x for x in v["fails"]), v["fails"]                     # what is left, if anything, is the traceability of this synthetic design
    assert P.read_hw_approval(rt.run_dir)["used"] is True
    assert "board bring-up" not in {r["check"] for r in not_judged_lines({**v["evidence"]})}
    assert "not available in the flow" not in str(v.get("stop"))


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
    assert s["gates_last"][MACHINE[9].name] is False and s["clean_stop"] is False and s["bringup"]["pass"] is False


def test_a_failing_design_test_is_a_failure_of_the_stage_not_a_stop(bench, rt, monkeypatch):  # noqa: F811
    (rt.design / "tests" / "test_a_hw.py").write_text(HW_TEST.format(more="+ 1"))
    bench()
    monkeypatch.setattr(gr, "hw_authorised", lambda *a, **k: True)
    P.approve_hardware(None, rt.run_dir, rt.design, rt.run_id, "owner", hashes={"base/top.sof": __import__("hashlib").sha256(f.sof_bytes()).hexdigest()})
    rt.session.permissions_run_dir = str(rt.run_dir)
    out = gr.node_gate({"run_id": rt.run_id, "stage": 9, "visits": {"9": 1}, "evidence": {}, "history": []})
    assert not out.get("stop") and any("uart_tests" in x for x in out["fails"]), (out.get("stop"), out["fails"])


def test_the_file_swapped_after_the_approval_is_not_loaded(bench, rt, monkeypatch):  # noqa: F811
    t = bench()
    t.flow.spoil = lambda: (rt.design / "build" / "base" / "top.sof").write_bytes(f.sof_bytes(fill=b"\x11"))
    v = approve(rt, monkeypatch)
    assert "not the approved" in v["stop"] and not t.loaded.exists()


@pytest.mark.parametrize("tool", ["program", "bringup"])
def test_the_board_tools_need_an_approval_on_record(bench, rt, tool):  # noqa: F811
    from agent.core import tools as T
    from agent.core.security import SecurityError
    t = bench()
    rt.session.runner.run("build", ["x", str(rt.design), "base"], ROOT)
    rt.session.stage = "configuration-and-debug"
    rt.session.permissions_run_dir = None
    with pytest.raises(SecurityError, match="approval"):
        getattr(T, tool)(rt.session)
    assert not t.calls()


def test_the_record_still_says_what_was_not_judged_before_a_bring_up():
    rows = not_judged_lines({"gates_base": {"vendor": "quartus", "stages": {}, "gates": {}}})
    why = next(r["why"] for r in rows if r["check"] == "board bring-up")
    assert "not in the flow" not in why and "approv" in why
