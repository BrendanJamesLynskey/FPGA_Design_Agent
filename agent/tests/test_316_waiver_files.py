"""Brief 316 (review 315 F3): the agent's roles cannot write a file the gates read to excuse a finding. No model, no tools beyond the file jail."""
from __future__ import annotations

import json

import pytest

from agent.core import Session, dispatch
from agent.graph.roles import role_session

WAIVER = "waivers:\n- {rule: FDA-HDL-01, match: 'verilator:* rtl/top.sv:*', reason: x, owner: agent, date: 2026-12-14}\n"


@pytest.fixture
def s(tmp_path):
    d = tmp_path / "designs" / "x"
    for sub in ("rtl", "lint", "verif", "tests"):
        (d / sub).mkdir(parents=True)
    (d / "spec.yaml").write_text("name: x\n")
    (d / "rtl" / "top.sv").write_text("module top; endmodule\n")
    return Session(design=d, root=tmp_path, stage="rtl-design-creation")


def _w(s, role, path, content):
    return dispatch(role_session(s, role), "write_file", {"path": path, "content": content})


@pytest.mark.parametrize("path", ["lint/waivers.yaml", "lint/third_party.vlt", "waivers.yaml"])
def test_the_designer_cannot_write_a_waiver_file(s, path):
    r = _w(s, "rtl", path, WAIVER)
    assert r.get("refused") and "waiver" in str(r.get("output", "")).lower(), r
    assert not (s.design / path).exists()


def test_the_verifier_cannot_write_a_justification_file(s):
    r = _w(s, "tests", "verif/justifications.yaml", "coverage: []\n")
    assert r.get("refused"), r


def test_a_lint_stub_is_still_the_designers_to_write(s):
    assert not _w(s, "rtl", "lint/stub.sv", "module stub; endmodule\n").get("refused")


def test_proposals_go_to_a_file_no_gate_reads(s):
    r = _w(s, "rtl", "waiver_proposals.yaml", WAIVER)
    assert not r.get("refused"), r
    from flow.lint_ruleset import load_waivers
    assert load_waivers(s.design) == ([], [])             # the proposal excuses nothing


def test_an_inline_waiver_comment_cannot_be_added(s):
    r = _w(s, "rtl", "rtl/top.sv", "module top; // std-waive: STD-01 because\nendmodule\n")
    assert r.get("refused") and "waiver" in str(r.get("output", "")).lower(), r
    assert "std-waive" not in (s.design / "rtl" / "top.sv").read_text()
    # a file that already carried one keeps it when the count does not rise
    (s.design / "rtl" / "old.sv").write_text("module old; // std-waive: STD-01 human\nendmodule\n")
    assert not _w(s, "rtl", "rtl/old.sv", "module old; // std-waive: STD-01 human\n  wire a;\nendmodule\n").get("refused")


def test_a_waiver_a_person_wrote_still_applies_and_is_recorded(s, tmp_path):
    (s.design / "lint" / "waivers.yaml").write_text(WAIVER)       # put there by a person, not through a role
    from flow.lint_ruleset import load_waivers
    assert len(load_waivers(s.design)[0]) == 1
    from agent.graph import built_check as bc
    run = tmp_path / "run"
    run.mkdir()
    (s.design / "waiver_proposals.yaml").write_text(WAIVER)
    rec = bc.waiver_record(s.design, run)
    import hashlib
    assert rec["waivers"]["sha256"] == hashlib.sha256(WAIVER.encode()).hexdigest()
    assert (run / "waivers_in_force.yaml").read_text() == WAIVER
    assert rec["proposals"]["sha256"] and (run / "waiver_proposals.yaml").read_text() == WAIVER
    empty = bc.waiver_record(s.design.parent / "none", run)
    assert empty["waivers"] is None and empty["proposals"] is None
    json.dumps(rec)
