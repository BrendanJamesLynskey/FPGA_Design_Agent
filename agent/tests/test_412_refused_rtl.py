"""Brief 412 through the stage gates, with real Icarus simulations and the real verification gate: a simulation that was stopped before it
started has no result, whatever the visit before it left. The scaffolding is brief 390's (scripted stand-ins, no model, no Vivado).

The simulations need Icarus and cocotb, so the file is named ``*_rtl.py``."""

from __future__ import annotations

import pytest
import yaml

from agent.core.runner import LocalRunner
from agent.core.session import ROOT
from agent.graph import built_check, judge
from agent.graph import run as gr
from agent.tests.test_390_judge_rtl import Reader, area, run, stage2, why  # noqa: F401 (fixtures)
from agent.tests.test_396_judge_rtl import FINDING, held_test, wrong_test
from flow import verif_gates

REACHES_OUT = "\n\ndef _look():\n    import os\n    os.system('true')\n"          # the source scan refuses the bench that holds it


class RealGate:
    """The run's runner, with the verification gate run for real too (the episode's answers it with a fixed pass)."""

    def __init__(self, inner):
        self.inner = inner

    def run(self, kind, argv, cwd, env=None, timeout=600):
        return (LocalRunner() if kind == "verif_gates" else self.inner).run(kind, argv, cwd, env, timeout)


def gate(rt, st, n: int = 2, **more) -> dict:
    return gr._node_gate({**st, "stage": n, "stop": None, "fails": [], "owners": None, "detail": "", **more})


def results(rt) -> list:
    return sorted((rt.design / "build" / "verif" / "sim").glob("seed*/results.xml"))


def plan(rt) -> None:
    """A testplan the real verification gate accepts up to V2 (the scripted Verifier's is empty)."""
    d, test = rt.design.relative_to(ROOT), "test_hpipe_rtl.random_stream"
    bench = rt.design / "tests" / "test_hpipe_rtl.py"
    bench.write_text(bench.read_text().replace("async def stream(", "async def random_stream("))
    spec = yaml.safe_load((rt.design / "spec.yaml").read_text())
    (rt.design / "verif" / "testplan.yaml").write_text(yaml.safe_dump({
        "schema": "fpga-design-agent/testplan/v1", "design": "hpipe", "spec": f"{d}/spec.yaml", "model": f"{d}/model.py",
        "bench": {"modules": ["test_hpipe_rtl"], "dir": f"{d}/tests"}, "checkers": f"{d}/verif/checkers", "formal_dir": f"{d}/verif/formal",
        "thresholds": {"seeds_min": 1, "functional_bins_pct": 100, "cover_properties_pct": 100, "line_pct": 95, "toggle_pct": 80, "mutation_score_pct": 85},
        "waivers": {}, "requirements": [{"id": "P1", "spec": verif_gates.spec_items(spec), "tests": [test]}],
        "proof": [{"requirement": q["id"], "method": "simulation", "artefact": test} for q in spec["requirements"]]}))


@pytest.fixture()
def passed(run):
    """A design whose stage 2 passed, simulation and verification gate included."""
    rt, st, _ = run(None, judge_on="off")
    assert stage2(st) == [True], why(st)
    rt.session.runner = RealGate(rt.session.runner)
    plan(rt)
    out = gate(rt, st)
    assert out["fails"] == [] and out["evidence"]["verif"]["reached"] == "V2" and results(rt), (out["fails"], out["detail"])
    return rt, st


def says_it_did_not_run(rt, out, why: str) -> None:
    ev = out["evidence"]
    assert ev["simulate"]["ok"] is False and why in ev["simulate"]["not_run"], ev["simulate"]
    assert ev["verif"]["reached"] in (None, "V0", "V1") and not results(rt), ev["verif"]
    assert any(f.startswith("simulate: did not run: ") and why in f for f in out["fails"]), out["fails"]
    assert any("seeds_run: the simulation did not run: " in f for f in out["fails"]), out["fails"]
    assert "failing_tests" not in str(out["fails"]) + str(out["owners"])


def refuse_the_bench(rt) -> None:
    bench = rt.design / "tests" / "test_hpipe_rtl.py"
    bench.write_text(bench.read_text() + REACHES_OUT)


# ---- the two planted cases of the brief ------------------------------------------------------------------------------------------------

def test_a_refused_bench_after_a_passing_simulation_has_no_result(passed) -> None:
    rt, st = passed
    bench = rt.design / "tests" / "test_hpipe_rtl.py"
    good = bench.read_text()
    refuse_the_bench(rt)
    out = gate(rt, st)
    says_it_did_not_run(rt, out, "refused")
    assert "os.system" in "\n".join(out["owners"]["tests"])                       # the refusal goes to the bench's writer, with its line
    bench.write_text(good)
    out = gate(rt, st)
    assert out["fails"] == [] and results(rt), out["fails"]                        # mended: it has a result again


def test_a_refused_bench_after_a_failing_simulation_does_not_say_the_old_failures(passed) -> None:
    rt, st = passed
    bench = rt.design / "tests" / "test_hpipe_rtl.py"
    good = bench.read_text()
    bench.write_text(good.replace('    assert want, "no result was due"', '    assert False, "planted"\n    assert want, "no result was due"'))
    out = gate(rt, st)
    assert "failing_tests" in str(out["fails"]) and "not_run" not in out["evidence"]["simulate"], out["fails"]          # it ran, and failed
    refuse_the_bench(rt)
    says_it_did_not_run(rt, gate(rt, st), "refused")


# ---- the other ways a simulation does not start ------------------------------------------------------------------------------------------

def test_a_model_that_does_not_load_and_a_bench_that_does_not_import_leave_no_earlier_simulation(passed) -> None:
    rt, st = passed
    bench, model = rt.design / "tests" / "test_hpipe_rtl.py", rt.design / "model.py"
    for f, broken, why_ in ((model, "raise RuntimeError('planted')\n", "the model contract fails"), (bench, "import no_such_module_412\n" + bench.read_text(), "")):
        good = f.read_text()
        f.write_text(broken)
        says_it_did_not_run(rt, gate(rt, st), why_)
        f.write_text(good)
        assert gate(rt, st)["fails"] == [] and results(rt)


def test_the_recheck_of_changed_rtl_reads_no_earlier_simulation(passed) -> None:
    rt, st = passed
    built_check.record_pass(rt.design, visit=1)
    top = rt.design / "rtl" / "hpipe.sv"
    top.write_text(top.read_text() + "\n// changed later\n")
    refuse_the_bench(rt)
    out = gate(rt, st, 3)
    assert "simulate: did not run: refused" in str(out["fails"]) and not results(rt), out["fails"]


# ---- a judge's test that was set aside -----------------------------------------------------------------------------------------------------

def test_the_log_of_a_judge_test_that_was_set_aside_goes_no_further(run, monkeypatch) -> None:
    rt, st, _ = run(Reader(design=[FINDING]), test_turn=lambda cid, t, n, a: {t: wrong_test(cid)})
    assert stage2(st) == [False, True] and judge.load_state(rt)["findings"][0]["status"] == judge.OPEN_FAILS, why(st)
    seen: dict[str, str] = {}
    monkeypatch.setattr(gr, "run_subagent", lambda rt_, role, prompt, *a, **k: seen.__setitem__(role, prompt) or {})
    gr.node_work({**st, "stage": 3, "stop": None})
    assert "test_judge" not in seen["rtl"] and "[simulate]" not in seen["rtl"], seen["rtl"][-3000:]


# ---- a judge's test that the source scan refuses --------------------------------------------------------------------------------------------

def test_a_judge_test_that_the_scan_refuses_is_never_run_and_does_not_stop_the_run(run, area) -> None:
    ran = area / "it_was_run"
    reach_out = f"\nimport os\nos.system('touch {ran}')\n"
    rt, st, seen = run(Reader(design=[FINDING]), test_turn=lambda cid, t, n, a: {t: held_test(cid) + reach_out})
    f = judge.load_state(rt)["findings"][0]
    assert stage2(st) == [True] and st["stop"] == "done", why(st)
    assert f["status"] == judge.REFUSED and "os.system" in f["note"] and not ran.exists()
    assert not list((rt.design / "tests").glob("test_judge_*")) and len([x for x in seen if x["role"] == "tests" and "os.system" in x["system"] + x["user"]]) >= 1     # brief 420: refused as it is written; its writer is asked once more
    assert not any("os.system" in x["system"] + x["user"] for x in seen if x["role"] == "rtl")


def test_a_judge_test_in_the_bench_that_becomes_refused_leaves_it_and_the_rest_is_judged(run, area) -> None:
    ran = area / "it_was_run"
    rt, st, _ = run(Reader(design=[FINDING]), test_turn=lambda cid, t, n, a: {t: held_test(cid)})
    f = judge.load_state(rt)["findings"][0]
    assert stage2(st) == [True] and f["status"] == judge.CLOSED, why(st)
    test = rt.design / f["test"]
    test.write_text(test.read_text() + f"\nimport os\nos.system('touch {ran}')\n")
    out = gate(rt, st)
    assert out["fails"] == [] and out["evidence"]["simulate"]["ok"] and "refused" not in out["detail"], (out["fails"], out["detail"])
    assert judge.load_state(rt)["findings"][0]["status"] == judge.REFUSED and not test.exists() and not ran.exists()
