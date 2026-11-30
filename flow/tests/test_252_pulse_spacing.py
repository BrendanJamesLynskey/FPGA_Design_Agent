"""Brief 252 item (aa): the closest spacing of pulses across a crossing.

1. flow/pulse_spacing.py: the formula (UG974 v2026.1) and its findings; STD-CDC-04 in flow/standards_check.py;
2. the bench: an xpm_cdc_pulse crossing passes a zero-delay simulation at a spacing the delay model then breaks (a lost pulse), and passes the delay model at the computed minimum."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
import yaml

needs_icarus = pytest.mark.skipif(shutil.which("iverilog") is None, reason="needs Icarus Verilog (the RTL job runs it)")

from flow import pulse_spacing as ps
from flow import standards_check as sc

FX = Path(__file__).parent / "fixtures" / "pulse_spacing_252"
SRC_NS, DST_NS = 10.0, 20.0          # 100 MHz into 50 MHz: minimum 10 + 2 x 20 = 50 ns = 5 source cycles


def test_formula_matches_the_ug974_rule_and_the_book_example():
    m = ps.min_spacing_ns(100.0, 50.0)
    assert m["ug974_ns"] == 50.0 and m["book_ns"] == 60.0
    b = ps.min_spacing_ns(322.27, 156.25)                       # the textbook example: 3 destination cycles = 19.2 ns
    assert abs(b["book_ns"] - 19.2) < 0.01 and abs(b["ug974_ns"] - (3.1031 + 12.8)) < 0.01
    fast = ps.min_spacing_ns(50.0, 200.0)                       # a slow source into a fast destination: the larger period is the source's
    assert fast["ug974_ns"] == 20.0 + 40.0 and fast["src_period_ns"] == 20.0
    assert ps.min_spacing_ns(100.0, 50.0, width_src_cycles=3)["ug974_ns"] == 70.0
    with pytest.raises(ValueError):
        ps.min_spacing_ns(0, 50)


ARCH = {"clock_domains": [{"name": "a", "clock": "clk_a", "freq_mhz": 100}, {"name": "b", "clock": "clk_b", "freq_mhz": 50}],
        "crossings": [{"from": "a", "to": "b", "signal": "go", "primitive": "xpm_cdc_pulse"}]}


def _one(x, spec=None):
    return ps.evaluate({**ARCH, "crossings": [{**ARCH["crossings"][0], **x}]}, spec)


def test_findings():
    assert _one({})[0]["code"] == "unstated" and _one({})[0]["level"] == "warn"
    assert _one({"min_spacing": "unknown"})[0]["code"] == "unknown" and _one({"min_spacing": "unknown"})[0]["level"] == "fail"
    assert _one({"min_spacing_ns": 49.9})[0]["code"] == "short" and _one({"min_spacing_ns": 49.9})[0]["level"] == "fail"
    assert _one({"min_spacing_ns": 50.0})[0]["code"] == "tight"           # AMD's minimum met, under 3 destination cycles
    assert _one({"min_spacing_ns": 60.0}) == []
    assert _one({"min_spacing_src_cycles": 4})[0]["code"] == "short" and _one({"min_spacing_src_cycles": 6}) == []
    assert _one({"min_spacing_ns": 100, "pulse_width_src_cycles": 1}) == []
    assert _one({"min_spacing_ns": 100}, {"pulse_spacing": {"unknown": True}}) == []            # the crossing's own figure wins over the spec's answer
    assert _one({}, {"pulse_spacing": {"unknown": True}})[0]["code"] == "unknown"               # the default answer forces a counter or FIFO
    assert _one({}, {"pulse_spacing": {"min_spacing_ns": 20.0}})[0]["code"] == "short"
    assert _one({}, {"pulse_spacing": {"min_spacing_ns": 20.0}})[0]["text"].count("spec.yaml") == 0
    arch = {**ARCH, "clock_domains": [{"name": "a", "clock": "clk_a"}, {"name": "b", "clock": "clk_b", "freq_mhz": 50}]}
    arch["crossings"] = [{**ARCH["crossings"][0], "min_spacing_ns": 80}]
    assert ps.evaluate(arch)[0]["code"] == "noclock"
    assert ps.evaluate({**ARCH, "crossings": [{"from": "a", "to": "b", "signal": "x", "primitive": "xpm_cdc_single"}]}) == []


RTL = """module m (input logic clk, input logic clk2, input logic d, output logic q);
    xpm_cdc_pulse #(.DEST_SYNC_FF(3), .RST_USED(0), .SIM_ASSERT_CHK(1)) u (.src_clk(clk), .src_pulse(d), .src_rst(1'b0), .dest_clk(clk2), .dest_pulse(q), .dest_rst(1'b0));
endmodule
"""


def _design(tmp_path, cross, spec=None):
    from flow.tests.test_standards_check import ARCH as BASE
    d = tmp_path / "designs" / "x"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / "m.sv").write_text(RTL)
    arch = {**BASE, "clock_domains": ARCH["clock_domains"], "crossings": [{**ARCH["crossings"][0], **cross}]}
    (d / "architecture.yaml").write_text(yaml.safe_dump(arch))
    (d / "build.yaml").write_text("top: m\npart: p\nsources: [designs/x/rtl/*.sv]\nconstraints: [designs/x/design.xdc]\n")
    if spec is not None:
        (d / "spec.yaml").write_text(yaml.safe_dump(spec))
    return d


def _rule(tmp_path, cross, spec=None):
    d = _design(tmp_path, cross, spec)
    return {r["id"]: r for r in sc.evaluate(d, tmp_path, stages=("rtl",))["rules"]}["STD-CDC-04"]


def test_standards_rule_fails_a_short_or_unknown_spacing_and_only_warns_when_unstated(tmp_path):
    assert _rule(tmp_path / "a", {"min_spacing_ns": 30})["status"] == "fail"
    assert _rule(tmp_path / "b", {"min_spacing": "unknown"})["status"] == "fail"
    r = _rule(tmp_path / "c", {})
    assert r["status"] == "warn" and "no closest pulse spacing" in r["warnings"][0]["message"]
    assert _rule(tmp_path / "d", {"min_spacing_ns": 200})["status"] == "pass"
    assert _rule(tmp_path / "e", {}, {"pulse_spacing": {"unknown": True, "source": "default"}})["status"] == "fail"


# ---------------------------------------------------------------- the bench under the delay model

def _run(spacing: int, seed: int | None, root: Path) -> bool:
    from flow import cocotb_run
    os.environ.update({"PS_SRC_NS": str(SRC_NS), "PS_DST_NS": str(DST_NS), "PS_SPACING": str(spacing), "PS_N": "120"})
    if seed:
        os.environ["FDA_CDC_INJECT_SEED"] = str(seed)
    else:
        os.environ.pop("FDA_CDC_INJECT_SEED", None)
    try:
        cocotb_run.run(f"pulse_xing_{spacing}_{seed}", "pulse_xing", [FX / "rtl" / "pulse_xing.sv"], "pulse_xing_tb", FX / "tb", seed=1, build_root=root)
        return True
    except AssertionError:
        return False
    finally:
        os.environ.pop("FDA_CDC_INJECT_SEED", None)


SEEDS = (1, 2, 3, 4)


@needs_icarus
def test_close_pulses_pass_a_plain_simulation(tmp_path):
    """The seeded fault: pulses 2 source cycles (20 ns) apart, one destination period. A zero-delay simulation does not show the loss."""
    assert _run(2, None, tmp_path)


@needs_icarus
def test_close_pulses_are_caught_under_the_delay_model(tmp_path):
    caught = [s for s in SEEDS if not _run(2, s, tmp_path)]
    assert caught, "the delay model never lost a pulse at a spacing of 2 source cycles"


@needs_icarus
@pytest.mark.parametrize("seed", SEEDS)
def test_the_minimum_spacing_passes_under_the_delay_model(seed, tmp_path):
    n = int(ps.min_spacing_ns(1000 / SRC_NS, 1000 / DST_NS)["ug974_ns"] / SRC_NS)
    assert n == 5
    assert _run(n, seed, tmp_path)
