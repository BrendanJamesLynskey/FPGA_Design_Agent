"""Brief 355 A: the Icarus cross-check of a bench the first simulator has passed on every seed runs inside its time budget. Out of time is not a mismatch: with at
least one seed complete and none failing the cross-check passes and is recorded as partial (which seeds ran, which did not), with none complete the gate fails as a time
limit for the tests role. A failing seed, a failing test inside the seed that was cut, and a stalled bench still fail. Written before the code (committed failing first)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from agent.core import tools as tl
from agent.core.runner import LocalRunner, RunResult
from agent.core.session import ROOT, Session
from agent.graph import repair, run as gr
from agent.graph import repair_memory as rm
from agent.graph.stages import MACHINE, classify, exit_check, route_failure
from agent.tests.conftest import FakeRunner

SEEDS = [1, 2, 3, 4]


def unit(seed, ok=True, module="bench"):
    u = {"name": "t1", "test_module": module, "testcase": None, "seed": seed}
    return [{"event": "start", "unit": u}, *([] if ok is None else [{"event": "end", "unit": u, "ok": ok}])]


def hang(**kw):
    return {"limit_s": 600.0, "reason": "cap", "wall_s": 600.4, "test": {"name": "bench.t", "index": 3, "of": 16}, "sim_time_ns": 40.0, "sim_time_advancing": True,
            "quiet_s": 5.0, "longest_quiet_s": 15.0, "failed": [], "failed_text": "", "tail": "log tail", **kw}


def test_a_hang_record_after_pytests_progress_dots_is_read():
    """As 333's press classifier printed it: six passed seeds, then the record on the same line. It was not recognised, so the gate said only "simulate not passing"."""
    assert tl._parse_hang("......FDA_HANG " + json.dumps(hang()) + "\n")["reason"] == "cap"


class JournalRunner(FakeRunner):
    """Stands in for both simulators: writes the per-run journal and the seeded results the real bench writes, then returns the watchdog's result."""

    def __init__(self, second, result, first=None):
        super().__init__()
        self.rows = {"verilator": first if first is not None else [r for s in SEEDS for r in unit(s)], "icarus": second}
        self.result, self.sims = {"verilator": RunResult(0, "4 passed", "", 9.0), "icarus": result}, []

    def run(self, kind, argv, cwd, env=None, timeout=600):
        if kind != "simulate":
            return super().run(kind, argv, cwd, env, timeout)
        sim = env["SIM"]
        self.sims.append(sim)
        j = Path(cwd) / env["FDA_SIM_JOURNAL"]
        j.parent.mkdir(parents=True, exist_ok=True)
        j.write_text("".join(json.dumps(r) + "\n" for r in self.rows[sim]))
        for r in self.rows[sim]:
            if r["event"] == "end":
                f = Path(cwd) / env["FDA_SIM_RESULTS_DIR"] / f"seed{r['unit']['seed'] or 1}" / "results.xml"
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(f"<!-- {sim} -->")
        return self.result[sim]


def capped(**kw):
    return RunResult(124, "FDA_HANG " + json.dumps(hang(**kw)) + "\n", "", 600.4)


@pytest.fixture()
def both(monkeypatch):
    monkeypatch.setattr(tl, "available_sims", lambda: ("icarus", "verilator"))


def gate(session, second, result, first=None):
    session.runner = JournalRunner(second, result, first)
    return gr.simulate_gate(session)


def seeds_on_disk(session):
    d = session.design / "build" / "verif" / "sim"
    return {int(p.parent.name[4:]): p.read_text() for p in d.glob("seed*/results.xml")}


# --- partial ------------------------------------------------------------------------------------------------------------------------------------

def test_a_cut_cross_check_with_passing_seeds_is_partial_and_passes(session, both):
    g = gate(session, [*unit(1), *unit(2), *unit(3, None)], capped())
    cc = g["cross_check"]
    assert g["ok"] and cc["status"] == "partial"
    assert cc["seeds_done"] == [1, 2] and cc["seeds_not_done"] == [3, 4] and cc["limit_s"] == 600 and cc["in_progress"]["seed"] == 3
    assert "partial" in g["sim"] and g["sim"] != "verilator+icarus"                      # never written as a full pass
    assert "PARTIAL" in g["text"] and "1, 2" in g["text"] and "3, 4" in g["text"]
    assert json.loads((session.design / "build/verif/cross_check.json").read_text())["status"] == "partial"
    assert set(seeds_on_disk(session)) == set(SEEDS) and all("verilator" in v for v in seeds_on_disk(session).values())   # the V2 gate still reads every seed
    assert exit_check(MACHINE[2], {"simulate": g})[1].count("simulate not passing") == 0


def test_a_full_cross_check_is_recorded_as_full(session, both):
    g = gate(session, [r for s in SEEDS for r in unit(s)], RunResult(0, "4 passed", "", 40.0))
    assert g["ok"] and g["sim"] == "verilator+icarus" and g["cross_check"]["status"] == "full" and g["cross_check"]["seeds_not_done"] == []


def test_a_seed_counts_only_when_every_run_of_it_finished(session, both):
    first = [r for s in SEEDS for m in ("directed", "random") for r in unit(s, module=m)]
    g = gate(session, [*unit(1, module="directed"), *unit(1, module="random"), *unit(2, module="directed"), *unit(2, None, "random")], capped(), first)
    assert g["ok"] and g["cross_check"]["seeds_done"] == [1] and g["cross_check"]["seeds_not_done"] == [2, 3, 4]


# --- what must still fail ----------------------------------------------------------------------------------------------------------------------------

def test_a_failing_seed_fails_the_gate(session, both):
    g = gate(session, unit(1, False), RunResult(1, "___ test_y ___\nE   AssertionError: icarus only\n", "", 40.0))
    assert not g["ok"] and g["sim"] == "icarus (cross-check)" and "icarus only" in g["text"] and g.get("kind") != "time_limit"


def test_a_failed_run_in_the_journal_is_never_hidden_by_the_cap(session, both):
    g = gate(session, [*unit(1), *unit(2, False), *unit(3, None)], capped())
    assert not g["ok"] and g.get("kind") != "time_limit" and repair.stage2_owners({"lint": {"ok": True}, "contract": {"ok": True}, "simulate": g})[0].get("rtl")


def test_a_test_that_already_failed_inside_the_seed_that_was_cut_fails_the_gate(session, both):
    g = gate(session, [*unit(1), *unit(2, None)], capped(failed=["bench.test_led"], failed_text="bench.test_led failed\nAssertionError: led 1 != 0"))
    assert not g["ok"] and g["first_failure"]["test"] == "bench.test_led" and "led 1 != 0" in g["text"] and g.get("kind") != "time_limit"
    g = gate(session, unit(1, None), capped(failed=["bench.test_led"], failed_text="AssertionError"))      # also with no seed complete: a mismatch, not a limit
    assert not g["ok"] and g.get("kind") != "time_limit"


def test_a_stall_fails_as_a_hang_whatever_finished_before_it(session, both):
    g = gate(session, [*unit(1), *unit(2), *unit(3, None)], capped(reason="stalled", quiet_s=300.0))
    assert not g["ok"] and g.get("kind") != "time_limit" and "stopped advancing" in g["text"]


def test_the_cap_landing_on_a_quiet_simulation_is_not_read_as_out_of_time(session, both):
    """The cap can arrive before the 300 s stall stop does. A silence much longer than any this bench has shown is judged a hang, not a slow bench."""
    g = gate(session, [*unit(1), *unit(2), *unit(3, None)], capped(quiet_s=200.0, longest_quiet_s=20.0))
    assert not g["ok"] and g.get("kind") != "time_limit"
    g = gate(session, [*unit(1), *unit(2), *unit(3, None)], capped(quiet_s=60.0, longest_quiet_s=50.0))       # a bench with long quiet tests
    assert g["ok"] and g["cross_check"]["in_progress"]["quiet_s"] == 60.0
    g = gate(session, unit(1, None), capped(quiet_s=200.0, longest_quiet_s=20.0))      # no seed done, no stall stop: it fails either way, and never as the RTL's
    assert not g["ok"] and g["kind"] == "time_limit"


def test_a_run_made_twice_must_finish_twice(session, both):
    first = [*unit(1), *unit(1), *unit(2)]
    g = gate(session, unit(1), capped(), first)
    assert not g["ok"] and g["kind"] == "time_limit"


def test_the_first_simulators_cap_is_unchanged(session, both, monkeypatch):
    session.runner = r = JournalRunner([], RunResult(0, "", "", 1.0), first=[*unit(1), *unit(2, None)])
    r.result["verilator"] = capped()
    g = gr.simulate_gate(session)
    assert not g["ok"] and r.sims == ["verilator"] and "cross_check" not in g and g.get("kind") != "time_limit"
    monkeypatch.setattr(tl, "available_sims", lambda: ("icarus",))       # Icarus alone is the first simulator: no partial pass either
    session.runner = JournalRunner([*unit(1), *unit(2, None)], capped())
    g = gr.simulate_gate(session)
    assert not g["ok"] and "cross_check" not in g and g.get("kind") != "time_limit"


# --- no seed complete: a time limit for the tests role --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("second, first", [(unit(1, None), None), ([], []), ([], None)])
def test_no_seed_complete_is_a_time_limit_for_the_tests_role(session, both, second, first):
    g = gate(session, second, capped(), first)
    assert not g["ok"] and g["kind"] == "time_limit" and g["first_failure"] is None
    assert "time limit" in g["text"] and "not a mismatch" in g["text"]
    ev = {"lint": {"ok": True}, "contract": {"ok": True}, "simulate": g, "verif": {"reached": "V2"}, "verif_level": "V2"}
    owners, sig = repair.stage2_owners(ev)
    assert list(owners) == ["tests"] and "time limit" in owners["tests"][0] and sig.startswith("tests:sim")
    owners, _ = repair.stage2_owners(ev, repeat=3)
    assert list(owners) == ["tests"]                                                       # a repeat does not hand it to the RTL or the model
    fails = [f for f in exit_check(MACHINE[2], ev)[1] if f.startswith("simulate")]
    assert len(fails) == 1 and "time limit" in fails[0] and "not a mismatch" in fails[0]
    assert route_failure(MACHINE[2], classify(MACHINE[2], fails)) == 2
    assert rm.sim_keys(g)[0]["finding_id"] == "SIM-TIME-LIMIT"


# --- the record ---------------------------------------------------------------------------------------------------------------------------------------------

def test_the_partial_cross_check_reaches_the_trace_and_the_gate_output(tmp_path):
    class Rt:
        run_dir = tmp_path
        class session:
            stage = "rtl-design-creation"
    detail: list[str] = []
    cc = {"status": "partial", "sim": "icarus", "seeds_done": [1], "seeds_not_done": [2], "limit_s": 600, "wall_s": 600.4, "in_progress": None}
    gr.note_cross_check(Rt, {"simulate": {"ok": True, "cross_check": cc}}, detail)
    ev = [json.loads(x) for x in (tmp_path / "trace.jsonl").read_text().splitlines()]
    assert ev[-1]["event"] == "sim_cross_check" and ev[-1]["status"] == "partial" and ev[-1]["seeds_not_done"] == [2]
    assert len(detail) == 1 and "PARTIAL" in detail[0]
    gr.note_cross_check(Rt, {"simulate": {"ok": True, "cross_check": {**cc, "status": "full", "seeds_done": [1, 2], "seeds_not_done": []}}}, detail)
    assert len(detail) == 1                                                                 # a full pass adds no line
    rows = gr.gate_rows(MACHINE[2], {"simulate": {"ok": True, "cross_check": cc}})
    assert any(g == "simulate" and ok and "PARTIAL" in note for g, ok, note in rows) and all(note == "" for g, _, note in rows if g != "simulate")


# --- the real watchdog and simulator --------------------------------------------------------------------------------------------------------------------

RTL = "module cnt(input logic clk, input logic rst, output logic [15:0] q);\nalways_ff @(posedge clk) if (rst) q <= 0; else q <= q + 1;\nendmodule\n"
BENCH = '''
import os, random, time
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

SLOW, FAULT, STALL = os.environ.get("SECOND") == "1", os.environ.get("FAULT"), os.environ.get("STALL")

@cocotb.test()
async def test_count_random(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value = 1
    await RisingEdge(dut.clk); await RisingEdge(dut.clk)
    dut.rst.value = 0
    for i in range(12):
        for _ in range(random.randint(5, 9)):
            await RisingEdge(dut.clk)
        if SLOW:
            time.sleep(float(os.environ.get("PAD", "0.5")))       # wall time only: simulation time goes on advancing
        cocotb.log.info("step %d", i)
        if SLOW and STALL and int(os.environ["COCOTB_RANDOM_SEED"]) == int(STALL):
            time.sleep(300)
    if SLOW and FAULT and int(os.environ["COCOTB_RANDOM_SEED"]) == int(FAULT):
        assert int(dut.q.value) < 0, "seeded fault, second simulator only"
'''
ENTRY = '''
import sys
from pathlib import Path
import pytest
D = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(D.parents[1]))
from flow import cocotb_run

@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_rtl(seed):
    cocotb_run.run("b355a_cnt", "cnt", [D / "rtl" / "cnt.sv"], "cnt_bench", D / "tests", seed=seed)
'''


class TwoSims(LocalRunner):
    """The first simulator is Icarus with the padding off, the second Icarus with it on: one installed simulator is enough for the test."""

    def __init__(self, **env):
        self.env = env

    def run(self, kind, argv, cwd, env=None, timeout=600):
        if kind == "simulate":
            env = {**env, "SIM": "icarus", "COCOTB_ANSI_OUTPUT": "0", **({"SECOND": "1", **self.env} if env["SIM"] == "icarus" else {})}
        return super().run(kind, argv, cwd, env, timeout)


@pytest.fixture()
def counter(session, both, monkeypatch):
    if shutil.which("iverilog") is None:
        pytest.skip("needs Icarus")
    d, root = session.design, session.root
    (root / "flow").unlink()                              # a real copy, not the link: cocotb_run finds its root from its own path, and the watchdog reads <root>/build
    shutil.copytree(ROOT / "flow", root / "flow", ignore=shutil.ignore_patterns("tests", "__pycache__", "build"))
    for p in (d / "rtl", d / "tests", d / "verif"):
        shutil.rmtree(p, ignore_errors=True)
        p.mkdir()
    (d / "rtl" / "cnt.sv").write_text(RTL)
    (d / "tests" / "cnt_bench.py").write_text(BENCH)
    (d / "tests" / "test_cnt_rtl.py").write_text(ENTRY)
    monkeypatch.setattr(tl, "sim_wall_cap", lambda coverage=False: 22)
    monkeypatch.setattr(tl, "_import_check_tests", lambda s: None)
    return session


def test_real_a_bench_padded_past_the_budget_is_partial(counter):
    counter.runner = TwoSims(PAD="0.7")
    g = gr.simulate_gate(counter)
    cc = g["cross_check"]
    assert g["ok"] and cc["status"] == "partial" and cc["seeds_done"] and cc["seeds_done"][0] == 1 and 4 in cc["seeds_not_done"], g


def test_real_a_fault_only_the_second_simulator_shows_in_seed_1_fails(counter):
    counter.runner = TwoSims(PAD="0.7", FAULT="1")
    g = gr.simulate_gate(counter)
    assert not g["ok"] and "seeded fault" in json.dumps([g["first_failure"], g["text"]]) and g.get("kind") != "time_limit", g


def test_real_a_stalled_bench_fails(counter, monkeypatch):
    monkeypatch.setattr(tl, "SIM_STALL_S", 8)
    monkeypatch.setattr(tl, "sim_wall_cap", lambda coverage=False: 60)
    counter.runner = TwoSims(PAD="0.1", STALL="3")
    g = gr.simulate_gate(counter)
    assert not g["ok"] and g.get("kind") != "time_limit" and "stopped advancing" in g["text"], g


def test_real_no_seed_in_the_budget_is_a_time_limit(counter):
    counter.runner = TwoSims(PAD="3")
    g = gr.simulate_gate(counter)
    assert not g["ok"] and g["kind"] == "time_limit" and g["cross_check"]["seeds_done"] == [], g
