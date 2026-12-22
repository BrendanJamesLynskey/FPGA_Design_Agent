"""Brief 352, item 3: stages 2 to 9 on a board Quartus builds. Written before the code. Synthetic gate records only; no Quartus, no model call.

What must hold: a gate the vendor cannot judge is neither a pass nor a failure and is listed by name; every gate it can judge still fails its stage and
goes to the role that owns it; there is no debug build and the record says "not available"; the approval is bound to the .sof."""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
from pathlib import Path

import pytest

pytest.importorskip("langgraph")

from agent.graph.stages import MACHINE, classify, exit_check, not_judged_lines, route_failure
from flow.quartus import gates as QG
from flow.quartus import structure as S
from flow.quartus.project import sources_sha256

ROOT = Path(__file__).resolve().parents[2]
PASS = ROOT / "flow" / "tests" / "fixtures" / "quartus_351" / "pass"


@pytest.fixture(scope="module")
def good(tmp_path_factory):
    d = tmp_path_factory.mktemp("b") / "base"
    shutil.copytree(PASS, d)
    shutil.copy(PASS / "top.sta.rpt", d / S.POST_MAP_STA)
    (d / S.NET_FILE).write_text("END\n")
    (d / S.DA_LOG).write_text("Info (308006): Design Assistant information: finished post-synthesis analysis of current design\n")
    g = QG.evaluate(d)
    assert g["pass"], g["gates"]
    return g


def broken(good, stage, gate):
    g = copy.deepcopy(good)
    g["stages"][stage]["gates"][gate] = False
    return g


STD = {"rules": [{"id": "STD-CDC-02", "stage": "post_synth", "status": "not_judged", "why_not_run": "Quartus", "findings": []}]}


def run(n, g, **ev):
    st = MACHINE[n]
    ok, fails = exit_check(st, {"gates_base": g, "standards": STD, "constants": None, **ev})
    return ok, fails


@pytest.mark.parametrize("n", [3, 4, 5, 6, 7, 8])
def test_a_clean_quartus_build_passes_each_build_stage(good, n):
    ok, fails = run(n, good)
    assert ok, fails


@pytest.mark.parametrize("n, stage, gate, target", [
    (3, "post_synth", "post_synth_no_unconstrained_endpoints", 3),
    (4, "post_synth", "post_synth_no_unconstrained_endpoints", 3),
    (4, "post_synth", "post_synth_analysis_ok", 2),
    (4, "post_synth", S.CDC, 2), (4, "post_synth", S.INPUTS, 2), (4, "post_synth", S.RESET, 2), (4, "post_synth", S.STRUCTURE, 2),
    (6, "post_route", "setup", 2), (6, "post_route", "hold", 2),
    (6, "post_route", "no_unconstrained_endpoints", 3), (6, "post_route", "post_route_clocks_defined", 3), (6, "post_route", "pins_assigned", 3), (6, "post_route", "io_rules_clean", 3),
    (6, "post_route", "utilisation_within_device", 2), (6, "post_route", "no_critical_warnings", 2),
])
def test_each_failed_gate_goes_to_its_owner(good, n, stage, gate, target):
    ok, fails = run(n, broken(good, stage, gate))
    assert not ok and any(gate in f for f in fails)
    assert route_failure(MACHINE[n], classify(MACHINE[n], fails)) == target


def test_a_missing_pin_goes_to_the_constraints_stage_with_its_critical_warning_too(good):
    g = broken(broken(good, "post_route", "pins_assigned"), "post_route", "no_critical_warnings")
    g["stages"]["post_route"]["critical_warnings"] = [{"id": "169085", "text": "No exact pin location assignment(s) for 1 pins of 4 total pins"}]
    fails = run(6, g)[1]
    assert len(fails) == 2 and route_failure(MACHINE[6], classify(MACHINE[6], fails)) == 3
    g["stages"]["post_route"]["critical_warnings"].append({"id": "10240", "text": "inferring latch"})
    assert route_failure(MACHINE[6], classify(MACHINE[6], run(6, g)[1])) == 2


@pytest.mark.parametrize("n, target", [(3, 3), (4, 3), (5, 6), (6, 3), (7, 2), (8, 3), (9, 6)])
def test_every_stage_refuses_a_build_that_is_not_of_this_design(good, n, target):
    from agent.core.tools import CURRENT_GATE, with_current_gate
    g = with_current_gate(copy.deepcopy(good), ["FDA-SDC-1 design.xdc"])
    ok, fails = run(n, g)
    assert not ok and any(CURRENT_GATE in f and "design.xdc" in f for f in fails)
    assert route_failure(MACHINE[n], classify(MACHINE[n], fails)) == target


def test_stage_5_sends_a_route_failure_to_timing_closure(good):
    ok, fails = run(5, broken(good, "post_route", "setup"))
    assert not ok and route_failure(MACHINE[5], classify(MACHINE[5], fails)) == 6


def test_the_structure_findings_reach_the_repair_visit(good):
    g = broken(good, "post_synth", S.INPUTS)
    g["stages"]["post_synth"]["structure"] = {"findings": {S.INPUTS: ["input SW[0] is sampled by st[0]"]}, "advisories": []}
    assert "SW[0] is sampled by st[0]" in " ".join(run(4, g)[1])


def test_the_missing_stages_pass_only_on_what_was_built(good):
    g = copy.deepcopy(good)
    for s in ("post_route", "bitstream"):
        g["stages"][s].update(ran=False, gates={})
    assert not run(5, g)[0] and not run(8, g)[0]
    assert not run(5, None)[0] and not run(4, {})[0]


def test_the_rtl_stage_needs_a_synthesis_or_an_elaboration(good):
    from dataclasses import replace
    st = replace(MACHINE[2], gates=("stage_rtl",))
    assert exit_check(st, {"gates_base": good})[0]
    g = copy.deepcopy(good)
    g["stages"]["post_synth"].update(ran=False, gates={})
    assert not exit_check(st, {"gates_base": g})[0]
    assert not exit_check(st, {"gates_base": broken(good, "post_synth", "post_synth_analysis_ok")})[0]


def test_a_vivado_record_is_judged_as_before(good):
    """The same record without the vendor key: every missing gate is a failure again."""
    g = copy.deepcopy(good)
    g.pop("vendor")
    for n in (3, 5, 7, 8):
        assert not run(n, g)[0], n


def test_every_unjudged_check_is_named(good):
    rows = not_judged_lines({"gates_base": good, "standards": STD})
    names = {r["check"] for r in rows}
    assert {"cdc_no_critical", "methodology_no_critical", "drc_clean", "power_junction_ok", "STD-CDC-02", "debug build (ILA)"} <= names
    assert all(r["why"] for r in rows) and not names & set(good["gates"])
    assert not_judged_lines({"gates_base": {"stages": {}}}) == []           # a Vivado run has no such list


# ---- the standards rules that read Vivado reports -------------------------------------------------------------------------------------

def test_the_vivado_report_rules_are_not_judged_never_passed(tmp_path, good):
    from flow import standards_check as sc
    d = tmp_path / "d"
    (d / "build" / "base").mkdir(parents=True)
    (d / "rtl").mkdir()
    (d / "rtl" / "a.sv").write_text("module a (input logic MAX10_CLK1_50, output logic [9:0] LEDR); assign LEDR = '0; endmodule\n")
    (d / "build.yaml").write_text("top: a\npart: 10M50DAF484C7G\nboard: de10_lite\nsources: [x]\nconstraints: [y]\n")
    (d / "build" / "base" / "gates.json").write_text(json.dumps(good))
    r = {x["id"]: x["status"] for x in sc.evaluate(d, variant="base", stages=("post_synth",))["rules"] if x["stage"] == "post_synth"}
    assert r and set(r.values()) == {"not_judged"}


# ---- stage 9 ----------------------------------------------------------------------------------------------------------------------------

def test_the_bringup_files_need_no_ila(tmp_path):
    from flow.hw_dry_check import check_design
    (tmp_path / "tests").mkdir()
    (tmp_path / "rtl").mkdir()
    (tmp_path / "tests" / "test_a_hw.py").write_text("import pytest\npytestmark = pytest.mark.hw\ndef test_x(request):\n    request.config.getoption('--hw-port')\n")
    assert not check_design(tmp_path, "uart_no_ila")["ok"]                                    # no guide yet
    (tmp_path / "BRINGUP.md").write_text("# Setup\n# Testing\n# Debug aids\n# If it fails\n")
    assert check_design(tmp_path, "uart_no_ila") == {"ok": True, "problems": []}
    assert any("probes.yaml" in p for p in check_design(tmp_path, "uart")["problems"])          # a Vivado board still needs them


def test_the_transport_says_there_is_no_ila():
    from flow import host_transport as ht
    assert ht.board_transport("de10_lite") == "uart_no_ila" and ht.board_transport("nexys_a7_100t") == "uart" and ht.board_transport("kr260") == "jtag_bus"


def test_the_approval_is_bound_to_the_sof(tmp_path):
    from agent.core.permissions import bitstream_hashes
    b = tmp_path / "build" / "base"
    b.mkdir(parents=True)
    (b / "top.sof").write_bytes(b"sram image")
    assert bitstream_hashes(tmp_path) == {"base/top.sof": hashlib.sha256(b"sram image").hexdigest()}
    (b / "top.sof").write_bytes(b"another")
    assert bitstream_hashes(tmp_path)["base/top.sof"] != hashlib.sha256(b"sram image").hexdigest()


@pytest.mark.parametrize("tool", ["program", "bringup"])
def test_the_board_tools_refuse_on_a_quartus_board(tmp_path, tool):
    from agent.core import tools as T
    from agent.core.session import Session
    r = getattr(T, tool)(Session(design=tmp_path, board="de10_lite"))
    assert not r["ok"] and "not available" in r["output"]


def test_the_stage_page_names_what_was_not_judged(good):
    from agent.graph.review import not_judged_html
    h = not_judged_html([{"check": "cdc_no_critical", "why": "none"}])
    assert "cdc_no_critical" in h and "not judged" in h.lower()
    assert not_judged_html([]) == ""


# ---- the graph's own stage 9 node, on a DE10-Lite run with a scripted flow ------------------------------------------------------------

@pytest.fixture
def rt(monkeypatch, good):
    import uuid

    from agent.core.runner import RunResult
    from agent.graph import run as gr
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)

    class Flow:
        kinds: list[tuple] = []

        def run(self, kind, argv, cwd, env=None, timeout=600):
            self.kinds.append((kind, *[str(a) for a in argv]))
            if kind == "build":
                b = Path(argv[1]) / "build" / argv[2]
                b.mkdir(parents=True, exist_ok=True)
                (b / "top.sof").write_bytes(b"sram image")
            if "--json" in argv and kind == "gates":
                assert "quartus/gates.py" in str(argv[1])
                d = Path(argv[2]).parents[1]
                stamp = sources_sha256([*sorted((d / "rtl").glob("*.sv")), d / "design.sdc"])         # a build of the design as it stands
                Path(argv[argv.index("--json") + 1]).write_text(json.dumps({**good, "sources_sha256": stamp}))
            return RunResult(0, f"{kind}: ok", "", 0.01)

    Flow.kinds = []
    cfg = gr.Config(spec_md=ROOT / "designs" / "t1_dimmer_counter" / "spec.md", name="t352", interview="off", board="de10_lite")
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=Flow())
    d = r.design
    for p, t in {"rtl/t352_top.sv": "module t352_top (input logic MAX10_CLK1_50, output logic [9:0] LEDR);\n  logic q = 1'b0;\n  always_ff @(posedge MAX10_CLK1_50) q <= ~q;\n  assign LEDR = {9'h0, q};\nendmodule\n",
                 "BRINGUP.md": "# Setup\n# Testing\n# Debug aids\n# If it fails\n",
                 "tests/test_a_hw.py": "import pytest\npytestmark = pytest.mark.hw\ndef test_x(request):\n    request.config.getoption('--hw-port')\n"}.items():
        (d / p).parent.mkdir(parents=True, exist_ok=True)
        (d / p).write_text(t)
    rel = d.relative_to(ROOT)
    (d / "build.yaml").write_text(f"top: t352_top\npart: 10M50DAF484C7G\nboard: de10_lite\nsources: [{rel}/rtl/*.sv]\nconstraints: [{rel}/design.sdc]\ngenerics: {{}}\n")
    from agent.core import constraints_sdc as cs
    (d / "design.sdc").write_text(cs.generate_sdc(ROOT / "boards" / "de10_lite", [{"resource": "clk50", "port": "MAX10_CLK1_50"}, {"resource": "ledr", "port": "LEDR"}])["sdc"])
    monkeypatch.setattr(gr, "reverify_built", lambda *a, **k: None)
    monkeypatch.setattr(gr, "_customer_gate", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(gr, "trace_record", lambda *a, **k: {})
    yield r
    shutil.rmtree(runs, ignore_errors=True)


def test_stage_9_stops_at_the_hardware_pause_with_no_debug_build(rt):
    from agent.graph import run as gr
    out = gr.node_gate({"run_id": rt.run_id, "stage": 9, "visits": {"9": 1}, "evidence": {}, "history": []})
    assert out["fails"] == ["hardware: awaiting approval before programming"], out["detail"]
    builds = [k for k in rt.session.runner.kinds if k[0] == "build"]
    assert builds and all(k[-1] == "base" for k in builds) and not [k for k in rt.session.runner.kinds if k[0] in ("bringup", "program")]
    s = gr.summary(rt, {"evidence": out["evidence"], "history": []})
    assert s["vendor"] == "quartus" and s["debug_build"] == "not available" and "cdc_no_critical" in {r["check"] for r in s["not_judged"]}
    assert s["bringup"] is None


def test_an_approved_run_stops_and_says_programming_is_not_available(rt, monkeypatch):
    from agent.graph import run as gr
    monkeypatch.setattr(gr, "hw_authorised", lambda *a, **k: True)
    out = gr.node_gate({"run_id": rt.run_id, "stage": 9, "visits": {"9": 1}, "evidence": {}, "history": []})
    assert "not available" in out["stop"] and not [k for k in rt.session.runner.kinds if k[0] in ("bringup", "program")]


def test_the_vivado_summary_has_no_new_key(rt):
    from agent.graph import run as gr
    assert gr.vendor_summary({"evidence": {"gates_base": {"stages": {}, "gates": {}}}}) == {}


# ---- the paused record (brief 355 C) on this back end ----------------------------------------------------------------------------------

def _pause_graph(rt, monkeypatch, first_fails):
    """The real stage-9 gate node and the real review node on a real checkpointer; the first visit can be made to fail as a repaired visit would have."""
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.graph import END, START, StateGraph

    from agent.core import permissions as P
    from agent.graph import run as gr
    rt.cfg.review = "off"
    rt.policy = P.Policy("ask", {}, "test", run_dir=rt.run_dir)
    n = {"visits": 0}

    def gate(state):
        n["visits"] += 1
        s = {**state, "visits": {"9": n["visits"]}}
        if first_fails and n["visits"] == 1:
            return {"visits": s["visits"], "fails": ["bitstream:assembler_ok"], "fail_gates": ["bitstream_base"]}
        return {"visits": s["visits"], **gr.node_gate(s)}

    g = StateGraph(gr.State)
    g.add_node("gate", gate)
    g.add_node("review", gr.node_review)
    g.add_edge(START, "gate")
    g.add_edge("gate", "review")
    g.add_conditional_edges("review", lambda s: END if s.get("stop") else "gate", {"gate": "gate", END: END})
    g, cfg = g.compile(checkpointer=MemorySaver()), {"configurable": {"thread_id": rt.run_id}}
    g.invoke({"run_id": rt.run_id, "stage": 9, "history": [], "evidence": {}}, cfg)
    snap = g.get_state(cfg)
    return g, cfg, snap, [i.value for t in snap.tasks for i in (t.interrupts or [])]


@pytest.mark.parametrize("docs", ["off", "on"])
@pytest.mark.parametrize("first_fails", [False, True])
def test_a_run_paused_for_approval_records_stage_9_as_passed_pending_and_not_signed_off(rt, monkeypatch, first_fails, docs):
    from agent.core import permissions as P
    from agent.graph import run as gr
    _, _, snap, pending = _pause_graph(rt, monkeypatch, first_fails)
    assert len(pending) == 1 and pending[0]["hardware"] and snap.values["fails"] == [gr.HW_AWAITING]
    assert [h["passed"] for h in snap.values["history"]] == ([False] if first_fails else [])
    rt.cfg.docs = docs
    gr.write_paused_record(rt, snap.values, pending[0])
    s = json.loads((rt.run_dir / "summary.json").read_text())
    assert s["gates_last"][MACHINE[9].name] is True
    assert s["paused"]["approval"] == "pending" and s["stop"] == gr.PAUSE_STOP and s["clean_stop"] is False
    assert s["vendor"] == "quartus" and s["debug_build"] == "not available" and s["not_judged"]
    assert not (rt.run_dir / P.HW_APPROVAL_FILE).exists() and not [k for k in rt.session.runner.kinds if k[0] in ("bringup", "program")]
    if docs == "on":
        assert json.loads((rt.run_dir / "doc.json").read_text())["signed_off"] is False


def test_after_the_approval_the_run_stops_with_nothing_programmed_and_not_signed_off(rt, monkeypatch):
    from langgraph.types import Command

    from agent.graph import run as gr
    g, cfg, _, _ = _pause_graph(rt, monkeypatch, True)
    g.invoke(Command(resume={"decision": "approve", "by": "owner"}), cfg)
    v = g.get_state(cfg).values
    assert "programming this board is not available" in v["stop"] and not [k for k in rt.session.runner.kinds if k[0] in ("bringup", "program")]
    s = gr.summary(rt, v)
    assert s["gates_last"][MACHINE[9].name] is False and s["clean_stop"] is False      # no board result exists, so stage 9 is not complete; the pause's own record said what the build passed
