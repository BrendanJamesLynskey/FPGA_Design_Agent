"""Brief 412: a simulation that did not run has no result. The tools, the count of what was told, the judge's note and the switches of the tool server; the
same through the graph, with real simulations, is in test_412_refused_rtl.py."""
import ast
import json
import shutil
import uuid
from pathlib import Path

import pytest

from agent.claude_code_arm import arm
from agent.core import cut, runner, tools
from agent.graph import built_check, judge, judge_settle, stages, told
from agent.graph import run as gr
from agent.tests.test_411_told import FAILING, bench, events, failed, rt, visit  # noqa: F401 (rt is a fixture)
from agent.tests.test_episode import T1, FakeRunner
from flow import verif_gates

ROOT = Path(__file__).resolve().parents[2]
REACHES_OUT = "import os\n\n\ndef test_a():\n    os.system('true')\n"          # the source scan refuses it


def planted(design: Path, rel: str, text: str = "{}") -> Path:
    f = design / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    return f


def buildable(design: Path) -> None:
    """The build.yaml that the tools read before anything else."""
    text = (ROOT / "designs" / "t1_dimmer_counter" / "build.yaml").read_text()
    (design / "build.yaml").write_text(text.replace("designs/t1_dimmer_counter/", f"{design.relative_to(ROOT)}/"))
    (design / "design.xdc").write_text("# none\n")


# ---- 1. no old result after a refusal: the tools ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("tool, args, leftover", [
    ("simulate", {"sim": "icarus"}, "build/verif/sim/seed1/results.xml"),
    ("mutate", {}, "build/verif/mutation.json"),
    ("gates", {"kind": "standards"}, "build/standards.json"),
])
def test_a_refused_tool_leaves_no_earlier_result_that_a_gate_reads(rt, monkeypatch, tool, args, leftover) -> None:
    monkeypatch.setattr(tools, "available_sims", lambda: ["icarus"])
    buildable(rt.design)
    (rt.design / "tests" / "test_told_rtl.py").write_text(REACHES_OUT)
    (rt.design / "rtl" / "told.sv").write_text('module told; initial $system("true"); endmodule\n')
    old = planted(rt.design, leftover)
    r = gr.dispatch(rt.session, tool, args)
    assert r["refused"] and r["rule"] == "source-scan", r
    assert not old.exists()


def test_what_stops_a_simulation_is_the_reason_the_verification_gate_gives(rt, monkeypatch) -> None:
    monkeypatch.setattr(tools, "available_sims", lambda: ["icarus"])
    planted(rt.design, "build/verif/sim/seed1/results.xml")
    buildable(rt.design)
    (rt.design / "tests" / "test_told_rtl.py").unlink()
    r = gr.dispatch(rt.session, "simulate", {"sim": "icarus"})
    assert r["not_run"] is True and not (rt.design / "build" / "verif" / "sim").exists()
    assert verif_gates.no_seeds_hint(rt.design / "build" / "verif" / "sim") == "the simulation did not run: the design has no tests/test_*_rtl.py"


def test_a_call_that_is_refused_before_the_tool_is_entered_leaves_no_earlier_simulation(rt, monkeypatch) -> None:
    old = planted(rt.design, "build/verif/sim/seed1/results.xml")
    monkeypatch.setattr(gr, "dispatch", lambda session, name, args: {"ok": False, "refused": True, "rule": "permission", "output": "refused: no rule allows simulate"})
    got = gr.simulate_gate(rt.session)
    assert not old.exists() and got["not_run"] == "refused: no rule allows simulate" and got["log"].startswith("the simulation did not run: refused")


def test_a_call_with_wrong_arguments_leaves_the_results_of_files_that_did_not_change(rt, monkeypatch) -> None:
    monkeypatch.setattr(tools, "available_sims", lambda: ["icarus"])
    old = planted(rt.design, "build/verif/sim/seed1/results.xml")
    assert not gr.dispatch(rt.session, "simulate", {"sim": "icarus", "coverage": True})["ok"]
    assert old.exists()


def test_a_refused_proof_leaves_no_earlier_pass(t1, monkeypatch, tmp_path) -> None:
    planted(t1.design, "verif/formal/look.sby", "")
    (t1.design / "rtl" / "look.sv").write_text('module look; initial $system("true"); endmodule\n')
    monkeypatch.setattr(t1.session, "root", tmp_path)                            # the proofs' folder is the checkout's: this test may not clear it
    old = planted(tmp_path, "build/verif/formal/look_bmc/status", "PASS 0 0\n")
    with pytest.raises(Exception, match="refused"):
        tools.formal(t1.session)
    assert not old.exists()


def test_a_refused_bring_up_leaves_no_earlier_record_for_the_sign_off(t1, monkeypatch) -> None:
    old = planted(t1.design, "build/bringup/t1_dimmer_counter_bringup.json", '{"pass": true}')
    there: list[bool] = []
    real = gr.dispatch

    def dispatch(session, name, args):
        if name == "bringup":
            there.append(old.exists())
            return {"ok": False, "refused": True, "rule": "planted", "output": "refused"}
        return real(session, name, args)
    monkeypatch.setattr(gr, "dispatch", dispatch)
    monkeypatch.setattr(gr, "hw_authorised", lambda rt_, state: True)
    built_check.record_pass(t1.design, visit=1)
    out = gr.node_gate({"run_id": "b412", "stage": 9, "visits": {"2": 1, "9": 1}, "history": [], "evidence": {}})
    assert there == [False] and not old.exists() and out["evidence"]["bringup"]["pass"] is False and out["fails"]


def test_the_words_of_a_reason_do_not_choose_the_stage() -> None:
    said = "refused: calls that reach outside the simulator or tool: tests/a.py:3: os.system('the model against the spec, report gate RPT-CS-02')"
    fails = [f"simulate: did not run: {said}", f"V2 seeds_run: the simulation did not run: {said}"]
    assert [x["target"] for x in stages.route_lines(stages.MACHINE[2], fails)] == [2, 2]
    assert stages.classify(stages.MACHINE[2], fails) == stages.classify(stages.MACHINE[2], ["simulate not passing"])


# ---- 1. the same for a build, through the stage gate -----------------------------------------------------------------------------------------

class Builds(FakeRunner):
    """The episode's runner (the gates of a real T1 build), whose build writes the run record that every real build writes."""
    built = 0

    def run(self, kind, argv, cwd, env=None, timeout=600):
        r = super().run(kind, argv, cwd, env, timeout)
        if kind == "build":
            self.built += 1
            (Path(argv[1]) / "build" / argv[2] / "run.json").write_text(json.dumps({"n": self.built}))
        return r


@pytest.fixture
def t1(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    made = gr.new_runtime(gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", review="off"), lambda *a, **k: None, run_id="b412", runner=Builds())
    shutil.copytree(T1 / "rtl", made.design / "rtl", dirs_exist_ok=True)
    shutil.copy(T1 / "design.xdc", made.design / "design.xdc")
    buildable(made.design)
    monkeypatch.setattr(tools, "complete_findings", lambda *a: ([], []))              # the constraint rules are not what this is about
    yield made
    shutil.rmtree(runs, ignore_errors=True)


def test_a_refused_build_after_a_passing_one_does_not_pass_a_later_stage(t1) -> None:
    def gate(n: int) -> dict:
        built_check.record_pass(t1.design, visit=1)                  # stage 2's own check of changed RTL is not what this is about
        return gr.node_gate({"run_id": "b412", "stage": n, "visits": {"2": 1, str(n): 1}, "history": [], "evidence": {}})
    first = gate(5)
    assert t1.session.runner.built == 1 and first["fails"] == [], (first["fails"], first["detail"])                  # a build ran, and the stage passes on its reports
    (t1.design / "rtl" / "look.sv").write_text('module look; initial $system("true"); endmodule\n')
    out = gate(5)
    assert t1.session.runner.built == 1                                                               # refused: no build started
    assert out["fails"] and all("did not run" in f for f in out["fails"]), out["fails"]
    assert json.loads((t1.design / "build" / "base" / "gates.json").read_text())["pass"] is False and "refused" in out["detail"]
    (t1.design / "rtl" / "look.sv").unlink()
    assert gate(5)["fails"] == [] and t1.session.runner.built == 2                               # mended: built again


# ---- 2. the count -------------------------------------------------------------------------------------------------------------------------

TWO = "V2 failing_tests: [2] seed1:test_x.first_word, seed2:test_x.last_word (need 0)"


@pytest.mark.parametrize("line, message, told_", [
    (TWO, "[simulate] FAILED tests/test_x_rtl.py::first_word", False),
    (TWO, "[simulate] first_word failed; last_word failed", True),
    (TWO, "[simulate] first_word failed; last_word_2 failed", False),
    (TWO, "refused: calls that reach outside the simulator or tool:\ntests/test_x.py:3: os.system", False),
    ("V2 seeds_run: the simulation did not run: refused: x", "[simulate] the simulation did not run: refused: x", True),
    ("V2 seeds_run: the simulation did not run: refused: x", "[simulate] FAILED first_word", False),
    ("simulate: did not run: refused: x", "[simulate] FAILED first_word", False),
    ("simulate: did not run: the model contract fails", "[model contract] TypeError: x", True),
    ("simulate not passing", "[simulate] FAILED first_word", True),
])
def test_a_line_that_names_a_test_is_told_only_by_a_message_that_names_it(line, message, told_) -> None:
    assert told.holds(message, line) is told_


def test_an_old_failing_test_beside_a_refusal_is_counted_as_not_told(rt, monkeypatch) -> None:
    state = failed({"simulate": {"ok": False, "not_run": "refused: x", "text": "the simulation did not run: refused: x", "log": "the simulation did not run: refused: x"}})
    seen = visit(rt, monkeypatch, 2, **{**state, "fails": [*state["fails"], TWO]})
    assert "the simulation did not run: refused: x" in "".join(seen.values()) and "first_word" not in "".join(seen.values())
    assert [e["lines"] for e in events(rt, "not_told")] == [[TWO]]


def test_the_faults_of_the_count_are_in_the_summary(rt, monkeypatch) -> None:
    def broken(*a, **k):
        raise ValueError("planted")
    monkeypatch.setattr(told, "holds", broken)
    visit(rt, monkeypatch, 2, fails=["lint not passing"], owners={"rtl": ["[lint] a"]})
    assert events(rt, "told_error")
    assert gr.summary(rt, {"history": []})["told"]["told_errors"] == len(events(rt, "told_error"))


# ---- 3. the judge's note ------------------------------------------------------------------------------------------------------------------

FAILS_AT_2 = {"ok": False, "sim": "icarus", "first_failure": {"test": "test_a", "where": "test_told_rtl.py:2", "message": ["AssertionError"], "frames": []},
              "text": "tests/test_told_rtl.py:2: AssertionError"}


@pytest.mark.parametrize("sim, given", [
    (FAILS_AT_2, True),
    ({**FAILS_AT_2, "not_run": "refused", "first_failure": None, "text": "the simulation did not run: refused:\ntests/test_told_rtl.py:2: os.system"}, False),
    ({**FAILS_AT_2, "kind": "bench_build", "no_parameter": "WIDTH"}, False),
    ({**FAILS_AT_2, "kind": "time_limit"}, False),
])
def test_the_judges_note_is_given_only_for_a_check_that_ran_and_failed(rt, sim, given) -> None:
    bench(rt, 2, 10)                                             # finding 2 is about line 2
    st = judge.load_state(rt)
    for b in st["bench"]:
        b["delivered"] = True
    judge.save_state(rt, st)
    owners = judge_settle.route(rt, {"rtl": ["[simulate] x"]}, dict(sim))
    visits = [b.get("verifier_only") or 0 for b in judge.load_state(rt)["bench"]]
    assert (list(owners) == ["tests"]) is given and any(visits) is given, (owners, visits)


# ---- 5. once in a message -----------------------------------------------------------------------------------------------------------------

def test_a_repair_message_holds_each_failure_once(rt, monkeypatch) -> None:
    seen = visit(rt, monkeypatch, 2, **failed({"lint": {"ok": False, "text": "%Error: rtl/told.sv:7: only once", "log": "%Error: rtl/told.sv:7: only once"}}))
    assert seen["rtl"].count("rtl/told.sv:7: only once") == 1 and not events(rt, "not_told")


def test_the_repair_message_names_every_failing_test_before_the_log(rt, monkeypatch) -> None:
    names = [f"test_case_{i:02d}" for i in range(14)]
    checks = {"failing_tests": {"pass": False, "value": [f"seed{s}:test_x.{x}" for s in (1, 2) for x in names], "threshold": []},
              "planned_tests_missing": {"pass": False, "value": ["seed1:test_x.test_absent"], "threshold": []}}
    log = "FAILED test_case_00\n" + "note: of no interest\n" * 20000
    state = failed({"simulate": {"ok": False, "sim": "icarus", "text": log[-3000:], "log": cut.log(log)},
                    "verif": {"reached": "V1", "first_failed": "V2", "stages": {"V2": {"checks": checks}}}})
    said = "\n".join(visit(rt, monkeypatch, 2, **state).values())
    assert not events(rt, "not_told") and all(f"test_x.{x} (seed1 seed2)" in said for x in names) and "test_x.test_absent (seed1)" in said
    assert said.index("test_x.test_case_13") < said.index("FAILED test_case_00")


# ---- 7. the switches of the tool server ---------------------------------------------------------------------------------------------------

#: a file of the server's code that reads the environment through a variable -> the names it can read
THROUGH_A_VARIABLE = {
    "agent/core/skill_admission.py": {"FDA_SKILLS_UNPINNED"}, "flow/design_guard.py": {"FDA_GRADED_PATHS"},
    "agent/core/vivado_busy.py": {"FDA_VIVADO_WAIT_S", "FDA_VIVADO_POLL_S"}, "agent/graph/visit_cost.py": {"FDA_VISIT_COST"}, "flow/cocotb_run.py": set(),
    "flow/quartus/held_data.py": {"FDA_HELD_DATA"},
}
PER_CALL = "a tool sets it for the one process it starts"
GRAPH = "read by the graph's process only: no tool of the server calls that code"
MACHINE = "the machine's, not a switch: the CLI or tools.yaml gives it"
#: every other name the server's code reads, and why it is not handed on
NOT_HANDED_ON = {
    **dict.fromkeys(["FDA_B96_CASES", "FDA_CDC_INJECT_INFO", "FDA_CDC_INJECT_SEED", "FDA_CDC_INJECT_SKEW", "FDA_COVERAGE", "FDA_DIAG_SNAPSHOT", "FDA_FSM_TRACE", "FDA_HELD_DATA",
                     "FDA_LOCKSTEP", "FDA_MODEL_RECORD", "FDA_MUTANT_DIR", "FDA_MUTANT_ORIG", "FDA_SIM_BUILD_ROOT", "FDA_SIM_JOURNAL", "FDA_SIM_RESULTS_DIR",
                     "FDA_STOP_AFTER", "SIM", "HIL_LOCK_HELD", "MUTATION_ARITH_REF"], PER_CALL),
    **dict.fromkeys(["FDA_APPEND_ONLY_HISTORY", "FDA_FAILURE_KIND", "FDA_VISIT_COST", "FDA_GRADED_PATHS", "FDA_PROMPTS_DIR", "FDA_PROMPTS_UNPINNED"], GRAPH),
    **dict.fromkeys(["PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "TMPDIR", "PYTHONPATH", "LD_LIBRARY_PATH", "XDG_RUNTIME_DIR",
                     "DBUS_SESSION_BUS_ADDRESS", "VERILATOR_ROOT", "YOSYS_DATDIR"], MACHINE),
    "FDA_IN_SANDBOX": "the sandbox says it of itself", "FDA_SEALED": "the seal says it of itself",
    "FDA_RUN_DIR": "mcp_config sets it", "FDA_SKILL_ROUTING": "mcp_config sets it",
    "FDA_MUTATE_SANDBOX": "for the unit tests of flow/mutate.py", "FDA_REQUIRE_FORMAL": "for the tests of the arithmetic library", "TRACE_TODAY": "for tests",
}


def server_code() -> list[Path]:
    """The files the tool server's entry imports, directly or not (an import inside a function counts)."""
    def file_of(module: str) -> Path | None:
        p = ROOT / Path(*module.split("."))
        return next((f for f in (p / "__init__.py", p.with_suffix(".py")) if f.is_file()), None)
    todo, seen = ["agent.mcp_server.__main__", "agent.mcp_server.server"], set()
    while todo:
        module = todo.pop()
        f = file_of(module)
        if not f or f in seen or module.startswith(("agent.graph.run", "agent.models", "agent.claude_code_arm")):       # the graph and its models
            continue
        seen.add(f)
        parts = f.relative_to(ROOT).with_suffix("").parts
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.Import):
                todo += [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = ".".join([*(parts[:-node.level] if node.level else ()), *([node.module] if node.module else [])])
                todo += [base, *[f"{base}.{a.name}" for a in node.names]]
    return sorted(seen)


def names_read(f: Path) -> tuple[set[str], bool]:
    """The environment names a file reads by a literal or a constant of its own, and whether it reads any another way."""
    keys, tree = [], ast.parse(f.read_text())
    constant = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
                for t in n.targets if isinstance(t, ast.Name)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and n.args and ast.unparse(n.func) in ("os.environ.get", "os.environ.pop", "os.getenv"):
            keys.append(n.args[0])
        elif isinstance(n, ast.Subscript) and ast.unparse(n.value) == "os.environ":
            keys.append(n.slice)
        elif isinstance(n, ast.Compare) and any(ast.unparse(c) == "os.environ" for c in n.comparators):
            keys.append(n.left)
    names = [k.value if isinstance(k, ast.Constant) else constant.get(getattr(k, "id", "")) for k in keys]
    return {x for x in names if x}, None in names


def test_every_switch_the_tool_server_reads_is_handed_on_or_has_a_reason() -> None:
    read = set(runner.ENV_KEEP)                                   # what the server passes to the tools it starts
    for f in server_code():
        rel = str(f.relative_to(ROOT))
        names, by_variable = names_read(f)
        assert not by_variable or rel in THROUGH_A_VARIABLE, f"{rel} reads the environment through a variable: say which names in THROUGH_A_VARIABLE"
        read |= names | THROUGH_A_VARIABLE.get(rel, set())
    handed = set(arm.SERVER_SWITCHES)
    assert len(server_code()) > 100 and {"FDA_SIM_REASONS", "FDA_KNOWN_XDC", "FDA_STALE", "FDA_SIM_WALL_CAP_S", "FDA_VIVADO_WAIT_S"} <= read
    assert read - handed - set(NOT_HANDED_ON) == set(), "read by the server's code, not handed on, and no reason given"
    assert handed - read == set() and handed & set(NOT_HANDED_ON) == set()


def test_a_switch_set_to_0_reaches_the_server_and_no_key_does(rt, monkeypatch) -> None:
    for k in arm.SERVER_SWITCHES:
        monkeypatch.setenv(k, "0")
    monkeypatch.setenv("PLANTED_API_KEY", "not-a-real-value")
    env = arm.mcp_config(rt, gr.subagent_plan(rt, "rtl", "PROMPT", gr.role_allowed("rtl", 2), False))["mcpServers"][arm.MCP_NAME]["env"]
    assert all(env[k] == "0" for k in ("FDA_SIM_REASONS", "FDA_KNOWN_XDC", "FDA_STALE", "FDA_SIM_WALL_CAP_S", "FDA_VIVADO_WAIT_S"))
    assert "not-a-real-value" not in json.dumps(env)
    assert not [k for k in arm.SERVER_SWITCHES if any(w in k for w in ("KEY", "TOKEN", "SECRET", "PASS"))]
