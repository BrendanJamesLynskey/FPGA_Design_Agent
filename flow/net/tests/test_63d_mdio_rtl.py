"""ip_lib/mdio_master under cocotb + Icarus against a clause 22 PHY model (ip_lib/mdio_master/model.py) at three
MDC dividers, and its elaboration guards. NET_RTL_MDIO_MASTER points the tests at a seeded-fault copy."""
from __future__ import annotations

from pathlib import Path

import pytest

from flow import cocotb_run
from flow.net import sim

ROOT = Path(__file__).resolve().parents[3]
TB = ROOT / "ip_lib" / "mdio_master" / "tb"


@pytest.mark.parametrize("impl", ["base", "reg_in"])        # brief 286: reg_in registers the inputs once
@pytest.mark.parametrize("div", [32, 2, 5])
def test_mdio(div, impl):
    cocotb_run.run(f"mdio_div{div}_{impl}", "mdio_master", sim.rtl("mdio_master"), "mdio_cocotb", TB,
                   parameters={"DIV": div, "IMPL": f'"{impl}"'}, extra_env={"PYTHONPATH": str(ROOT), "MDIO_IMPL": impl})


@pytest.mark.parametrize("params", [{"DIV": 1}, {"DIV": 1025}])
def test_mdio_guards(params):
    bad, out = sim.elaborate_fails(sim.rtl("mdio_master"), "mdio_master", params)
    assert bad, out
