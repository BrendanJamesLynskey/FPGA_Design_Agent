"""Brief 253: the plant hook for the live check of the spec-return path (no model is called)."""
from __future__ import annotations

from pathlib import Path

import yaml

from agent.graph import specreturn as S
from agent.tests.test_229_spec_return import gap_yaml, make_design


def _src(tmp_path: Path) -> Path:
    d = tmp_path / "src"
    d.mkdir()
    gap_yaml(d)
    return d / S.GAP_FILE


def test_off_when_unset(tmp_path):
    d = make_design(tmp_path)
    assert S.plant_from_env(d, 2, env={}) is None
    assert not (d / S.GAP_FILE).exists()


def test_planted_once_at_the_named_stage_and_labelled(tmp_path):
    d = make_design(tmp_path)
    src = _src(tmp_path)
    env = {S.PLANT_ENV: str(src), S.PLANT_STAGE_ENV: "2"}
    assert S.plant_from_env(d, 1, env=env) is None                      # not this stage
    assert S.plant_from_env(d, 2, env=env) == src.name
    assert yaml.safe_load((d / S.GAP_FILE).read_text())[0]["kind"] == "not_covered"
    assert S.read_state(d)["planted"]["stage"] == 2
    assert S.summary(d)["planted"]["file"] == src.name                  # the run record says planted
    (d / S.GAP_FILE).unlink()
    assert S.plant_from_env(d, 2, env=env) is None                      # once only: a later visit does not plant again


def test_a_report_a_role_wrote_is_not_overwritten(tmp_path):
    d = make_design(tmp_path)
    gap_yaml(d, situation="the role's own")
    assert S.plant_from_env(d, 2, env={S.PLANT_ENV: str(_src(tmp_path))}) is None
    assert "the role's own" in (d / S.GAP_FILE).read_text()


def test_planted_report_goes_through_the_whole_path(tmp_path):
    from agent.tests.test_229_spec_return import LLM, SPEC
    d = make_design(tmp_path)
    S.plant_from_env(d, 2, env={S.PLANT_ENV: str(_src(tmp_path))})
    out = S.handle(d, SPEC, 2, [], None, llm=LLM(), answers={"G1": "ignore a start while busy"}, raised_by="rtl")
    assert out.action == "rewind" and out.rewind_to == 1      # ARCHITECTURE.md cites REQ-02
    assert S.summary(d)["returns"] == 1 and S.summary(d)["planted"]


def test_a_kept_file_that_a_role_edited_counts_as_rewritten(tmp_path):
    """Brief 253: in the live planted run a new requirement no file cited rewound to stage 1 with every file locked; the roles then edited two of them
    and the summary still said 14 kept, 0 rewritten. A locked file whose hash changed is counted as rewritten, so the saving is not overstated."""
    from agent.tests.test_229_spec_return import LLM, SPEC
    d = make_design(tmp_path)
    gap_yaml(d, ids=[])
    amend = {"upsert": [{"id": "REQ-04", "text": "The design shall ignore a start pulse while a window is running.", "proof": ["simulation"]}], "delete": []}
    out = S.handle(d, SPEC, 2, [], None, llm=LLM(amend=amend), answers={"G1": "ignore it"}, raised_by="rtl")
    assert out.action == "rewind" and out.rewind_to == 1
    r0 = S.summary(d)["redone"][0]
    assert r0["rewritten_files"] == 0 and r0["kept_files"] > 0 and r0["kept_files_edited_anyway"] == 0
    (d / "rtl" / "ctl.sv").write_text("// edited by a role after the return\\nmodule ctl(input clk); endmodule\\n")
    r1 = S.summary(d)["redone"][0]
    assert r1["rewritten_files"] == 1 and r1["kept_files_edited_anyway"] == 1 and r1["kept_files"] == r0["kept_files"] - 1


def test_the_stage_rewound_to_starts_its_visits_from_zero():
    """Brief 253, live planted run 20261130-170650-09c0: stage 1 had two visits, a spec return from stage 2 rewound to it, and 'stage 1 visited more than 4 times'
    stopped the run three entries later. A spec return is not a repair attempt: the target's earlier visits belonged to the requirements before the answer."""
    from agent.graph.stages import visits_after_spec_return
    assert visits_after_spec_return({"0": 2, "1": 2, "2": 1}, 2, 1) == {"0": 2, "2": 0}
    assert visits_after_spec_return({"0": 2, "1": 2, "2": 3}, 2, 2) == {"0": 2, "1": 2, "2": 2}      # same-stage return: only the visit is given back
