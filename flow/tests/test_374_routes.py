"""Brief 374: the routes to a file that grades a run, through the tool server the Claude Code arm uses (flow/tests/soc_leak_probe.py, in this
process, under the suite's access-gate bypass). Needs the sandbox images; skips without them."""
import pytest

pytest.importorskip("jsonschema")          # the agent's packages: some CI jobs collect flow/tests without them
pytest.importorskip("mcp")

from agent.core.runner import SIM_IMAGE, SIM_IMAGE_VHDL, container_available
from flow.tests import soc_leak_probe as P


@pytest.mark.parametrize("hdl,image", [("sv", SIM_IMAGE), ("vhdl", SIM_IMAGE_VHDL)])
def test_no_route_reaches_a_marker_and_every_control_works(hdl, image, monkeypatch):
    if not container_available(image=image):
        pytest.skip(f"no docker image {image}")
    monkeypatch.setattr(P, "INPROCESS", True)
    rows = P.design_routes(hdl)
    assert rows and [r["route"] for r in rows if r["reached"]] == [], rows
    assert [(r["route"], r["control_text"]) for r in rows if not r["control"]] == []
