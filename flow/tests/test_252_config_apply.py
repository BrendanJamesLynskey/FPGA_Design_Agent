"""Brief 252 item (bb): a configuration value entering the fast path takes effect at a defined point (STD-CDC-03, flow/config_apply.py; advisory).

A fixture whose limit changes mid-frame is flagged and fails its bench; the staged fixture and the brief 188 design pass; every committed design is scanned for a failure."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
import yaml

needs_icarus = pytest.mark.skipif(shutil.which("iverilog") is None, reason="needs Icarus Verilog (the RTL job runs it)")

from flow import config_apply as ca
from flow import standards_check as sc
from flow.tests.test_standards_check import ARCH as BASE

ROOT = Path(__file__).resolve().parents[2]
FX = Path(__file__).parent / "fixtures" / "cfg_apply_252"
XING = {"from": "sys", "to": "fast", "signal": "configuration vector (limit, 16 bits)", "primitive": "xpm_cdc_handshake"}
FRAME = {"mode": "frame_boundary", "register": "limit_q", "staged": "cfg_limit", "qualifier": "frame_start"}


def _design(tmp_path, rtl_name: str, applied=None, signal=None):
    d = tmp_path / "designs" / "x"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / f"{rtl_name}.sv").write_text((FX / "rtl" / f"{rtl_name}.sv").read_text())
    x = {**XING, **({"applied": applied} if applied else {}), **({"signal": signal} if signal else {})}
    arch = {**BASE, "clock_domains": [{"name": "sys", "clock": "clk", "freq_mhz": 100}, {"name": "fast", "clock": "clk", "freq_mhz": 322}], "crossings": [x]}
    (d / "architecture.yaml").write_text(yaml.safe_dump(arch))
    (d / "build.yaml").write_text(f"top: {rtl_name}\npart: p\nsources: [designs/x/rtl/*.sv]\nconstraints: [designs/x/design.xdc]\n")
    return d


def _rule(tmp_path, rtl_name, applied=None, signal=None):
    d = _design(tmp_path, rtl_name, applied, signal)
    return {r["id"]: r for r in sc.evaluate(d, tmp_path, stages=("rtl",))["rules"]}["STD-CDC-03"]


def _codes(r):
    return [w["message"] for w in r.get("warnings", [])]


def test_live_register_with_a_frame_boundary_declaration_is_flagged(tmp_path):
    r = _rule(tmp_path, "limit_live", FRAME)
    assert r["status"] == "warn" and "on any clock" in _codes(r)[0] and "mid-frame" in _codes(r)[0]


def test_staged_register_passes(tmp_path):
    assert _rule(tmp_path, "limit_staged", FRAME)["status"] == "pass"


def test_undeclared_configuration_crossing_is_flagged_and_status_crossings_are_not(tmp_path):
    r = _rule(tmp_path / "a", "limit_staged")
    assert r["status"] == "warn" and "no stated point" in _codes(r)[0]
    for sig in ("transmit counters and timestamps", "GT status levels", "receive counters (576 bits)", "TX ppm controls (7 bits, static)"):
        assert _rule(tmp_path / sig.split()[0], "limit_staged", signal=sig)["status"] == "pass", sig


def test_declaration_problems(tmp_path):
    assert "no assignment" in _codes(_rule(tmp_path / "a", "limit_staged", {**FRAME, "register": "other_q"}))[0]
    assert "needs register" in _codes(_rule(tmp_path / "b", "limit_staged", {"mode": "commit", "qualifier": "x"}))[0]
    assert "needs a reason" in _codes(_rule(tmp_path / "c", "limit_staged", {"mode": "static"}))[0]
    assert _rule(tmp_path / "d", "limit_staged", {"mode": "static", "reason": "written while the generator is stopped"})["status"] == "pass"
    assert _rule(tmp_path / "e", "limit_staged", {"mode": "immediate", "reason": "kill acts at once"})["status"] == "pass"
    assert any("applied" in e for e in __import__("flow.architecture", fromlist=["x"]).check_architecture({**BASE, "crossings": [{**XING, "applied": {"mode": "whenever"}}]}))


def test_the_188_design_passes():
    r = {x["id"]: x for x in sc.evaluate(ROOT / "designs/b96_kr260_10g/rm_gp_itch", ROOT, stages=("rtl",))["rules"]}["STD-CDC-03"]
    assert r["status"] == "pass", r.get("warnings")


def test_188_without_its_commit_guard_is_flagged(tmp_path):
    """The 188 RTL with `if (h_wdata[M_COMMIT])` removed from the transfer statement."""
    src = (ROOT / "designs/b96_kr260_10g/rm_gp_itch/rtl/b96_core.sv").read_text()
    assert "if (h_wdata[M_COMMIT]) for" in src
    d = tmp_path / "designs" / "x"
    shutil_tree = __import__("shutil").copytree(ROOT / "designs/b96_kr260_10g/rm_gp_itch", d, ignore=__import__("shutil").ignore_patterns("host", "tests", "sim", "docs", "verif"))
    core = d / "rtl" / "b96_core.sv"
    core.write_text(src.replace("if (h_wdata[M_COMMIT]) for", "for", 1))
    r = {x["id"]: x for x in sc.evaluate(d, tmp_path, stages=("rtl",))["rules"]}["STD-CDC-03"]
    assert r["status"] == "warn" and "on any clock" in r["warnings"][0]["message"], r


# ---------------------------------------------------------------- the bench: the functional fault

def _sim(name: str, root: Path) -> bool:
    from flow import cocotb_run
    try:
        cocotb_run.run(name, name, [FX / "rtl" / f"{name}.sv"], "limit_tb", FX / "tb", seed=1, build_root=root)
        return True
    except AssertionError:
        return False


@needs_icarus
def test_live_limit_changes_mid_frame_in_simulation_and_staged_does_not(tmp_path):
    assert _sim("limit_staged", tmp_path)
    assert not _sim("limit_live", tmp_path)


def test_no_committed_design_fails_the_rule():
    """Advisory by construction: no finding of STD-CDC-03 is a failure. (The scan over every design is results/252_cdc_uptake/false_positive_scan.py.)"""
    for d in sorted((ROOT / "designs").glob("*/architecture.yaml")):
        r = {x["id"]: x for x in sc.evaluate(d.parent, ROOT, stages=("rtl",))["rules"]}["STD-CDC-03"]
        assert r["status"] in ("pass", "warn"), d
