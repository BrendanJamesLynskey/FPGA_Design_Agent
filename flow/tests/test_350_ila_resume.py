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


# --- the second fault the first one hid: probes.yaml with `pins: ["bin_reg[*]/Q"]` (a one-item list) -------------------------------------
# The agent wrote 3 of the 4 failing 333 designs this way; prepare.py put the list's Python text into probes.tcl, so debug.tcl looked for
# the pin pattern `['bin_reg[*]/Q']` and found 0 pins ("matched 0 pins, expected 10") once the IP step no longer stopped the build first.

import pytest
import yaml

from flow import prepare


def _tcl(tmp_path, pins) -> str:
    cfg = {"ila": {"name": "u_ila_0", "clock_net": "clk", "depth": 1024},
           "probes": [{"name": "bin", "pins": pins, "width": 10}, {"name": "en", "pins": "en_reg/Q", "width": 1}]}
    f = prepare.ROOT / "build" / "_test_350_probes.yaml"
    f.parent.mkdir(exist_ok=True)
    f.write_text(yaml.safe_dump(cfg))
    try:
        return prepare.probes_tcl(f)
    finally:
        f.unlink()


def test_a_string_pattern_is_written_as_is(tmp_path) -> None:
    assert "{bin} {bin_reg[*]/Q} 10" in _tcl(tmp_path, "bin_reg[*]/Q")


def test_a_one_item_list_is_the_same_as_the_string(tmp_path) -> None:
    assert _tcl(tmp_path, ["bin_reg[*]/Q"]) == _tcl(tmp_path, "bin_reg[*]/Q")
    assert "['" not in _tcl(tmp_path, ["bin_reg[*]/Q"])


def test_a_list_of_several_patterns_is_refused_with_the_reason(tmp_path) -> None:
    with pytest.raises(SystemExit, match="one pin pattern"):
        _tcl(tmp_path, ["a_reg[*]/Q", "b_reg[*]/Q"])
