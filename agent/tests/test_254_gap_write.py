"""Brief 254 item 1: every role that is told it may raise a gap report can write ``GAP_REPORT.yaml``.

Brief 253's live logs (``logs/b253_plant_p3_crc_engine_S1_r7.log``): the Designer tried to raise a gap and was refused: "the rtl sub-agent may not write
GAP_REPORT.yaml". The role jails (``agent/graph/roles.py``) listed no such file, so the spec return of brief 229 could not be started by a role at all.
"""

from __future__ import annotations

import pytest
import yaml

from agent.core.security import PathJail, SecurityError
from agent.graph.roles import RoleJail
from agent.graph import specreturn as SR

GAP = {"kind": "not_covered", "ids": ["REQ-21"], "situation": "a push one clock after h_re", "why_blocks": "the test must assert one reading",
       "proposed": "the read shows the value at h_re", "evidence": "rtl/core.sv line 40"}


@pytest.mark.parametrize("role", ["model", "tests", "rtl"])
def test_the_roles_the_note_reaches_may_write_and_read_the_gap_report(tmp_path, role):
    j = RoleJail(PathJail(tmp_path), role)
    assert j.resolve(SR.GAP_FILE, write=True) == (tmp_path / SR.GAP_FILE).resolve()
    (tmp_path / SR.GAP_FILE).write_text(yaml.safe_dump([GAP]))
    assert j.resolve(SR.GAP_FILE).is_file()
    gaps, probs = SR.load_gap_file(tmp_path, stage=2, raised_by=role)
    assert len(gaps) == 1 and not probs and gaps[0].raised_by == role


def test_the_clarifier_may_not(tmp_path):
    with pytest.raises(SecurityError, match="clarify sub-agent may not write GAP_REPORT.yaml"):
        RoleJail(PathJail(tmp_path), "clarify").resolve(SR.GAP_FILE, write=True)


def test_no_other_file_became_writable(tmp_path):
    for role, bad in (("model", "tests/x.py"), ("tests", "rtl/x.sv"), ("tests", "GAP_REPORT.yaml.bak")):
        with pytest.raises(SecurityError):
            RoleJail(PathJail(tmp_path), role).resolve(bad, write=True)
