"""Brief 265: the two lanes of stage 2, the overlap of verification with synthesis, the bitstream acceptance and the bus tool, with no model."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.graph import bus as B
from agent.graph import lanes as L
from agent.graph import run as R
from agent.graph.llm import BudgetExceeded, Meter, Reply

RTL = "module top(input clk, output reg q);\n  always @(posedge clk) q <= ~q & secret_internal_enable_flag;\nendmodule\n"


def make_rt(tmp_path: Path, concurrency: str = "on"):
    d = tmp_path / "d"
    (d / "rtl").mkdir(parents=True)
    (d / "tests").mkdir()
    (d / "spec.yaml").write_text("name: t\ntop: top\nports:\n  - {name: clk, dir: in}\n  - {name: q, dir: out}\nrequirements:\n  - {id: R1, text: toggles}\n  - {id: R2, text: resets}\n")
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    return SimpleNamespace(design=d, run_dir=run_dir, cfg=SimpleNamespace(concurrency=concurrency), bus=None, visit=1, lanes_running=0,
                           session=SimpleNamespace(stage="rtl-design-creation"))


def test_lanes_overlap_and_are_recorded(tmp_path: Path):
    started = {}

    def job(name):
        def go(abort):
            started[name] = time.time()
            time.sleep(0.3)
            return name
        return go

    res = L.run_concurrently({"verification": job("v"), "design": job("d")})
    assert res["verification"]["result"] == "v" and res["design"]["result"] == "d"
    assert L.overlap_s(res["verification"], res["design"]) >= 0.2          # both ran at the same time
    row = L.record(tmp_path, "stage2_visit1", res)
    assert row["wall_s"] < row["sum_of_lanes_s"] and L.read(tmp_path)[0]["phase"] == "stage2_visit1"


def test_a_failing_lane_stops_the_other_lane_between_roles_and_the_run_level_error_wins(tmp_path: Path):
    ran = []

    def design(abort):
        raise R.ReplyTooLong("rtl")

    def verification(abort):
        ran.append("model")
        time.sleep(0.2)
        if not abort.is_set():
            ran.append("tests")                                           # would run if the design lane had not failed
        raise BudgetExceeded("run usd limit 3 reached (3.01)")

    res = L.run_concurrently({"verification": verification, "design": design})
    assert ran == ["model"] or ran == ["model", "tests"]
    err = L.first_error(res)
    assert isinstance(err, BudgetExceeded)                                # a run-level stop is raised first
    only_stage = {"a": {"error": BudgetExceeded("stage turns limit"), "start": 0, "end": 1, "wall_s": 1, "result": None},
                  "b": {"error": R.ReplyTooLong("rtl"), "start": 0, "end": 1, "wall_s": 1, "result": None}}
    assert isinstance(L.first_error(only_stage), R.ReplyTooLong)           # a stage-level stop is not a run stop


def test_stage2_lanes_post_checkpoints_and_run_the_roles_at_once(tmp_path: Path):
    rt = make_rt(tmp_path)
    bus = B.for_runtime(rt)
    seen = {}

    def one(role, reasons):
        seen[role] = time.time()
        time.sleep(0.25)
        if role == "model":
            (rt.design / "model.py").write_text("def step(): pass\n")
        elif role == "tests":
            (rt.design / "tests" / "test_top_rtl.py").write_text("def test_a(): pass\n")
        else:
            (rt.design / "rtl" / "top.sv").write_text(RTL)

    t0 = time.time()
    R.run_stage2_lanes(rt, bus, {"model": None, "tests": None, "rtl": None}, one)
    wall = time.time() - t0
    assert wall < 0.7                                                     # 0.75 s if the three roles had run in turn
    kinds = [r["kind"] for r in bus.read_all()]
    for k in ("spec_frozen", "port_list_frozen", "model_ready", "test_plan_ready", "tests_ready", "rtl_snapshot"):
        assert k in kinds, k
    snap = [r for r in bus.read_all() if r["kind"] == "rtl_snapshot"][0]
    assert snap["fields"]["ports"] == ["clk", "q"] and snap["fields"]["state"] == "written"
    assert rt.lanes_running == 0 and L.read(rt.design)[0]["overlap_s"] >= 0.2
    # the Verifier sees the snapshot exists and its ports, nothing of its text
    assert "secret_internal" not in str([r for r in bus.read("verifier")])


def test_a_lane_error_is_raised_after_both_lanes_end(tmp_path: Path):
    rt = make_rt(tmp_path)
    bus = B.for_runtime(rt)
    ended = []

    def one(role, reasons):
        if role == "rtl":
            time.sleep(0.1)
            raise R.ArmBlocked("no token")
        time.sleep(0.3)
        ended.append(role)

    with pytest.raises(R.ArmBlocked):
        R.run_stage2_lanes(rt, bus, {"model": None, "tests": None, "rtl": None}, one)
    assert "model" in ended                                              # the other lane's current call finished before the error was raised


def test_a_repair_visit_with_only_the_designer_runs_one_lane(tmp_path: Path):
    rt = make_rt(tmp_path)
    bus = B.for_runtime(rt)
    called = []
    R.run_stage2_lanes(rt, bus, {"rtl": ["R1 failed"]}, lambda role, reasons: (called.append((role, reasons)), (rt.design / "rtl" / "top.sv").write_text(RTL)))
    assert called == [("rtl", ["R1 failed"])] and len(L.read(rt.design)[0]["lanes"]) == 1


def test_a_new_snapshot_supersedes_and_a_late_pass_is_not_credited(tmp_path: Path):
    rt = make_rt(tmp_path)
    (rt.design / "rtl" / "top.sv").write_text(RTL)
    s1 = R.bus_gate_snapshot(rt, "sim_ready")
    bus = B.for_runtime(rt)
    R.bus_post(rt, "flow", "verification_started", {}, snapshot=s1)
    (rt.design / "rtl" / "top.sv").write_text(RTL + "// repair\n")
    s2 = R.bus_gate_snapshot(rt, "lint_clean")
    assert s1 != s2 and bus.superseded() == {s1}
    R.bus_gate_results(rt, s1, {"simulate": {"ok": True}}, True)          # the old verification finishes late
    assert bus.verification(s1) == "superseded" and bus.verification(s2) == "none"
    R.bus_gate_results(rt, s2, {"simulate": {"ok": True}}, True)
    assert bus.verification(s2) == "passed"
    ok, fails = R.bus_accept_bitstream(rt, True, [])
    assert ok and not fails and [r for r in bus.read_all() if r["kind"] == "bitstream"][0]["fields"]["verified_snapshot"] == s2


def test_bitstream_refused_without_its_own_verification(tmp_path: Path):
    rt = make_rt(tmp_path)
    (rt.design / "rtl" / "top.sv").write_text(RTL)
    R.bus_gate_snapshot(rt, "sim_ready")
    ok, fails = R.bus_accept_bitstream(rt, True, [])
    assert not ok and "snapshot verification" in fails[0] and "none" in fails[0]
    from agent.graph.stages import MACHINE, classify
    assert classify(MACHINE[9], fails) == "rtl"                          # the failure goes back to stage 2's repair loop
    # concurrency off: nothing changes
    off = make_rt(tmp_path / "off", "off")
    assert R.bus_accept_bitstream(off, True, []) == (True, [])


def test_results_attribute_a_failure_to_the_requirement_it_names_and_drop_a_quoting_replay(tmp_path: Path):
    rt = make_rt(tmp_path)
    (rt.design / "rtl" / "top.sv").write_text(RTL)
    (rt.design / "tests" / "test_top_rtl.py").write_text("async def test_x(dut):\n    assert dut.q.value == expected_from_the_golden_model_x\n")
    snap = R.bus_gate_snapshot(rt, "sim_ready")
    bus = B.for_runtime(rt)
    R.bus_gate_results(rt, snap, {"simulate": {"ok": False, "first_failure": {"test": "test_R2_reset", "message": ["R2: q expected 0"]}}}, False)
    got = [r for r in bus.read_all() if r["kind"] == "results"][-1]
    assert got["fields"]["fails"] == ["R2"] and got["fields"]["all_pass"] is False and "test_R2_reset" in got["fields"]["replay"]
    # a failure message that quotes RTL is posted, and is cut for every role that may not read the RTL
    R.bus_gate_results(rt, snap, {"simulate": {"ok": False, "first_failure": {"test": "t", "message": ["R1 q <= ~q & secret_internal_enable_flag;"]}}}, False)
    got = [r for r in bus.read_all() if r["kind"] == "results"][-1]
    assert got["fields"]["fails"] == ["R1"] and "secret_internal" in got["fields"]["replay"]
    assert "replay" not in bus.read("verifier", kind="results")[-1]["fields"] and "replay" not in bus.read("modeller", kind="results")[-1]["fields"]
    assert bus.summary()["wall_breaches"] == 0


def test_overlap_job_uses_the_build_only_when_verification_passes(tmp_path: Path):
    rt = make_rt(tmp_path)
    (rt.design / "rtl" / "top.sv").write_text(RTL)
    snap = R.bus_gate_snapshot(rt, "sim_ready")
    gate = threading.Event()

    def build():
        gate.wait(2)
        return {"gates": {"stages": {"post_synth": {"utilization": {"lut": {"used": 7}, "ff": 3}, "timing": {"wns_ns": 1.5}}}}}

    ev = {"lint": {"ok": True}, "simulate": {"ok": True}}
    job = R.OverlapJob(rt, build, snap)
    t0 = time.time()
    threading.Timer(0.2, gate.set).start()
    assert job.result()["gates"]["stages"]["post_synth"]["timing"]["wns_ns"] == 1.5 and time.time() - t0 >= 0.15
    assert R.bus_gate_nums(job.res["gates"]) == {"lut": 7, "ff": 3, "wns_ns": 1.5}
    # not started when the simulation failed, when there is no snapshot, or when the run builds nothing
    assert R.bus_gate_overlap(rt, snap, {"lint": {"ok": True}, "simulate": {"ok": False}}, False) is None
    assert R.bus_gate_overlap(rt, None, ev, False) is None and R.bus_gate_overlap(rt, snap, ev, True) is None


def test_reverify_runs_while_the_stage_builds_and_fails_the_stage_on_a_failing_snapshot(tmp_path: Path, monkeypatch):
    rt = make_rt(tmp_path)
    (rt.design / "rtl" / "top.sv").write_text(RTL)
    R.bus_gate_snapshot(rt, "sim_ready")
    (rt.design / "rtl" / "top.sv").write_text(RTL + "// timing closure pipelined something\n")      # the closure loop changed the RTL after stage 2
    monkeypatch.setattr(R, "simulate_gate", lambda session, d=None: (time.sleep(0.2), {"ok": False, "first_failure": None, "text": "R1 mismatch"})[1])
    monkeypatch.setattr(R, "MACHINE", R.MACHINE)
    job = R.bus_reverify_start(rt, 5)
    assert job is not None
    detail: list[str] = []
    ok, fails = R.bus_reverify_finish(rt, job, True, [], detail)
    assert not ok and "snapshot verification" in fails[0] and detail
    bus = B.for_runtime(rt)
    assert bus.verification(job.snap) == "failed"
    assert R.bus_reverify_start(rt, 2) is None and R.bus_reverify_start(make_rt(tmp_path / "x", "off"), 5) is None      # stage 2 and concurrency off: nothing
    assert R.bus_reverify_start(rt, 5) is None                                                       # already verified (failed counts as verified): not run again


def test_meter_counts_are_exact_under_two_threads_and_reserve_is_per_thread():
    m = Meter({"turns": 1e9, "usd": 1e9, "seconds": 1e9})
    r = Reply(text="", tool_calls=[], prompt_tokens=1, completion_tokens=1, cost=0.001) if "cost" in Reply.__dataclass_fields__ else None
    assert r is not None

    def work():
        for _ in range(500):
            m.add(r)
            m.add_turns(1, 2)

    ts = [threading.Thread(target=work) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert m.run["turns"] == 4000 and m.run["tokens"] == 4 * 500 * 2 + 4 * 500 * 2
    m.reserved = 35
    seen = {}
    t = threading.Thread(target=lambda: seen.update(other=m.reserved))
    t.start()
    t.join()
    assert seen["other"] == 0 and m.reserved == 35


def test_bus_tool_through_the_jail(tmp_path: Path):
    from agent.core.registry import TOOLS, dispatch
    from agent.core import tools as _t  # noqa: F401
    from agent.core.security import PathJail
    from agent.core.session import Session
    from agent.graph.roles import RoleJail, role_session
    rt = make_rt(tmp_path)
    (rt.design / "rtl" / "top.sv").write_text(RTL)
    base = Session(design=rt.design, jail=PathJail(rt.design, ()))
    base.audit = SimpleNamespace(log=lambda *a, **k: None, records=[])
    bus = B.for_runtime(rt)
    R.bus_gate_snapshot(rt, "sim_ready")
    ver = role_session(base, "tests")
    des = role_session(base, "rtl")
    assert "bus" in TOOLS and "bus" in R.FLOW_TOOLS
    r = dispatch(ver, "bus", {"action": "read"})
    assert r["ok"] and "rtl_snapshot" in r["output"] and "secret_internal" not in r["output"]
    r = dispatch(des, "bus", {"action": "post_note", "to": "verifier", "text": "is R2 a synchronous reset?"})
    assert r["ok"]
    assert "is R2 a synchronous reset?" in dispatch(ver, "bus", {"action": "read", "kind": "note"})["output"]
    assert "is R2" not in dispatch(role_session(base, "model"), "bus", {"action": "read", "kind": "note"})["output"]
    r = dispatch(des, "bus", {"action": "post_note", "to": "verifier", "text": "always @(posedge clk) q <= ~q & secret_internal_enable_flag;"})
    assert not r["ok"] and "refused" in r["output"]
    r = dispatch(ver, "bus", {"action": "wait", "kind": "bitstream", "timeout_s": 1})
    assert r["ok"] and "no bitstream checkpoint within 1 s" in r["output"]
    assert bus.summary()["wall_breaches"] == 0


def test_role_run_offers_the_bus_only_with_concurrency_on(monkeypatch, tmp_path: Path):
    from agent.graph.stages import MACHINE
    assert "bus" not in R.role_allowed("tests", 2) and all("bus" not in st.tools for st in MACHINE)       # the stage tool lists, and so the request goldens, are unchanged
    seen = {}
    monkeypatch.setattr(R, "run_subagent", lambda rt, role, prompt, allowed, repair: seen.update(allowed=allowed) or {})
    for mode in ("on", "off"):
        rt = SimpleNamespace(cfg=SimpleNamespace(concurrency=mode, verif_level="V2", skill_routing="off", arms=()), session=SimpleNamespace(stage="rtl-design-creation"),
                             meter=SimpleNamespace(reserved=0, check=lambda: None), budget_notes=[])
        R.run_role(rt, "tests", "p", R.role_allowed("tests", 2), False)
        assert ("bus" in seen["allowed"]) == (mode == "on")


def test_cli_flag_and_config_roundtrip():
    from agent.__main__ import build_parser, config_from_json
    a = build_parser().parse_args(["run", "x.md", "--concurrency", "on"])
    assert a.concurrency == "on" and build_parser().parse_args(["run", "x.md"]).concurrency == "off"
    cfg = config_from_json({"spec_md": "x.md", "name": "n", "board": "nexys_a7_100t", "interview": "off", "review": "off", "model": "m", "concurrency": "on"})
    assert cfg.concurrency == "on"


# --- node_work end to end, every model call caught at run_subagent (the pattern of test_255) ---------------------------------------------------------------

def _graph_rt(monkeypatch, concurrency: str):
    import uuid
    from agent.core.runner import RunResult
    from agent.core.session import ROOT
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(R, "RUNS", runs)

    class OkRunner:
        def run(self, kind, argv, cwd, env=None, timeout=600):
            return RunResult(0, f"{kind}: ok", "", 0.0)
    cfg = R.Config(spec_md=ROOT / "designs" / "t1_dimmer_counter" / "spec.md", name="t1_dimmer_counter", interview="off", concurrency=concurrency)
    rt = R.new_runtime(cfg, lambda *a, **k: None, runner=OkRunner())
    from flow import architecture as am
    monkeypatch.setattr(am, "approval_status", lambda d: (True, ""))
    return rt, runs


def _run_stage2(monkeypatch, concurrency: str):
    import shutil
    rt, runs = _graph_rt(monkeypatch, concurrency)
    seen: list[tuple[str, bool, str]] = []
    spans: dict[str, tuple[float, float]] = {}

    def fake(rt_, role, prompt, allowed=(), repair=False):
        t0 = time.time()
        time.sleep(0.3)
        d = rt_.design
        if role == "model":
            (d / "model.py").write_text("x = 1\n")
        elif role == "tests":
            (d / "tests").mkdir(exist_ok=True)
            (d / "tests" / "test_t1_dimmer_counter_rtl.py").write_text("def test_x(): pass\n")
        else:
            (d / "rtl").mkdir(exist_ok=True)
            (d / "rtl" / "a.sv").write_text("module a; endmodule\n")
        seen.append((role, repair, prompt, tuple(allowed)))
        spans.setdefault(role, (t0, time.time()))
        return {}
    monkeypatch.setattr(R, "run_subagent", fake)
    from flow import verif_gates
    monkeypatch.setattr(verif_gates, "static_check", lambda d, level: [])
    try:
        t0 = time.time()
        R.node_work({"run_id": rt.run_id, "stage": 2, "visits": {}})
        return seen, spans, time.time() - t0, {r["kind"] for r in B.Bus(rt.design).read_all()}, rt
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_node_work_with_concurrency_makes_the_same_calls_in_two_lanes(monkeypatch):
    seq, seq_spans, _, _, _ = _run_stage2(monkeypatch, "off")
    con, con_spans, _, kinds, rt = _run_stage2(monkeypatch, "on")
    # the same roles, the same prompts (no prompt text changes), the only difference is the bus tool on the tests and the other roles' tool lists
    import re
    norm = lambda p: re.sub(r"runs/_pytest_[0-9a-f]+/[0-9a-z-]+/", "runs/X/", p)       # noqa: E731  (the two runs have their own folders)
    assert sorted((r, rep, norm(p)) for r, rep, p, _ in seq) == sorted((r, rep, norm(p)) for r, rep, p, _ in con)
    assert all("bus" not in a for *_, a in seq) and all("bus" in a for *_, a in con)
    assert [r for r, *_ in seq] == ["model", "tests", "rtl"]
    # the Designer's call overlapped the Modeller's and the Verifier's, and nothing overlapped with the switch off. The spans show it, not the
    # wall time: with the pinned bank its checks before each call take longer than the planted calls (brief 406)
    assert seq_spans["model"][1] <= seq_spans["tests"][0] and seq_spans["tests"][1] <= seq_spans["rtl"][0]
    assert con_spans["rtl"][0] < con_spans["tests"][1] and con_spans["model"][0] < con_spans["rtl"][1]
    assert kinds >= {"spec_frozen", "model_ready", "tests_ready", "rtl_snapshot"}


def test_bus_tool_over_the_real_mcp_server_process(wd) -> None:
    """The Claude Code arm's tool server is a separate process: a note posted through it is on the bus the run reads, filtered for the role that asks."""
    import os
    import sys
    import anyio
    import pytest as _pytest
    from mcp import Client
    from mcp.client.stdio import StdioServerParameters, get_default_environment
    from agent import access
    from agent.core.session import ROOT
    key = os.environ.get("FDA_ACCESS_KEY") or access.read_dotenv(access.ENV_FILE)
    if access.load_entries(None) is not None and not key:
        _pytest.skip("access gate armed and no FDA_ACCESS_KEY here")
    env = {**get_default_environment(), **({"FDA_ACCESS_KEY": key} if key else {}),
           **{k: v for k, v in os.environ.items() if k in ("FDA_ALLOW_HOST_SANDBOX", "FDA_KNOWLEDGE")}}      # brief 374: without the image the server stops
    (wd / "rtl").mkdir(exist_ok=True)
    (wd / "rtl" / "top.sv").write_text(RTL)

    async def go(role, calls):
        params = StdioServerParameters(command=sys.executable, cwd=str(ROOT), env=env,
                                       args=["-m", "agent.mcp_server", "--by-hand", "--design", str(wd), "--role", role, "--stage", "rtl-design-creation", "--tools", "bus,read_file"])
        async with Client(params) as c:
            names = [t.name for t in (await c.list_tools()).tools]
            return names, [await c.call_tool("bus", a) for a in calls]
    names, rs = anyio.run(go, "rtl", [{"action": "post_note", "to": "verifier", "text": "is R2 synchronous?"}])
    assert names == ["bus", "read_file"] and not rs[0].is_error
    _, rs = anyio.run(go, "tests", [{"action": "read", "kind": "note"}])
    assert "is R2 synchronous?" in rs[0].content[0].text
    _, rs = anyio.run(go, "model", [{"action": "read", "kind": "note"}])
    assert "is R2" not in rs[0].content[0].text
    assert B.Bus(wd).summary()["notes"] == 1
