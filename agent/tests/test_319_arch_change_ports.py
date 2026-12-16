"""Brief 319, fix 4 (310 group D, p6 run 2): an approved architecture change request must not cost the stage 1 visits that came before it, and a spec port that is
the only clock-role port is the board's single clock resource. The numbers are 310's p6 run 2: stages visited [0, 0, 1, 1, 2, 2, 1, 1, 1], limit 4, stopped
"stage 1 visited more than 4 times" with a change request in between; the spec is the run's (`clk` for the board's `clk_25`). No model, no Vivado."""
from __future__ import annotations

import shutil
import uuid

import pytest
import yaml

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")

from agent.core import constraints as con  # noqa: E402
from agent.core.session import ROOT  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph.stages import visit_limit  # noqa: E402
from agent.tests.test_episode import FakeRunner, T1  # noqa: E402
from flow import architecture as am  # noqa: E402

KR260 = ROOT / "boards" / "kr260"


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off")
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=FakeRunner())
    shutil.copy(T1 / "architecture.yaml", r.design / "architecture.yaml")
    (r.design / "ARCHITECTURE.md").write_text("# a\n## Block diagram\n```\nx\n```\n")
    yield r
    shutil.rmtree(runs, ignore_errors=True)


def request(rt, n: int = 1):
    (rt.design / am.CHANGE_REQUEST).write_text(yaml.safe_dump({"reason": f"STD-CLK-01 request {n}", "change": "add clock_muxes"}))


# ---- the stage 1 budget -----------------------------------------------------------------------------------------------------------------------------------
def test_stage_1_visits_before_a_change_request_do_not_count_after_it(rt):
    """p6 run 2: two stage 1 visits, two stage 2 visits, the request at stage 2. The request is a change of what stage 1 approved, so the visits that repaired the
    plan as it was are not spent against the new one: stage 1 starts again from zero and has its whole limit for the change and its repairs."""
    request(rt)
    upd = gr._advance_core(rt, 2, {"fails": [], "visits": {"1": 2, "2": 2}, "history": []})
    assert upd["stage"] == 1
    assert upd["visits"].get("1", 0) == 0 and upd["visits"]["2"] == 2        # stage 2 keeps its count: the stage that asked is still bounded
    lim = visit_limit(1, rt.cfg.run_limits)
    assert lim - upd["visits"].get("1", 0) >= 3                                 # 310's run needed the request visit and two more


def test_the_requests_are_bounded_by_their_own_budget(rt):
    """The visit count no longer ends a loop of requests, so a run takes at most ``ARCH_CHANGE_CAP`` of them; the next one stops the run and says so."""
    taken = []
    for k in range(am.ARCH_CHANGE_CAP):
        request(rt, k)
        upd = gr._advance_core(rt, 2, {"fails": [], "visits": {"2": 1}, "history": []})
        assert upd["stage"] == 1, k
        taken.append(upd)
    request(rt, 99)
    upd = gr._advance_core(rt, 2, {"fails": [], "visits": {"2": 1}, "history": []})
    assert "stop" in upd and "architecture change" in upd["stop"] and str(am.ARCH_CHANGE_CAP) in upd["stop"]
    assert am.change_request_count(rt.design) == am.ARCH_CHANGE_CAP


# ---- the only clock port ---------------------------------------------------------------------------------------------------------------------------------
SPEC = {"clocks": [{"name": "clk", "freq_mhz": 25, "pin_role": "C3 25 MHz clock"}, {"name": "gt_refclk", "freq_mhz": 156.25, "pin_role": "SFP+ MGTREFCLK0 differential pair"},
                   {"name": "clk_mux", "pin_role": "internal, BUFGCTRL output"}],
        "ports": [{"name": "clk", "direction": "input", "width": 1, "board_pin_role": "C3 25 MHz clock"},
                  {"name": "gt_refclk_p", "direction": "input", "width": 1, "board_pin_role": "SFP+ MGTREFCLK0 P"},
                  {"name": "gt_refclk_n", "direction": "input", "width": 1, "board_pin_role": "SFP+ MGTREFCLK0 N"},
                  {"name": "led", "direction": "output", "width": 2, "board_pin_role": "user LEDs led[1:0]"},
                  {"name": "h_we", "direction": "internal", "width": 1}]}
MASTER = {"clk_25", "led[0]", "led[1]", "sfp_tx_disable"}


def test_the_only_clock_role_port_is_found_in_the_spec():
    assert con.spec_clock_port_names(SPEC) == ["clk"]
    two = {**SPEC, "ports": SPEC["ports"] + [{"name": "clk2", "direction": "input", "width": 1, "board_pin_role": "second clock"}]}
    assert sorted(con.spec_clock_port_names(two)) == ["clk", "clk2"]


def test_the_only_clock_port_maps_to_the_boards_single_clock_resource():
    m = con.match_board_ports(["clk", "led"], MASTER, clock_ports=["clk"], board_clock="clk_25")
    assert m["mapped"] == {"clk": "clk_25"}
    assert con.match_board_ports(["clk"], MASTER)["mapped"] == {}                                    # as before without the role
    assert con.match_board_ports(["clk", "clk2"], MASTER, clock_ports=["clk", "clk2"], board_clock="clk_25")["mapped"] == {}   # two clock ports: no guess
    assert con.match_board_ports(["clk"], MASTER, clock_ports=["clk"], board_clock=None)["mapped"] == {}
    assert con.match_board_ports(["clk", "clk_25"], MASTER, clock_ports=["clk"], board_clock="clk_25")["mapped"] == {}   # the board name is itself a spec port


def test_the_xdc_and_the_top_may_use_the_specs_clock_name():
    xdc = "set_property -dict { PACKAGE_PIN C3 IOSTANDARD LVCMOS18 } [get_ports { clk }]\ncreate_clock -name c -period 40.000 [get_ports clk]\n"
    assert any(f["rule"] == "FDA-CON-7" for f in con.check_xdc(xdc, KR260, spec_ports=["clk"]))                       # 310's p6 run 2, as it stood
    assert [f for f in con.check_xdc(xdc, KR260, spec_ports=["clk"], spec_clocks=["clk"]) if f["rule"] in ("FDA-CON-7", "FDA-CON-1")] == []
    top = con.check_top_ports("top", {"clk_25"}, ["clk"], None, KR260, shell=False, spec_clocks=["clk"])
    assert not any(f["rule"] == "FDA-CON-8" for f in top)
    assert any(f["rule"] == "FDA-CON-8" for f in con.check_top_ports("top", {"clk_25"}, ["clk"], None, KR260, shell=False))
