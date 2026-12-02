"""Brief 268: the portable target in the agent: the interview question and its answers, the harness-written settings file, the command-line flag, the stage-2
gate, the Navigator switch and the portable guidance text. No model call. A default (fpga) run is unchanged: the request goldens (test_08f) still pass."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from agent.core import prompts
from agent.graph import interview as I
from agent.graph import stages as ST
from flow import portable_setting as PS
from navigator.tests.test_103s2_navigator import TASK, env, make_rc      # noqa: F401  (the fixture and helpers of the navigator tests)


# ---- the interview ---------------------------------------------------------------------------------------------------------------
def test_a_request_that_names_another_system_asks_the_target_and_the_reset_style() -> None:
    spec, added = I.ensure_target_question("A small FIFO as IP for an ASIC flow, standard-cell, sky130", {})
    qs = spec["open_questions"]
    assert added and len(qs) == 2 and qs[0]["default"] == "portable" and qs[1]["default"] == "sync"
    assert "rtl.target" in qs[0]["reason"] and "not ASIC sign-off" in qs[0]["reason"]
    again, added2 = I.ensure_target_question("A small FIFO for an ASIC", spec)
    assert not added2 and again == spec                                  # asked once


@pytest.mark.parametrize("req", ["A UART receiver on the Nexys A7", "an FPGA block that drives LEDs", ""])
def test_an_fpga_request_asks_nothing(req: str) -> None:
    assert I.ensure_target_question(req, {}) == ({}, False)


def test_the_command_line_states_the_target_so_it_is_not_asked_but_the_reset_style_is() -> None:
    spec, added = I.ensure_target_question("a FIFO", {}, target="portable")
    assert added and [q["default"] for q in spec["open_questions"]] == ["sync"]
    assert I.ensure_target_question("a FIFO", {}, target="fpga") == ({}, False)


def test_answers_are_recorded_with_who_gave_them() -> None:
    spec, _ = I.ensure_target_question("IP for another system", {})
    rq = [dict(q, status="answered", answer=a, by=b) for q, a, b in zip(spec.pop("open_questions"), ["portable", "async_assert_sync_release"], ["human", "human"])]
    out = I.apply_target_answer({**spec, "resolved_questions": rq})
    assert out["rtl"] == {"target": "portable", "reset_style": "async_assert_sync_release", "source": {"target": "human", "reset_style": "human"}}
    rq[0]["by"] = "default"
    assert I.apply_target_answer({**spec, "resolved_questions": rq})["rtl"]["source"]["target"] == "default"
    rq[0]["answer"] = "fpga"
    assert I.apply_target_answer({**spec, "resolved_questions": rq})["rtl"]["target"] == "fpga"
    assert I.apply_target_answer({}) == {}                              # nothing asked, nothing recorded
    assert I.apply_target_answer({}, "portable")["rtl"] == {"target": "portable", "source": {"target": "command line"}}


def test_the_harness_settings_file_wins_over_a_spec_a_role_may_rewrite(tmp_path: Path) -> None:
    (tmp_path / "spec.yaml").write_text(yaml.safe_dump({"rtl": {"target": "fpga"}}))
    PS.write_settings(tmp_path, {"target": "portable", "reset_style": "async_assert_sync_release"}, {"target": "human"})
    r = PS.resolve(tmp_path)
    assert (r["target"], r["reset_style"], r["target_source"]) == ("portable", "async_assert_sync_release", PS.SETTINGS_FILE)
    assert yaml.safe_load((tmp_path / PS.SETTINGS_FILE).read_text())["rtl"]["source"]["target"] == "human"


# ---- the command line and the run record -------------------------------------------------------------------------------------------
def test_the_target_flag_and_config_field() -> None:
    from agent.__main__ import build_parser
    a = build_parser().parse_args(["run", "spec.md", "--target", "portable"])
    assert a.target == "portable" and build_parser().parse_args(["run", "spec.md"]).target is None
    with pytest.raises(SystemExit):
        build_parser().parse_args(["run", "spec.md", "--target", "asic"])
    from agent.graph.run import Config
    assert Config(spec_md=Path("s.md"), name="x").target == ""


# ---- the stage-2 gate ---------------------------------------------------------------------------------------------------------------
def test_the_gate_exists_only_for_a_portable_run() -> None:
    st = next(s for s in ST.MACHINE if s.n == 2)
    assert "portable" not in " ".join(st.gates)                        # the stage machine is unchanged: the gate is evidence-driven
    base = {"gates": ()}
    assert ST.exit_check(__import__("dataclasses").replace(st, gates=()), {}) == (True, [])
    ev = {"portable": {"findings": [{"code": "PORT-PRIM", "where": "rtl/a.sv:3", "message": "instance of vendor primitive BUFG", "fix": "x", "blocking": True}]}}
    ok, why = ST.exit_check(__import__("dataclasses").replace(st, gates=()), ev)
    assert not ok and why[0].startswith("portable PORT-PRIM rtl/a.sv:3") and ST.classify(st, why) == "rtl"
    ev["portable"]["findings"][0]["waived"] = {"reason": "x"}
    assert ST.exit_check(__import__("dataclasses").replace(st, gates=()), ev)[0]
    assert ST.portable_stage(None) == (True, [])


# ---- the guidance text ---------------------------------------------------------------------------------------------------------------
def _have_prompt() -> bool:
    try:
        prompts.load("graph/run/portable_note")
        return True
    except prompts.PromptUnavailable:
        return False


@pytest.mark.skipif(not _have_prompt(), reason="the knowledge checkout in use predates the portable prompt (it takes effect when the pin moves)")
def test_the_portable_note_is_formatted_with_the_reset_style_and_only_for_portable(tmp_path: Path) -> None:
    from types import SimpleNamespace
    from agent.graph.run import portable_note
    rt = SimpleNamespace(design=tmp_path, session=SimpleNamespace(root=PS.ROOT))
    assert portable_note(rt) == ""
    PS.write_settings(tmp_path, {"target": "portable", "reset_style": "async_assert_sync_release"})
    t = portable_note(rt)
    assert "async_assert_sync_release" in t and "<name>_mem" in t and "<name>_sync" in t and "{" not in t


def test_the_summary_says_which_evidence_applies(tmp_path: Path) -> None:
    from types import SimpleNamespace
    from agent.graph.run import portable_summary
    rt = SimpleNamespace(design=tmp_path, session=SimpleNamespace(root=PS.ROOT))
    assert portable_summary(rt) == {}                                  # a default run record is unchanged
    PS.write_settings(tmp_path, {"target": "portable"})
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "portable_gate.json").write_text(json.dumps({"findings": [{"blocking": True, "code": "PORT-RST"}], "not_run": {"portable_synth": "yosys not found"}}))
    s = portable_summary(rt)["portable"]
    assert s["portable_findings_open"] == 1 and s["checks_not_run"] == {"portable_synth": "yosys not found"}
    assert any("generic synthesis" in x for x in s["applies_to_a_non_fpga_user"]) and any("ASIC sign-off" in x for x in s["not_evidence"])


# ---- the Navigator switch ---------------------------------------------------------------------------------------------------------------
def test_the_navigator_switch_adds_the_flag_only_for_portable(env) -> None:     # noqa: F811
    from navigator.runctl import Refused
    rc, _runner, _sp = make_rc(env)
    argv, summ = rc.build({**TASK})
    assert "--target" not in argv and summ["rtl_target"] == "fpga"
    argv, summ = rc.build({**TASK, "target": "portable"})
    assert argv[argv.index("--target") + 1] == "portable" and summ["rtl_target"] == "portable"
    with pytest.raises(Refused):
        rc.build({**TASK, "target": "asic; rm -rf"})
    o = rc.options()["target"]
    assert [c["value"] for c in o["choices"]] == ["fpga", "portable"] and "any system" in o["choices"][1]["label"]
