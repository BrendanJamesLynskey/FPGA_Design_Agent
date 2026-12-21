"""Brief 350: the ILA debug build resumed from a synthesis checkpoint (build cache action resume_synth) must make its ILA IP
before open_checkpoint. create_ip needs a project and a design opened with open_checkpoint has none, so Vivado stopped with
"ERROR: [Ipptcl 7-1624] IP commands are only valid for RTL projects." (333 attempt 3, every Nexys task). No Vivado needed."""

from __future__ import annotations

import re
from pathlib import Path

FLOW = Path(__file__).resolve().parents[1]


def _resume_branch() -> str:
    tcl = (FLOW / "build.tcl").read_text()
    m = re.search(r'elseif \{\$resume_from eq "synth"\} \{(.*?)\n\}', tcl, re.S)
    assert m, "build.tcl has no resume_from synth branch"
    return m.group(1)


def test_resumed_ila_build_makes_the_ip_before_the_checkpoint_is_opened() -> None:
    body = _resume_branch()
    assert "make_ila_ip" in body, "a resumed ILA build never makes the ILA IP before open_checkpoint"
    assert body.index("make_ila_ip") < body.index("open_checkpoint")


def test_the_ip_is_made_in_a_project_of_its_own_when_none_is_open() -> None:
    dbg = (FLOW / "debug.tcl").read_text()
    m = re.search(r"proc make_ila_ip \{.*?\n\}\n", dbg, re.S)
    assert m, "debug.tcl has no make_ila_ip"
    body = m.group(0)
    assert "create_project -in_memory" in body and body.index("create_project") < body.index("create_ip")
    assert "close_project" in body


def test_insert_ila_ip_does_not_call_create_ip_itself() -> None:
    dbg = (FLOW / "debug.tcl").read_text()
    m = re.search(r"proc insert_ila_ip \{.*?\n\}\n", dbg, re.S)
    assert m and "create_ip" not in m.group(0)
