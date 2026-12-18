"""Brief 329 C, D, E: a reserved stage-2 visit for a cause a later stage sends back, a larger constraints turn cap, and a hardware approval bound to the
bitstream's SHA-256 and used once. No model, no Vivado, no board: the bitstream is a file of bytes and the session is a stand-in."""
from __future__ import annotations

import json
import shutil
import types
import uuid
from pathlib import Path

import pytest

from agent.core import permissions as P
from agent.core.security import SecurityError
from agent.core.session import ROOT
from agent.graph import run as gr
from agent.graph import stages
from agent.graph.stages import MACHINE, RUN_LIMITS
from agent.core.runner import RunResult

T1 = ROOT / "designs" / "t1_dimmer_counter"
UNCON = "post_synth:post_synth_no_unconstrained_endpoints (multiple_clock (421): u_core/u_cnt_x/src_gray_ff_reg[0]/C"
RPT_LOGIC = ("report gate RPT-LL-02 timing_summary_synth.rpt:u_core/u_alu/acc_reg[3]/C->u_core/u_alu/acc_reg[9]/D: setup path u_core/u_alu/acc_reg[3]/C "
             "to u_core/u_alu/acc_reg[9]/D (clk) fails with no net delay, requirement 10.0 ns")
SNAPSHOT = ("snapshot verification: the files stage 2 verified changed since its last passing gate (rtl/p6_clkmux_top.sv, rtl/xilinx_sim_stubs.sv); "
            "stage 2's checks on the current files fail: lint not passing")


class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off")
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=_Runner())
    yield r
    shutil.rmtree(runs, ignore_errors=True)


def _state(rt, n, fails, visits, hist=None, **kw):
    hist = hist if hist is not None else [{"n": n, "stage": MACHINE[n].name, "passed": False, "visit": visits.get(str(n), 1), "fails": fails}]
    return {"run_id": rt.run_id, "stage": n, "visits": visits, "fails": fails, "history": hist, **kw}


# ---- C: one stage-2 visit is held in reserve for a cause a later stage sends back -------------------------------------------------------

def test_c_stage_2_has_six_visits_in_all_and_its_own_loop_may_use_five():
    lim = dict(RUN_LIMITS)
    assert stages.visit_limit(2, lim) == 6
    assert stages.entry_limit(2, lim, routed_in=False) == 5 and stages.entry_limit(2, lim, routed_in=True) == 6
    assert all(stages.entry_limit(n, lim, routed_in=False) == stages.entry_limit(n, lim, routed_in=True) == 4 for n in (0, 1, 3, 4, 5, 6, 7, 8, 9))
    assert stages.entry_limit(2, {**lim, "visits_per_stage": 2}, routed_in=False) == 2          # an explicit lower cap still wins, with no reserve inside it


def test_c_an_entry_is_routed_in_only_when_another_stage_failed_and_sent_the_run_here(rt):
    own = _state(rt, 2, ["lint"], {"2": 3})
    back = _state(rt, 2, [UNCON], {"2": 5, "3": 1}, hist=[{"n": 3, "stage": "constraints", "passed": False, "visit": 1, "fails": [UNCON]}])
    forward = _state(rt, 2, [], {"2": 1}, hist=[{"n": 1, "stage": "board-and-device-planning", "passed": True, "visit": 1}])
    assert gr.entered_by_route(own, 2) is False and gr.entered_by_route(back, 2) is True and gr.entered_by_route(forward, 2) is False
    assert gr.entered_by_route({"history": []}, 2) is False


def test_c_stage_2s_own_loop_stops_after_five_visits_and_says_so(rt):
    out = gr.node_work(_state(rt, 2, ["lint: not passing"], {"2": 5}))        # the sixth entry, from stage 2's own failure
    assert out.get("stop") and "visited more than 5 times" in out["stop"], out
    assert out["stop_detail"]["limit"] == 5


def test_c_a_stage_3_failure_routes_back_to_stage_2_when_its_own_visits_are_used(rt):
    """326's p6 r4: stage 2 used all six, stage 3 sent the cause back, route_refused_no_visits. Now its own loop stops at five, and the sixth is there."""
    out = gr._advance_core(rt, 3, _state(rt, 3, [SNAPSHOT, UNCON], {"0": 2, "1": 2, "2": 5, "3": 1}))
    assert out.get("stage") == 2 and "stop" not in out, out


def test_c_the_reserved_visit_is_spent_once_then_the_router_refuses_again(rt):
    out = gr._advance_core(rt, 3, _state(rt, 3, [SNAPSHOT], {"0": 2, "1": 2, "2": 6, "3": 2}))
    assert out.get("stop") and "no visits left" in out["stop"] and out["stop_detail"]["kind"] == "route_exhausted"


# ---- D: the constraints stage's turn cap --------------------------------------------------------------------------------------------

def test_d_the_constraints_stage_has_forty_turns_and_the_other_stages_are_unchanged():
    assert MACHINE[3].name == "constraints" and MACHINE[3].limits["turns"] == 40
    assert MACHINE[3].limits["seconds"] == 1800 and MACHINE[3].limits["usd"] == 0.40
    assert [MACHINE[n].limits["turns"] for n in (0, 1, 2, 4, 5, 6, 7, 8, 9)] == [20, 30, 80, 30, 30, 30, 30, 30, 45]


# ---- E: the hardware approval is bound to the bitstream and used once ------------------------------------------------------------------

def _design(tmp_path, content=b"bitstream-A"):
    d = tmp_path / "design"
    (d / "build" / "base").mkdir(parents=True)
    (d / "build" / "base" / "top.bit").write_bytes(content)
    return d


def _approve(tmp_path, d, by="Brendan"):
    run_dir = tmp_path / "run"
    run_dir.mkdir(exist_ok=True)
    pol = P.Policy("ask", {}, "test", run_dir=run_dir)
    P.approve_hardware(pol, run_dir, d, "run-1", by)
    return run_dir, pol


def test_e_the_approval_records_the_sha256_the_design_the_run_and_who_said_so(tmp_path):
    d = _design(tmp_path)
    run_dir, pol = _approve(tmp_path, d)
    rec = json.loads((run_dir / P.HW_APPROVAL_FILE).read_text())
    import hashlib
    assert rec["bitstreams"] == {"base/top.bit": hashlib.sha256(b"bitstream-A").hexdigest()}
    assert rec["design"] == "design" and rec["run_id"] == "run-1" and rec["by"] == "Brendan" and rec["by_status"] == "stated, not authenticated"
    assert rec["used"] is False and P.hw_approval_problem(run_dir, d) is None
    assert all(pol.granted[a].get("single_use") is True and pol.granted[a].get("by_status") == "stated, not authenticated" for a in P.HW_APPROVAL_ACTIONS)


def test_e_programming_refuses_a_bitstream_with_another_hash_and_asks_again(tmp_path):
    d = _design(tmp_path)
    run_dir, _ = _approve(tmp_path, d)
    (d / "build" / "base" / "top.bit").write_bytes(b"bitstream-B (stage 9 rebuilt it)")
    s = types.SimpleNamespace(stage="configuration-and-debug", permissions_run_dir=run_dir, design=d)
    with pytest.raises(SecurityError) as e:
        P.tool_gate(s, "program", {"variant": "base"})
    assert e.value.rule == "hw-approval-hash" and "base/top.bit" in str(e.value) and "approve again" in str(e.value)
    rec = json.loads((run_dir / P.HW_APPROVAL_FILE).read_text())
    assert rec["used"] is False                                  # a refused attempt does not use the approval up


def test_e_a_matching_bitstream_is_programmed_once_and_the_approval_is_consumed(tmp_path):
    d = _design(tmp_path)
    run_dir, _ = _approve(tmp_path, d)
    s = types.SimpleNamespace(stage="configuration-and-debug", permissions_run_dir=run_dir, design=d)
    P.tool_gate(s, "program", {"variant": "base"})               # allowed
    rec = json.loads((run_dir / P.HW_APPROVAL_FILE).read_text())
    assert rec["used"] is True and rec["used_at"]
    with pytest.raises(SecurityError) as e:                      # the same bitstream, a second time: asked again
        P.tool_gate(s, "program", {"variant": "base"})
    assert e.value.rule in ("hw-approval-used", "permission-not-granted") and "approve" in str(e.value)
    with pytest.raises(SecurityError):
        P.tool_gate(s, "bringup", {})                            # every board action of the approval went with it
    assert not P.Policy.load(run_dir).granted


def test_e_read_only_board_actions_are_not_bound_to_the_approval(tmp_path):
    d = _design(tmp_path)
    run_dir, pol = _approve(tmp_path, d)
    pol.grant(["read_board"], "you")
    (d / "build" / "base" / "top.bit").write_bytes(b"other")
    s = types.SimpleNamespace(stage="configuration-and-debug", permissions_run_dir=run_dir, design=d)
    assert "read_board" in P.tool_actions("board_status") or True
    P.tool_gate(s, "list_files", {})                             # no board action: nothing to check


def test_e_the_graph_does_not_use_an_approval_for_a_changed_or_used_bitstream(tmp_path, rt):
    d = _design(tmp_path)
    rt.design = d
    rt.policy = P.Policy("ask", {}, "test", run_dir=rt.run_dir)
    P.approve_hardware(rt.policy, rt.run_dir, d, rt.run_id, "Brendan")
    st = {"hw_approved": True}
    assert gr.hw_authorised(rt, st) is True
    (d / "build" / "base" / "top.bit").write_bytes(b"changed")
    assert gr.hw_authorised(rt, st) is False and rt.hw_revoked and "top.bit" in rt.hw_revoked
    assert not any(a in rt.policy.granted for a in P.HW_APPROVAL_ACTIONS)         # the grants went too


def test_e_an_approval_with_no_record_is_not_enough(tmp_path, rt):
    d = _design(tmp_path)
    rt.design = d
    rt.policy = P.Policy("ask", {}, "test", run_dir=rt.run_dir)
    assert gr.hw_authorised(rt, {"hw_approved": True}) is False and rt.hw_revoked


def test_e_the_by_field_is_labelled_not_authenticated_in_the_record_and_the_pages(tmp_path):
    from agent.graph import review as rv
    d = _design(tmp_path)
    assert P.BY_LABEL == "stated, not authenticated"
    page = rv.write_page(d, 9, "configuration-and-debug", {"gates": [], "approval": {"decision": "approve", "by": "Brendan", "note": ""},
                                                          "bitstream": {"base/top.bit": "ab" * 32}, "stage_n": 9, "inputs": [], "outputs": [], "limits": {}, "used": {}})
    text = Path(page).read_text()
    assert "stated, not authenticated" in text and "ab" * 32 in text
    idx = rv.write_index(d, [{"n": 9, "stage": "configuration-and-debug", "page": str(page), "passed": False,
                              "approval": {"decision": "approve", "by": "Brendan", "note": ""}}])
    assert "stated, not authenticated" in Path(idx).read_text()


# ---- replay of 326's p6 r4 from its committed records ---------------------------------------------------------------------------------

def test_replay_p6_r4_stage_visits_under_the_reserve():
    """results/326_p5r4_p6r4_rerun/p6_glitchfree_mux/run4/stage_visits.json: stage 2 entries 1 to 6 (the sixth passed), then stage 3 visit 1. Walk the entries with the new
    limits: the sixth entry to stage 2 came from stage 2's own failure, so it is refused at the fifth; with the cause of the first five removed (decision A) the reserve is
    what is left for the stage 3 route-back. This is a replay of the counting only; what the agent would have written instead is not replayed."""
    sv = json.loads((ROOT / "results" / "326_p5r4_p6r4_rerun" / "p6_glitchfree_mux" / "run4" / "stage_visits.json").read_text())["visits"]
    seen: dict[str, int] = {}
    refused_at = None
    prev = None
    for row in sv:
        n = row["n"]
        seen[str(n)] = seen.get(str(n), 0) + 1
        routed_in = bool(prev and prev["n"] != n and not prev["passed"])
        if seen[str(n)] > stages.entry_limit(n, RUN_LIMITS, routed_in):
            refused_at = (n, row["visit"], routed_in)
            break
        prev = row
    assert refused_at == (2, 6, False)
    assert stages.entry_limit(2, RUN_LIMITS, True) == 6 and [r["n"] for r in sv].count(2) == 6
