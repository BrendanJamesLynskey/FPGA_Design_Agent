"""Brief 330 item 4: every grant of a board-programming action needs the bitstream check, not only a single-use one (a reusable grant from the policy file
is refused when the bitstream was never approved, or has changed). No model, no board: a file of bytes and a session stand-in."""
from __future__ import annotations

import types

import pytest

from agent.core import permissions as P
from agent.core.security import SecurityError


def _design(tmp_path, content=b"bitstream-A"):
    d = tmp_path / "design"
    (d / "build" / "base").mkdir(parents=True)
    (d / "build" / "base" / "top.bit").write_bytes(content)
    return d


def _session(tmp_path, d):
    run_dir = tmp_path / "run"
    run_dir.mkdir(exist_ok=True)
    return run_dir, types.SimpleNamespace(stage="configuration-and-debug", permissions_run_dir=run_dir, design=d)


def test_a_reusable_grant_with_no_approval_record_is_refused_and_says_so(tmp_path):
    d = _design(tmp_path)
    run_dir, s = _session(tmp_path, d)
    pol = P.Policy("ask", {}, "test", run_dir=run_dir)
    pol.grant(P.HW_APPROVAL_ACTIONS, "permissions.yaml")                     # reusable: not single_use
    assert not any(g.get("single_use") for g in pol.granted.values())
    with pytest.raises(SecurityError) as e:
        P.tool_gate(s, "program", {"variant": "base"})
    assert e.value.rule in ("hw-approval-used", "hw-approval-hash") and "approve again" in str(e.value)


def test_a_reusable_grant_with_a_changed_bitstream_is_refused(tmp_path):
    d = _design(tmp_path)
    run_dir, s = _session(tmp_path, d)
    pol = P.Policy("ask", {}, "test", run_dir=run_dir)
    P.approve_hardware(pol, run_dir, d, "run-1", "Brendan")
    pol.grant(P.HW_APPROVAL_ACTIONS, "permissions.yaml")                     # replaces the single-use grants with reusable ones
    (d / "build" / "base" / "top.bit").write_bytes(b"bitstream-B")
    with pytest.raises(SecurityError) as e:
        P.tool_gate(s, "bringup", {})
    assert e.value.rule == "hw-approval-hash" and "base/top.bit" in str(e.value)


def test_a_reusable_grant_with_the_approved_bitstream_passes_once(tmp_path):
    d = _design(tmp_path)
    run_dir, s = _session(tmp_path, d)
    pol = P.Policy("ask", {}, "test", run_dir=run_dir)
    P.approve_hardware(pol, run_dir, d, "run-1", "Brendan")
    pol.grant(P.HW_APPROVAL_ACTIONS, "permissions.yaml")
    P.tool_gate(s, "program", {"variant": "base"})
    with pytest.raises(SecurityError) as e:
        P.tool_gate(s, "program", {"variant": "base"})
    assert e.value.rule == "hw-approval-used"


def test_a_mode_that_allows_the_action_by_rule_is_still_not_bound(tmp_path):
    d = _design(tmp_path)
    run_dir, s = _session(tmp_path, d)
    P.Policy("full", {}, "test", run_dir=run_dir).save()
    P.tool_gate(s, "program", {"variant": "base"})                           # no grant, no record: Full allows by rule (329's stated behaviour)


def test_a_by_rule_grant_recorded_for_a_mode_is_not_bound_but_a_file_grant_beside_it_is(tmp_path):
    d = _design(tmp_path)
    run_dir, s = _session(tmp_path, d)
    pol = P.Policy("full", {}, "test", run_dir=run_dir)
    pol.grant(["program_board_sram"], "mode full", 9, "allowed without a pause", by_rule=True)
    P.tool_gate(s, "program", {"variant": "base"})                           # the mode's own rule: no approval record needed
    (tmp_path / "b").mkdir()
    run_dir2, s2 = _session(tmp_path / "b", d)
    pol2 = P.Policy("full", {}, "test", run_dir=run_dir2)
    pol2.grant(["program_board_sram"], "permissions.yaml")                   # a reusable grant, not by rule: bound even in a mode that would allow it
    with pytest.raises(SecurityError):
        P.tool_gate(s2, "program", {"variant": "base"})
