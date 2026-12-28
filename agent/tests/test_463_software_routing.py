"""Brief 463: a failure of a design with a supplied soft processor reaches the role that can mend it, with what that role needs to know.

The simulator's output is replayed from a run's stored logs (``fixtures/463_run1c.json``) or written here; the simulate tool, the simulation gate and
the repair router are the real ones. No simulator, no Vivado, no model."""

from __future__ import annotations

import json
import re
import shutil
import uuid
from pathlib import Path

import pytest
import yaml

from agent.core import tools as tl
from agent.core.runner import RunResult
from agent.core.security import SecurityError
from agent.core.session import ROOT, Session
from agent.graph import repair, stages, visit_cost
from agent.graph import run as gr
from agent.graph.roles import RoleJail, role_inputs
from agent.tests.conftest import FakeRunner
from flow import sim_watchdog, verif_gates
from flow.softcpu import agent as soc_agent
from flow.softcpu import config as C

STORED = json.loads((Path(__file__).parent / "fixtures" / "463_run1c.json").read_text())
NAMES = ["BAUD_DIV_CYCLES", "HEARTBEAT_CYCLES", "MS_CYCLES"]
FAILED_CHECK = """F
=================================== FAILURES ===================================
E   AssertionError: console: the cocotb run failed. From build/sim/console/sim.log:
E     AssertionError: change 1 at 101267, expected 100012
=========================== short test summary info ============================
FAILED runs/x/tests/test_console_rtl.py::test_console[1]
1 failed in 9.1s
"""


class Sims(FakeRunner):
    """The simulate steps by what is run (the design's bench in one simulator or the other, or the known-good program), whatever their order."""

    def __init__(self, verilator=(0, "1 passed"), icarus=(0, "1 passed"), selftest=(0, "SELFTEST passed\n")):
        super().__init__()
        self.out, self.asked = {"verilator": verilator, "icarus": icarus, "selftest": selftest}, []

    def run(self, kind, argv, cwd, env=None, timeout=600):
        if kind != "simulate":
            return super().run(kind, argv, cwd, env, timeout)
        what = "selftest" if any("selftest" in str(a) for a in argv) else (env or {}).get("SIM")
        self.asked.append((what, argv))
        rc, text = self.out[what]
        return RunResult(rc, text, "", 1.0)


@pytest.fixture()
def make(monkeypatch):
    base = ROOT / "runs" / f"_pytest_463_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(tl, "available_sims", lambda: ("icarus", "verilator"))
    monkeypatch.setattr(soc_agent, "prepare_sim", lambda d, r: {"ok": True})

    def one(soc: dict | None = {}, spec_md: str = "A console.\n") -> Path:      # noqa: B006 (never changed)
        d = base / "console"
        shutil.rmtree(base, ignore_errors=True)
        for f, text in {"spec.md": spec_md, "spec.yaml": "title: console\n", "model.py": "x = 1\n", "rtl/top.sv": "module top; endmodule\n",
                        "tests/test_console_rtl.py": "def test_console():\n    assert True\n", "fw/main.c": "int main(void) { return 0; }\n",
                        "design.xdc": "\n"}.items():
            (d / f).parent.mkdir(parents=True, exist_ok=True)
            (d / f).write_text(text)
        rel = d.relative_to(ROOT).as_posix()
        cfg = {"top": "top", "part": "xc7a100tcsg324-1", "sources": [f"{rel}/rtl/*.sv"], "constraints": [f"{rel}/design.xdc"]}
        if soc is not None:
            cfg.update(soc=soc, firmware={"sources": [f"{rel}/fw/main.c"]})
        (d / "build.yaml").write_text(yaml.safe_dump(cfg))
        return d

    yield one
    shutil.rmtree(base, ignore_errors=True)


def route(d: Path, repeat: int = 0, **sims):
    """(owners with what each is told, the simulation's evidence, the runner): one failed stage-2 visit through the gate and the router."""
    s = Session(design=d, root=ROOT, runner=Sims(**sims))
    sim = gr.simulate_gate(s)
    seeds = {"pass": False, "value": 0, "threshold": ">= 1", "why": verif_gates.no_seeds_hint(d / "build" / "verif" / "sim")}
    ev = {"lint": {"ok": True}, "contract": {"ok": True}, "simulate": sim,
          "verif": {"reached": "V1", "first_failed": "V2", "stages": {"V2": {"checks": {"seeds_run": seeds}}}}}
    owners, sig = repair.stage2_owners(ev, repeat=repeat)
    return {r: "\n".join(t) for r, t in owners.items()}, sim, s.runner, sig


# ---- the three failures of the stored run -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("visit", ["visit1", "visit2"])
def test_a_parameter_the_top_does_not_have_goes_to_the_benchs_writer(make, visit):
    v = STORED[visit]
    owners, sim, _, _ = route(make(), verilator=(1, v["verilator"]), icarus=(1, v["icarus"]))
    assert list(owners) == ["tests"] and all(n in owners["tests"] for n in NAMES), owners


@pytest.mark.parametrize("visit", ["visit3", "visit4", "visit5"])
def test_a_cut_simulation_goes_to_the_benchs_writer_alone_with_what_it_had_seen(make, visit):
    owners, sim, _, _ = route(make(), verilator=(124, STORED[visit]))
    assert list(owners) == ["tests"] and sim["kind"] == "time_limit", (list(owners), sim.get("kind"))
    told = owners["tests"]
    assert "1500 s" in told and "test 15 of 16" in told, told
    failed = json.loads(STORED[visit].split("FDA_HANG ", 1)[1].splitlines()[0])["failed"]
    assert len(failed) == 13 and all(t.rsplit(".", 1)[-1] in told for t in failed)
    assert "no seeded results" not in told, told                          # the bench did go through the flow: this sent its writer the wrong way
    assert "time_limit" == repair.sim_owner(sim)[1]


@pytest.mark.parametrize("which,owner", [("selftest_passes", "firmware"), ("selftest_fails", "rtl")])
@pytest.mark.parametrize("where", ["both simulators", "the second one only"])
def test_a_failed_check_goes_where_the_known_good_program_points(make, which, owner, where):
    st = (0, "SELFTEST passed\n") if owner == "firmware" else (1, "SELFTEST failed: AssertionError: LED is 0\n")
    check = FAILED_CHECK.replace("=== FAIL", "".join(f"line {i} of a long log\n" for i in range(400)) + "=== FAIL")       # what a real log's length does to its head
    first = (1, check) if where == "both simulators" else (0, "1 passed")
    owners, sim, _, _ = route(make(), verilator=first, icarus=(1, check), selftest=st)
    assert [r for r in owners if r != "tests"] == [owner], owners
    assert "change 1 at 101267, expected 100012" in owners[owner]
    assert f"A known-good program {'passes' if owner == 'firmware' else 'fails'} on this RTL" in owners[owner], owners[owner]


# ---- what the rule cannot tell --------------------------------------------------------------------------------------------------------------

def test_without_a_verdict_of_the_known_good_program_both_writers_are_asked_and_told_so(make):
    owners, _, _, _ = route(make(), verilator=(1, FAILED_CHECK), icarus=(1, FAILED_CHECK), selftest=(2, "SELFTEST not run: no program\n"))
    assert {"firmware", "rtl"} <= set(owners), owners
    assert all("did not run" in owners[r] for r in ("firmware", "rtl")), owners


@pytest.mark.parametrize("st,first,other", [((0, "SELFTEST passed\n"), "firmware", "rtl"), ((1, "SELFTEST failed: x\n"), "rtl", "firmware")])
def test_the_same_failure_after_a_repair_reaches_the_other_writer_too(make, st, first, other):
    sims = {"verilator": (1, FAILED_CHECK), "icarus": (1, FAILED_CHECK), "selftest": st}
    _, _, _, sig0 = route(make(), **sims)
    owners, _, _, sig1 = route(make(), repeat=1, **sims)
    assert {first, other, "tests"} <= set(owners) and "101267" in owners[other], owners
    assert "timer" in owners[other]                                        # what the known-good program does not use
    assert sig0 == sig1                                                    # else the count of repeats would start again


def test_a_parameter_the_request_names_is_the_designers_whatever_the_known_good_program_says(make):
    v = STORED["visit1"]
    owners, _, runner, _ = route(make(spec_md="The top has a parameter BAUD_DIV_CYCLES.\n"), verilator=(1, v["verilator"]), icarus=(1, v["icarus"]))
    assert set(owners) == {"rtl", "tests"} and "BAUD_DIV_CYCLES. The bench passes them" in owners["rtl"], owners
    assert "top does not have: HEARTBEAT_CYCLES, MS_CYCLES. Leave" in owners["tests"], owners      # what nothing asked for is not the top's to add


# ---- a cut run: the rest of the record ------------------------------------------------------------------------------------------------------

def test_the_gates_line_and_the_typed_reason_of_a_cut_simulation_say_the_cut(make):
    _, sim, _, _ = route(make(), verilator=(124, STORED["visit4"]))
    stage = next(s for s in stages.MACHINE if s.n == 2)
    ev = {"lint": {"ok": True}, "contract": {"ok": True}, "simulate": sim, "verif": {"reached": "V3"}}
    line = next(x for x in stages.exit_check(stage, ev)[1] if x.startswith("simulate"))
    assert "1500 s" in line and "13" in line and stages.classify(stage, [line]) in (None, "rtl"), line           # stage 2 keeps it
    assert visit_cost.sim_reason(sim)["kind"] == "agent_bench"             # not a gap in the evidence: tests had failed


def test_a_simulation_that_had_stopped_advancing_is_not_called_slow(make):
    stuck = STORED["visit4"].replace('"quiet_s": 45.0', '"quiet_s": 900.0')
    owners, sim, _, _ = route(make(), verilator=(124, stuck))
    assert stuck != STORED["visit4"] and sim.get("kind") != "time_limit" and "rtl" in owners


def test_another_designs_cut_simulation_is_as_it_was(make):
    owners, sim, runner, _ = route(make(soc=None), verilator=(124, STORED["visit4"]))
    assert set(owners) == {"rtl", "tests"} and "kind" not in sim and len(runner.asked) == 1
    assert "--each-failure" not in runner.asked[0][1]


def test_another_designs_cut_simulation_with_nothing_failed_keeps_its_text():
    sim = {"ok": False, "text": "RAW", "log": "RAW", "cut": {"reason": "cap", "limit_s": 600, "quiet_s": 1.0, "longest_quiet_s": 9.0, "failed": []}}
    checks = {"planned_tests_missing": {"pass": False, "value": ["seed1:t3"], "threshold": []}}
    ev = {"lint": {"ok": True}, "contract": {"ok": True}, "simulate": sim, "verif": {"reached": "V1", "first_failed": "V2", "stages": {"V2": {"checks": checks}}}}
    assert repair.stage2_owners(ev)[0]["tests"][0].startswith("[simulate] planned tests that did not run (1): t3 (seed1)\n")


def test_two_cuts_at_different_places_are_not_the_same_failure(make):
    sigs = [route(make(), verilator=(124, STORED["visit4"].replace('"index": 15', f'"index": {i}')))[3] for i in (15, 9)]
    assert sigs[0] != sigs[1]


LOG = "\n".join(
    [f"{100 * i}.00ns INFO     cocotb.regression                  running b.test_{i} ({i}/9)\n"
     + ("\n".join([f"{100 * i + 9}.00ns WARNING  ..b.test_{i}   value {i} at 7, expected 3", "      Traceback (most recent call last):",
                   *["        frame"] * 60, f"      AssertionError: value {i} at 7, expected 3", "      assert 7 == 3"]) + f"\n{100 * i + 9}.00ns WARNING  cocotb.regression                  b.test_{i} failed"
        if i != 4 else f"{100 * i + 9}.00ns INFO     cocotb.regression                  b.test_{i} passed") for i in range(1, 9)])


def test_every_failure_before_the_cut_is_kept_with_its_own_reason():
    got = sim_watchdog.each_failure(LOG)
    assert [(f["test"], f["why"]) for f in got] == [(f"b.test_{i}", f"AssertionError: value {i} at 7, expected 3") for i in range(1, 9) if i != 4]
    assert sim_watchdog.each_failure("     cocotb.triggers.SimTimeoutError: 3 ms\n1.00ns WARNING cocotb.regression b.x failed")[0]["why"] == "cocotb.triggers.SimTimeoutError: 3 ms"
    note = visit_cost.cut_note({"kind": "time_limit", "cut": {"reason": "cap", "limit_s": 60, "failed": [f["test"] for f in got], "each_failure": got}})
    assert all(f"value {i} at 7" in note for i in (1, 8)), note


# ---- the interface sheet ----------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("baud", C.UART_BAUDS)
def test_the_sheet_gives_the_bit_time_the_model_uses(baud):
    sheet = C.sheet_md(C.soc_params({"soc": {"uart_baud": baud}}))
    model = (ROOT / "flow/softcpu/model/fda_mbv_model.sv").read_text()
    expr = re.search(r"BIT_CLKS = (.+?);", model)[1]
    clocks = eval(expr.replace("/", "//"), {"__builtins__": {}}, {"CLOCK_HZ": C.CLOCK_HZ, "BAUD": baud})      # noqa: S307 (the model's own expression)
    m = re.search(r"(\d+) clocks a bit .*?([+-][\d.]+) %", sheet)
    assert m and int(m[1]) == clocks, sheet
    assert float(m[2]) == pytest.approx(100 * (C.CLOCK_HZ / clocks / baud - 1), abs=0.005)


def test_the_sheet_gives_the_models_clocks_for_an_instruction():
    model = (ROOT / "flow/softcpu/model/fda_mbv_model.sv").read_text()
    assert int(re.search(r"parameter int\s+CPI = (\d+)", model)[1]) == C.MODEL_CPI and ".CPI" not in soc_agent.wrapper_sv(C.soc_params({"soc": {}}), "x")
    assert f"every instruction takes {C.MODEL_CPI} clocks" in C.sheet_md(C.soc_params({"soc": {}}))


def test_the_benchs_writer_is_given_the_sheet_and_may_not_change_it(make):
    d = make()
    soc_agent.write_sheet(d, C.soc_params({"soc": {}}))
    s = Session(design=d, root=ROOT, runner=FakeRunner())
    s.stage = "rtl-design-creation"
    assert "clocks a bit" in role_inputs(s, "tests")["build/soc/interface.md"]
    jail = RoleJail(s.jail, "tests")
    with pytest.raises(SecurityError):
        jail.resolve("build/soc/interface.md", write=True)
    for hidden in ("rtl/top.sv", "fw/main.c", "build.yaml", "build/soc/fda_soc.h"):
        with pytest.raises(SecurityError):
            jail.resolve(hidden)
    with pytest.raises(SecurityError):
        RoleJail(s.jail, "model").resolve("build/soc/interface.md")


def test_another_designs_benchs_writer_is_given_what_it_was(make):
    d = make(soc=None)
    (d / "build" / "soc").mkdir(parents=True)
    (d / "build" / "soc" / "interface.md").write_text("left over\n")
    s = Session(design=d, root=ROOT, runner=FakeRunner())
    assert "build/soc/interface.md" not in role_inputs(s, "tests")
    with pytest.raises(SecurityError):
        RoleJail(s.jail, "tests").resolve("build/soc/interface.md")


@pytest.mark.parametrize("soc,baud", [({"uart_baud": 9600}, "9600"), (None, "115200")])
def test_the_known_good_program_is_checked_at_the_designs_baud_rate(tmp_path, monkeypatch, soc, baud):
    from flow.softcpu.selftest import run as selftest
    sim = tmp_path / "build" / "soc" / "sim"
    sim.mkdir(parents=True)
    (sim / "selftest.words").write_text("0\n")
    (sim / "fw.words").write_text("0\n")
    (tmp_path / "build.yaml").write_text(yaml.safe_dump({"sources": [], "soc": soc}))
    seen = {}
    monkeypatch.setattr(selftest.cocotb_run, "run", lambda *a, **k: seen.update(k["extra_env"]))
    assert selftest.main(tmp_path, "top") == 0 and seen["FDA_SELFTEST_BAUD"] == baud
