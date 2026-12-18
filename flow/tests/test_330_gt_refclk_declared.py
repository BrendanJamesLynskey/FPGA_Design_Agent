"""Brief 330 item 5: a clock domain may declare `gt_refclk: true`; STD-CLK-05 uses the declaration before its name-and-frequency heuristic."""
from __future__ import annotations

import copy

from flow import architecture as A
from flow.tests.test_329_gt_refclk import ARCH, GTE4, PLAIN, run, failing


def arch_with(**fields):
    a = copy.deepcopy(ARCH)
    d = next(d for d in a["clock_domains"] if d.get("clock") == "gt_refclk_p")
    d.update(fields)
    return a


def test_the_declaration_names_the_port_and_says_it_was_declared(tmp_path):
    from flow.tests.test_329_gt_refclk import build
    d = build(tmp_path, PLAIN, xdc=None, arch=arch_with(gt_refclk=True, name="xcvr_ref", freq_mhz=200.0))
    from flow import standards_check as sc
    res = {r["id"]: r for r in sc.evaluate(d, tmp_path, stages=("rtl",))["rules"]}
    assert "STD-CLK-05" in failing(res)
    msg = " | ".join(f["message"] for f in res["STD-CLK-05"]["findings"])
    assert "gt_refclk_p" in msg and "declares gt_refclk: true" in msg and "no XDC pin yet" not in msg


def test_a_declared_false_wins_over_the_name_and_frequency_heuristic(tmp_path):
    res = run(tmp_path, PLAIN, xdc=None, arch=arch_with(gt_refclk=False))
    assert res["STD-CLK-05"]["status"] == "pass", res["STD-CLK-05"]


def test_with_no_declaration_the_heuristic_still_applies(tmp_path):
    res = run(tmp_path, PLAIN, xdc=None)
    assert "STD-CLK-05" in failing(res) and "no XDC pin yet" in " | ".join(f["message"] for f in res["STD-CLK-05"]["findings"])


def test_a_declared_gt_refclk_with_the_right_buffer_passes(tmp_path):
    res = run(tmp_path, GTE4, xdc=None, arch=arch_with(gt_refclk=True))
    assert res["STD-CLK-05"]["status"] == "pass"


def test_the_architecture_check_accepts_a_boolean_and_refuses_anything_else():
    assert not [e for e in A.check_architecture(arch_with(gt_refclk=True)) if "gt_refclk" in e]
    assert not [e for e in A.check_architecture(arch_with(gt_refclk=False)) if "gt_refclk" in e]
    bad = A.check_architecture(arch_with(gt_refclk="yes"))
    assert any("gt_refclk" in e and "true or false" in e for e in bad)
