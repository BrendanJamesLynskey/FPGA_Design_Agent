"""Brief 261: any combination of the three services; a service that is off takes a given artefact, locked for the whole run. No model, no simulator: fixtures only."""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.core.security import PathJail, SecurityError
from agent.graph import services as S
from agent.graph.roles import RoleJail

SV = "module m(input logic clk, output logic q);\n  always_ff @(posedge clk) q <= 1'b1;\nendmodule\n"
SECRET = "SECRET_RTL_MARKER_7f3a"


def combos():
    for r in itertools.product((True, False), repeat=3):
        yield tuple(s for s, on in zip(S.SERVICES, r) if on)


@pytest.fixture()
def given(tmp_path):
    rtl = tmp_path / "in" / "rtl"
    rtl.mkdir(parents=True)
    (rtl / "m.sv").write_text(SV + f"// {SECRET}\n")
    tests = tmp_path / "in" / "tests"
    tests.mkdir()
    (tests / "bench.py").write_text("# checks REQ-01 and REQ-03\nimport cocotb\n")
    (tests / "test_m_rtl.py").write_text("def test_rtl():\n    pass\n")
    spec = tmp_path / "in" / "spec.md"
    spec.write_text("# spec\nTop module: m\n")
    return S.Given(spec=spec, rtl=rtl, tests=tests)


def supplied(svc, g):
    return S.Given(spec=None if "req" in svc else g.spec, rtl=None if "design" in svc else g.rtl, tests=None if "verif" in svc else g.tests)


# --- 1. parse ------------------------------------------------------------------------------------------------------------------------
def test_parse_every_combination_in_canonical_order():
    assert S.parse(None) == S.SERVICES and S.parse("") == S.SERVICES
    assert S.parse("verif,req") == ("req", "verif") and S.parse("design") == ("design",) and S.parse("none") == ()
    for bad in ("req,foo", "req,,design", "req,req", "ALL"):
        with pytest.raises(S.ServicesError):
            S.parse(bad)


# --- 2. refusals, all 8 combinations ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("svc", list(combos()))
def test_each_combination_is_accepted_with_exactly_its_given_artefacts(svc, given):
    assert S.refusals(svc, supplied(svc, given)) == []


@pytest.mark.parametrize("svc", list(combos()))
def test_a_disabled_service_without_its_artefact_is_refused_with_a_plain_reason(svc, given):
    off = [s for s in S.SERVICES if s not in svc]
    why = S.refusals(svc, S.Given())
    assert len(why) == len(off)
    for s, w in zip(off, why):
        assert f"the {s} service is off" in w and {"req": "--given-spec", "design": "--given-rtl", "verif": "--given-tests"}[s] in w


@pytest.mark.parametrize("svc", list(combos()))
def test_an_artefact_given_for_a_service_that_is_on_is_refused(svc, given):
    full = S.Given(given.spec, given.rtl, given.tests)
    on = [s for s in S.SERVICES if s in svc]
    why = S.refusals(svc, full)
    assert len(why) == len(on)
    assert all("is on" in w for w in why)


def test_all_three_off_is_a_run_of_the_given_spec_rtl_and_tests_and_needs_all_three(given):
    assert S.refusals((), given) == []
    assert len(S.refusals((), S.Given(spec=given.spec))) == 2


def test_the_design_off_run_ends_after_stage_2():
    assert S.stop_after_refusal(("req", "verif"), 2) is None
    assert "--stop-after 2" in S.stop_after_refusal(("req", "verif"), None)
    assert S.stop_after_refusal(("req", "verif"), 5) is not None
    assert S.stop_after_refusal(S.SERVICES, None) is None


def test_artefact_checks(tmp_path, given):
    svc = ("req", "verif")
    (given.rtl / "notes.txt").write_text("x")
    assert any("not accepted here" in w for w in S.refusals(svc, S.Given(rtl=given.rtl)))
    (given.rtl / "notes.txt").unlink()
    (given.rtl / "p.vhd").write_text("entity p is end;")
    assert any("mixes VHDL" in w for w in S.refusals(svc, S.Given(rtl=given.rtl)))
    (given.rtl / "p.vhd").unlink()
    assert any("does not match" in w for w in S.refusals(svc, S.Given(rtl=given.rtl), hdl="vhdl"))
    empty = tmp_path / "e"
    empty.mkdir()
    assert any("no RTL files" in w for w in S.refusals(svc, S.Given(rtl=empty)))
    assert S.refusals(("req", "design"), S.Given(tests=empty)) == []                       # an explicit empty folder is accepted (unverified)
    assert any("not a folder" in w for w in S.refusals(("req", "design"), S.Given(tests=tmp_path / "missing")))
    (tmp_path / "ln").symlink_to(given.rtl)
    assert S.refusals(svc, S.Given(rtl=tmp_path / "ln"))
    assert any("inside the user inputs area" in w for w in S.refusals(svc, S.Given(rtl=given.rtl), areas=(tmp_path / "elsewhere",)))
    assert S.refusals(svc, S.Given(rtl=given.rtl), areas=(tmp_path / "in",)) == []


def test_the_summary_line_says_what_the_run_does(given):
    assert "Designer" in S.summary_line(S.SERVICES)
    line = S.summary_line(("req", "verif"))
    assert "locked and never edited" in line and "Clarifier" in line
    assert "frozen" in S.summary_line(("design", "verif"))
    assert "run as the gate" in S.summary_line(("req", "design"))


# --- 3. install and the lock ---------------------------------------------------------------------------------------------------------
def install(tmp_path, given, svc=("req", "verif")):
    d = tmp_path / "run" / "d"
    d.mkdir(parents=True)
    S.install(d, svc, supplied(svc, given))
    return d


def test_the_lock_covers_every_given_file_and_every_new_file_for_the_whole_run(tmp_path, given):
    d = install(tmp_path, given)
    assert (d / "rtl" / "m.sv").read_text().startswith("module m")
    assert S.locked_files(d) == {"rtl/m.sv"}
    for role in ("rtl", "tests", "model", "clarify"):
        j = RoleJail(PathJail(d), role)
        with pytest.raises(SecurityError):
            j.resolve("rtl/m.sv", write=True)
        with pytest.raises(SecurityError):
            j.resolve("rtl/new_file.sv", write=True)             # a new file under the folder too
    # reads are not affected, and the Verifier's own files are writable
    assert RoleJail(PathJail(d), "rtl").resolve("rtl/m.sv").is_file()
    assert RoleJail(PathJail(d), "tests").resolve("tests/bench.py", write=True)
    assert len(S.refused_writes(d)) == 8
    assert S.edits(d) == [] and S.added_under_locked(d) == []


def test_the_lock_never_lapses(tmp_path, given):
    from agent.graph import specreturn as SR
    d = install(tmp_path, given)
    SR.lock_files(d, [], rewind_to=2, gap="G1")
    assert SR.lapse_lock(d, 2, passed=True) is True            # the spec-return lock lapses (brief 257)...
    with pytest.raises(SecurityError):                          # ...the given RTL's does not
        RoleJail(PathJail(d), "rtl").resolve("rtl/m.sv", write=True)


def test_an_edit_that_got_past_would_be_counted(tmp_path, given):
    d = install(tmp_path, given)
    (d / "rtl" / "m.sv").write_text("changed")
    (d / "rtl" / "extra.sv").write_text("x")
    assert S.edits(d) == ["rtl/m.sv"] and S.added_under_locked(d) == ["rtl/extra.sv"]
    (d / "rtl" / "m.sv").unlink()
    assert S.edits(d) == ["rtl/m.sv"]


def test_given_tests_are_locked_with_their_folder_and_the_model(tmp_path, given):
    d = install(tmp_path, given, svc=("req", "design"))
    for rel in ("tests/bench.py", "tests/new_bench.py", "model.py", "verif/testplan.yaml"):
        with pytest.raises(SecurityError):
            RoleJail(PathJail(d), "tests").resolve(rel, write=True)
    assert RoleJail(PathJail(d), "rtl").resolve("rtl/m.sv", write=True)           # the Designer's folder is not locked


def test_a_given_spec_is_frozen_and_a_given_markdown_spec_is_frozen_after_stage_0(tmp_path, given):
    y = tmp_path / "spec.yaml"
    y.write_text("name: m\ntop: m\nrequirements: []\n")
    d = tmp_path / "r1"
    d.mkdir()
    S.install(d, ("design", "verif"), S.Given(spec=y))
    for rel in ("spec.yaml", "spec.md"):
        with pytest.raises(SecurityError):
            RoleJail(PathJail(d), "clarify").resolve(rel, write=True)
    d2 = tmp_path / "r2"
    d2.mkdir()
    S.install(d2, ("design", "verif"), S.Given(spec=given.spec))
    assert RoleJail(PathJail(d2), "clarify").resolve("spec.yaml", write=True)          # the Clarifier still structures a markdown spec
    (d2 / "spec.yaml").write_text("name: m\n")
    S.freeze_spec(d2)
    with pytest.raises(SecurityError):
        RoleJail(PathJail(d2), "clarify").resolve("spec.yaml", write=True)


def test_nothing_is_locked_when_every_service_is_on(tmp_path):
    d = tmp_path / "d"
    (d / "rtl").mkdir(parents=True)
    assert S.is_default(S.SERVICES) and not S.locked_prefixes(d) and S.is_locked(d, "rtl/a.sv") is None
    assert RoleJail(PathJail(d), "rtl").resolve("rtl/a.sv", write=True)


# --- 4. the stage map and the label ------------------------------------------------------------------------------------------------------
def test_skipped_services_are_labelled_given_locked_not_missing():
    lab = S.stage_labels(("req", "verif"))
    assert set(lab) == {1, 2} and all("given" in v for v in lab.values())
    assert set(S.stage_labels(("design", "verif"))) == {0} and "given (locked)" in S.stage_labels(("design", "verif"))[0]
    assert S.stage_labels(S.SERVICES) == {}


def test_an_empty_given_test_set_is_unverified_and_a_thin_one_says_k_of_n(tmp_path, given):
    spec = "requirements:\n" + "".join(f"- id: REQ-0{i}\n  text: t\n" for i in range(1, 5))
    d = tmp_path / "e"
    d.mkdir()
    (tmp_path / "empty").mkdir()
    S.install(d, ("req", "design"), S.Given(tests=tmp_path / "empty"))
    (d / "spec.yaml").write_text(spec)
    assert S.write_verification_label(d)["label"] == "unverified"
    assert S.stage_map_block(d)["verification"] == "unverified"
    d2 = install(tmp_path, S.Given(given.spec, given.rtl, given.tests), svc=("req", "design"))
    (d2 / "spec.yaml").write_text(spec)
    m = S.write_verification_label(d2)
    assert m["label"] == "thinly verified: 2 of 4 requirements exercised" and m["exercised"] == ["REQ-01", "REQ-03"]
    assert "a claim by the tests' author" in m["basis"]


# --- 5. a failure is a finding, never a repair ------------------------------------------------------------------------------------------------
def fake_rt(tmp_path, given, svc, verdicts):
    """A runtime stand-in: the design, the config, a resolver whose model returns ``verdicts`` in order, and the prompt loader patched by the caller."""
    d = install(tmp_path, given, svc=svc)
    sim = d / "build" / "verif" / "sim" / "x"
    sim.mkdir(parents=True)
    (sim / "results.xml").write_text('<testsuites><testsuite><testcase classname="bench" name="test_a"><failure message="assert 1 == 2"/></testcase>'
                                     '<testcase classname="bench" name="test_b"><failure message="count 3 != 4"/></testcase>'
                                     '<testcase classname="bench" name="test_ok"/></testsuite></testsuites>')
    (d / "spec.md").write_text("spec text")
    calls = []

    def text(purpose, label=None, claude_log=None):
        def llm(system, user):
            calls.append((system, user))
            return json.dumps({"verdict": verdicts.pop(0), "reason": "r"})
        return llm
    rt = SimpleNamespace(design=d, run_dir=tmp_path / "run", cfg=SimpleNamespace(services=svc), resolver=SimpleNamespace(text=text))
    return rt, calls


@pytest.fixture()
def prompts(monkeypatch):
    from agent.graph import run
    monkeypatch.setattr(run, "_p", lambda name: "SYS" if name.endswith("system") else "SPEC {} TESTS {} FAIL {}")


def ev_failing():
    return {"lint": {"ok": True}, "simulate": {"ok": False, "first_failure": {"test": "bench.test_a", "message": ["AssertionError"], "where": None}, "text": "log"}}


def test_a_failure_of_given_rtl_becomes_findings_with_two_readings_for_an_rtl_bug_and_no_repair(tmp_path, given, prompts):
    from agent.graph import run
    rt, calls = fake_rt(tmp_path, given, ("req", "verif"), ["rtl_bug", "rtl_bug", "spec_gap"])        # test_a: bug, bug; test_b: spec_gap
    before = (rt.design / "rtl" / "m.sv").read_bytes()
    out: dict = {}
    left = run.services_failure(rt, {}, ev_failing(), {"rtl": ["mismatch"]}, out, True, False)
    assert left == {} and "rtl" not in left                                  # no repair is owed to anyone
    assert out["stop"].startswith("findings: 1 rtl_bug, 1 spec_gap")
    doc = json.loads(S.findings_path(rt.design).read_text())
    f = {x["failing_test"]: x for x in doc["findings"]}
    assert f["bench.test_a"]["verdict"] == "rtl_bug" and len(f["bench.test_a"]["readings"]) == 2           # an RTL bug needs a second, independent reading
    assert f["bench.test_b"]["verdict"] == "spec_gap" and len(f["bench.test_b"]["readings"]) == 1
    assert set(f["bench.test_a"]) == {"id", "verdict", "kind", "requirement", "failing_test", "replay", "readings", "evidence"}
    assert "pytest" in f["bench.test_a"]["replay"] and "simulation only" in f["bench.test_a"]["replay"]
    assert doc["given_files_edited"] == [] and doc["counts"]["rtl_bug"] == 1
    assert "## F-01: rtl_bug" in (rt.design / "build" / "findings" / "FINDINGS.md").read_text()
    assert (rt.design / "rtl" / "m.sv").read_bytes() == before and S.edits(rt.design) == []
    assert len(calls) == 3


def test_the_second_reading_can_turn_an_rtl_bug_into_a_test_fault_which_goes_back_to_the_verifier_once(tmp_path, given, prompts):
    from agent.graph import run
    rt, calls = fake_rt(tmp_path, given, ("req", "verif"), ["rtl_bug", "test_fault", "test_fault"])
    out: dict = {}
    left = run.services_failure(rt, {}, ev_failing(), {"rtl": ["x"]}, out, True, False)
    assert set(left) == {"tests"} and "stop" not in out and out["svc_rounds"] == 1
    assert "triage" in left["tests"][0] and not S.findings_path(rt.design).exists()
    # the same verdicts are cached for the same tests: a second visit costs no model call
    n = len(calls)
    out2: dict = {}
    run.services_failure(rt, {"svc_rounds": 2}, ev_failing(), {"rtl": ["x"]}, out2, True, False)
    assert len(calls) == n and out2["stop"].startswith("findings: 2 test_fault")


def test_the_triage_never_reads_the_rtl(tmp_path, given, prompts):
    from agent.graph import run
    rt, calls = fake_rt(tmp_path, given, ("req", "verif"), ["spec_gap", "spec_gap"])
    run.services_failure(rt, {}, ev_failing(), {"rtl": ["x"]}, {}, True, False)
    assert calls and all(SECRET not in s + u and "always_ff" not in s + u for s, u in calls)


def test_lint_failure_of_the_given_rtl_is_a_finding(tmp_path, given, prompts):
    from agent.graph import run
    rt, calls = fake_rt(tmp_path, given, ("req", "verif"), [])
    out: dict = {}
    run.services_failure(rt, {}, {"lint": {"ok": False, "text": "syntax error line 3"}, "simulate": {"ok": False}}, {"rtl": ["lint"]}, out, True, False)
    doc = json.loads(S.findings_path(rt.design).read_text())
    assert [f["kind"] for f in doc["findings"]] == ["lint"] and doc["findings"][0]["verdict"] == "rtl_bug" and not calls


def test_a_failure_the_verifier_owns_is_still_repaired_by_the_verifier(tmp_path, given, prompts):
    from agent.graph import run
    rt, calls = fake_rt(tmp_path, given, ("req", "verif"), [])
    assert run.services_failure(rt, {}, ev_failing(), {"tests": ["import error"]}, {}, True, False) == {"tests": ["import error"]} and not calls


def test_given_tests_with_design_on_all_test_faults_end_the_run_with_findings_not_a_repair(tmp_path, given, prompts):
    from agent.graph import run
    rt, calls = fake_rt(tmp_path, given, ("req", "design"), ["test_fault", "test_fault"])
    out: dict = {}
    left = run.services_failure(rt, {}, ev_failing(), {"rtl": ["x"]}, out, False, True)
    assert out["stop"].startswith("findings: 2 test_fault") and "rtl" not in left
    assert S.edits(rt.design) == [] and (rt.design / "tests" / "bench.py").read_text().startswith("# checks")


def test_given_tests_with_design_on_an_rtl_bug_verdict_is_repaired_by_the_designer(tmp_path, given, prompts):
    from agent.graph import run
    rt, calls = fake_rt(tmp_path, given, ("req", "design"), ["rtl_bug", "rtl_bug", "rtl_bug", "rtl_bug"])
    out: dict = {}
    left = run.services_failure(rt, {}, ev_failing(), {"rtl": ["x"]}, out, False, True)
    assert left == {"rtl": ["x"]} and "stop" not in out


def test_a_given_spec_ambiguity_is_reported_not_asked():
    fs = S.ambiguity_findings({"open_questions": [{"id": "Q1", "question": "which edge?"}, "plain text"]})
    assert [f.verdict for f in fs] == ["spec_gap", "spec_gap"] and fs[0].requirement == "Q1" and fs[0].kind == "spec_ambiguity"


def test_verdict_parsing_and_combination():
    assert S.parse_verdict('{"verdict": "rtl_bug", "reason": "x"}')["verdict"] == "rtl_bug"
    assert S.parse_verdict("```json\n{\"verdict\": \"test_fault\"}\n```")["verdict"] == "test_fault"
    assert S.parse_verdict("not json")["verdict"] == "spec_gap"                 # an unreadable reply is never an RTL bug
    assert S.parse_verdict('{"verdict": "design_wrong"}')["verdict"] == "spec_gap"
    a = {"verdict": "rtl_bug"}
    assert S.combine(a, {"verdict": "rtl_bug"}) == "rtl_bug" and S.combine(a, {"verdict": "test_fault"}) == "test_fault"
    assert S.combine(a, {"verdict": "spec_gap"}) == "spec_gap" and S.combine({"verdict": "test_fault"}, None) == "test_fault"


def test_stage_2_plan_never_runs_the_roles_of_services_that_are_off(tmp_path):
    from agent.graph import run
    d = tmp_path / "d"
    d.mkdir()
    for svc, want in ((("req", "verif"), {"model", "tests"}), (("req", "design"), {"rtl"}), (S.SERVICES, {"model", "tests", "rtl"}), (("req",), set())):
        rt = SimpleNamespace(design=d, cfg=SimpleNamespace(services=svc, arms=()))
        assert set(run.stage2_plan(rt, {})) == want, svc


# --- 6. the command line, and the stages end to end with a stand-in runner (no model) ------------------------------------------------------------------
import agent.__main__ as cli  # noqa: E402
from agent.core.runner import RunResult  # noqa: E402
from agent.core.session import ROOT  # noqa: E402
from agent.graph import run as gr  # noqa: E402


class _Stop(Exception):
    pass


@pytest.fixture()
def cfg_of(monkeypatch):
    """Parse a command line the way ``python -m agent`` does and return the Config it would run, or the refusal text."""
    seen = {}

    def fake(cfg, *a, **k):
        seen["cfg"] = cfg
        raise _Stop

    monkeypatch.setattr(gr, "new_runtime", fake)

    def go(args, capsys):
        ap = cli.build_parser()
        a = ap.parse_args(args)
        try:
            cli._run_main(a, args, ap)
        except _Stop:
            return seen["cfg"], ""
        except SystemExit as e:
            assert e.code == 2
            return None, capsys.readouterr().err
    return go


@pytest.mark.parametrize("svc", list(combos()))
def test_the_command_line_builds_the_config_for_all_eight_combinations(svc, given, cfg_of, capsys):
    g = supplied(svc, given)
    args = ["run"] + ([str(given.spec)] if "req" in svc else []) + ["--services", ",".join(svc) or "none", "--stop-after", "2"]
    for flag, v in (("--given-spec", g.spec), ("--given-rtl", g.rtl), ("--given-tests", g.tests)):
        if v is not None:
            args += [flag, str(v)]
    cfg, err = cfg_of(args, capsys)
    assert cfg is not None, err
    assert tuple(cfg.services) == svc and (cfg.given_rtl is not None) == ("design" not in svc)
    assert (cfg.given_spec is not None) == ("req" not in svc) and (cfg.given_tests is not None) == ("verif" not in svc)
    assert cfg.hdl == "sv" and cfg.stop_after == 2


def test_the_command_line_refuses_with_a_plain_reason(given, cfg_of, capsys):
    cfg, err = cfg_of(["run", str(given.spec), "--services", "req,verif", "--stop-after", "2"], capsys)
    assert cfg is None and "the design service is off" in err and "--given-rtl" in err
    cfg, err = cfg_of(["run", str(given.spec), "--services", "req,verif", "--given-rtl", str(given.rtl)], capsys)
    assert cfg is None and "--stop-after 2" in err
    cfg, err = cfg_of(["run", str(given.spec), "--services", "req,design,verif", "--given-rtl", str(given.rtl)], capsys)
    assert cfg is None and "is on" in err
    cfg, err = cfg_of(["run", "--services", "req,verif", "--given-rtl", str(given.rtl), "--stop-after", "2"], capsys)
    assert cfg is None and "a spec file is required" in err
    cfg, err = cfg_of(["run", str(given.spec), "--services", "design,verif", "--given-spec", str(given.spec)], capsys)
    assert cfg is None and "once, as --given-spec" in err
    cfg, err = cfg_of(["run", "--services", "design,verif", "--given-spec", str(given.spec)], capsys)
    assert cfg is not None and cfg.spec_md == given.spec          # a given spec stands in for the positional one


def test_the_default_run_is_unchanged_and_the_config_round_trips(given, cfg_of, capsys):
    cfg, _ = cfg_of(["run", str(given.spec)], capsys)
    assert tuple(cfg.services) == S.SERVICES and cfg.given_rtl is None
    c = json.loads(json.dumps({k: str(v) for k, v in cfg.__dict__.items()}))
    assert tuple(cli.config_from_json(c).services) == S.SERVICES
    cfg2, _ = cfg_of(["run", str(given.spec), "--services", "req,verif", "--given-rtl", str(given.rtl), "--stop-after", "2"], capsys)
    c2 = json.loads(json.dumps({k: str(v) for k, v in cfg2.__dict__.items()}))
    back = cli.config_from_json(c2)
    assert tuple(back.services) == ("req", "verif") and back.given_rtl == given.rtl


def test_a_vhdl_given_rtl_sets_the_language(tmp_path, given, cfg_of, capsys):
    v = tmp_path / "vh"
    v.mkdir()
    (v / "e.vhd").write_text("entity e is end;")
    cfg, _ = cfg_of(["run", str(given.spec), "--services", "req,verif", "--given-rtl", str(v), "--stop-after", "2"], capsys)
    assert cfg.hdl == "vhdl"
    cfg, err = cfg_of(["run", str(given.spec), "--services", "req,verif", "--given-rtl", str(v), "--hdl", "sv", "--stop-after", "2"], capsys)
    assert cfg is None and "does not match" in err


class OkRunner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, f"{kind}: ok", "", 0.0)


def test_all_three_off_runs_stages_0_to_2_with_no_model_call_and_edits_nothing(tmp_path, monkeypatch, given):
    """Given spec.yaml, RTL and tests: stage 0 is skipped, stage 1 writes the architecture note from the declarations, stage 2 simulates the given tests; the findings file says there are none."""
    y = tmp_path / "spec.yaml"
    y.write_text((ROOT / "results" / "255_gap_report_reach" / "records" / "C2_std_r1" / "spec.yaml").read_text().replace("top: p3_crc_engine_top", "top: m"))
    import shutil
    import uuid
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    called = []
    monkeypatch.setattr(gr, "run_subagent", lambda *a, **k: called.append(a) or {})
    monkeypatch.setattr(gr, "dispatch", lambda sess, tool, args: {"ok": True, "output": "ok", "gates": {}})
    cfg = gr.Config(spec_md=y, name="m", board="nexys_a7_100t", interview="off", services=(), given_spec=y, given_rtl=given.rtl, given_tests=given.tests, stop_after=2, no_shell=True)
    rt = gr.new_runtime(cfg, lambda *a, **k: None, runner=OkRunner())
    d = rt.design
    assert (d / "rtl" / "m.sv").is_file() and (d / "tests" / "bench.py").is_file() and (d / "spec.yaml").is_file()
    state = {"run_id": rt.run_id, "stage": 0, "visits": {}, "history": []}
    for n in (0, 1, 2):
        state = {**state, "stage": n}
        state.update(gr.node_work(state))
        g = gr.node_gate(state)
        state.update(g)
        assert not state.get("fails"), (n, state.get("fails"), state.get("detail"))
    assert called == []                                          # no role ran: every service is off
    assert S.edits(d) == [] and S.read_record(d)["verification_label"].startswith("thinly verified: 2 of")
    doc = json.loads(S.findings_path(d).read_text())
    assert doc["findings"] == [] and doc["verification_label"].startswith("thinly verified")
    assert "Architecture: given RTL" in (d / "ARCHITECTURE.md").read_text()
    s = gr.services_summary(rt)
    assert s["given_files_edited"] == [] and s["services"] == [] and s["findings"]["rtl_bug"] == 0
    shutil.rmtree(runs, ignore_errors=True)


# --- 7. the request path of the triage (a new, hashed request: a dated golden) ----------------------------------------------------------------------------
GOLDEN_261 = Path(__file__).parent / "fixtures" / "b261_request_golden.json"


def triage_requests() -> dict[str, str]:
    import hashlib
    from agent.core.prompts import load
    sysm, user, second = load("graph/services/triage_system"), load("graph/services/triage_user"), load("graph/services/triage_second")
    a, b, c = "SPEC", "TESTS", "FAILING"
    h = lambda s: hashlib.sha256(s.encode()).hexdigest()[:16]          # noqa: E731
    return {"triage_system": h(sysm), "triage_user_formatted": h(user.format(a, b, c)), "triage_second_formatted": h(second.format(a, b, c))}


def test_the_triage_request_is_the_dated_golden_and_names_no_rtl():
    from agent.core.prompts import PromptUnavailable
    try:
        now = triage_requests()
    except PromptUnavailable:
        pytest.skip("the triage prompts are in knowledge-bank PR 120 (brief 261) and not in the pinned commit yet; the planner re-pins after the merge")
    gold = json.loads(GOLDEN_261.read_text())
    assert now == gold["hashes"], f"the triage request changed since {gold['generated_on']}; write a new golden if intended"
    from agent.core.prompts import load
    assert "never see the RTL" in load("graph/services/triage_system")


def test_lint_warnings_alone_do_not_fail_given_rtl_but_an_error_does():
    assert not S.lint_has_errors("%Warning-WIDTHEXPAND: Operator EQ expects 32 bits\n ... For warning description see https://verilator.org")
    assert S.lint_has_errors("%Error: x.sv:3:1: syntax error, unexpected endmodule") and S.lint_has_errors("foo.vhd:12:3:error: unit not found")


def test_verilators_summary_of_warnings_only_is_not_an_error():
    assert not S.lint_has_errors("%Warning-WIDTHEXPAND: x\n%Error: Exiting due to 3 warning(s)\n")
    assert S.lint_has_errors("%Warning-WIDTHEXPAND: x\n%Error: x.sv:1:1: syntax error\n%Error: Exiting due to 1 error(s)")


def test_a_test_that_only_says_the_simulator_shut_down_is_not_evidence(tmp_path):
    d = tmp_path / "d"
    x = d / "build" / "verif" / "sim" / "seed1"
    x.mkdir(parents=True)
    (x / "results.xml").write_text('<testsuites><testsuite>'
                                   '<testcase classname="b" name="t1"><failure error_type="AssertionError" error_msg="data not 0&#10;assert 255 == 0"/></testcase>'
                                   '<testcase classname="b" name="t2"><failure error_type="SimFailure" error_msg="Simulator shut down prematurely"/></testcase>'
                                   '<testcase classname="b" name="t3"/></testsuite></testsuites>')
    assert [f["test"] for f in S.failing_tests(d)] == ["b.t1"] and "255 == 0" in S.failing_tests(d)[0]["message"]
    assert [f["test"] for f in S.failing_tests(d, genuine_only=False)] == ["b.t1", "b.t2"]
    assert [f["test"] for f in S.merge_failures(S.failing_tests(d), [{"test": "b.t1", "message": "x"}, {"test": "b.t9", "message": "y"}])] == ["b.t1", "b.t9"]


def test_the_checker_macro_file_the_harness_seeds_is_not_counted_as_a_role_write(tmp_path, given):
    d = install(tmp_path, given, svc=("req", "design"))
    (d / "verif" / "checkers").mkdir(parents=True)
    (d / "verif" / "checkers" / "v_macros.svh").write_text("// seeded")
    assert S.added_under_locked(d) == []
    (d / "verif" / "checkers" / "mine.sv").write_text("x")
    assert S.added_under_locked(d) == ["verif/checkers/mine.sv"]
