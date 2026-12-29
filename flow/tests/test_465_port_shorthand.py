"""Brief 465: the standards scanner reads SystemVerilog's shorthand port connections (``.clk`` and ``.*``) as the connections they are. Before, both read
as an unconnected clock, so STD-CLK-01 accused a right design. A clock that is made inside the parent is still named, in each form."""

import pytest

from flow import standards_check as sc
from flow.tests.test_standards_check import failing, run

LEAF = """module leaf (input logic clk, input logic d, output logic q);
    always_ff @(posedge clk) q <= d;
endmodule
"""
FORMS = {"named": ".clk(clk), .d(d), .q(q)", "short": ".clk, .d, .q", "short_with_directive": ".clk\n`ifdef FORMAL\n , .f\n`endif\n , .d(d), .q", "star": ".*",
         "star_and_named": ".d(d), .*", "short_and_empty": ".clk, .d(d), .q()"}


def top(conns: str, clock: str = "", port: str = "clk") -> str:
    return LEAF + f"module m (input logic {port}, input logic en, input logic d, output logic q);\n{clock}    leaf u_leaf ({conns});\nendmodule\n"


@pytest.mark.parametrize("form", list(FORMS))
def test_a_right_design_passes(tmp_path, form):
    res = run(tmp_path, top(FORMS[form]))
    assert "STD-CLK-01" not in failing(res) and "STD-CLK-02" not in failing(res), res["STD-CLK-01"]["findings"]


DERIVED = {"logic": "    logic clk;\n    assign clk = pin & en;\n",
           "register": "    logic clk;\n    always_ff @(posedge pin) clk <= ~clk;\n"}


@pytest.mark.parametrize("how", list(DERIVED))
@pytest.mark.parametrize("form", list(FORMS))
def test_a_clock_made_in_the_parent_still_fails(tmp_path, form, how):
    arch = {"clock_domains": [{"name": "sys", "clock": "pin", "freq_mhz": 100}]}
    res = run(tmp_path, top(FORMS[form], DERIVED[how], "pin"), arch)
    said = " ".join(f["message"] for f in res["STD-CLK-01"]["findings"])
    assert "clock port clk is connected to clk, which is driven inside m" in said, said


@pytest.mark.parametrize("conns", [".d, .q", ".*", ".clk(), .d, .q", ".clk(), .*"])
def test_a_clock_port_with_nothing_on_it_still_fails(tmp_path, conns):
    """``.*`` connects a port only to a name the parent declares; here the clock is called ``pin``."""
    arch = {"clock_domains": [{"name": "sys", "clock": "pin", "freq_mhz": 100}]}
    said = run(tmp_path, top(conns, "", "pin"), arch)["STD-CLK-01"]["findings"]
    assert said and "nothing" in said[0]["message"], said


def test_a_top_clock_reached_only_by_shorthand_must_be_declared(tmp_path):
    arch = {"clock_domains": [{"name": "other", "clock": "clk2", "freq_mhz": 100}]}
    for i, form in enumerate(("named", "short", "star")):
        assert "STD-CLK-02" in failing(run(tmp_path / str(i), top(FORMS[form]), arch)), form


def test_the_connections_as_read():
    mods = sc.parse_modules(top(".clk, .d(d), .q()"), "x.sv")
    assert mods[1].instances[0]["conns"] == {"clk": "clk", "d": "d", "q": ""}


@pytest.mark.parametrize("conns", [".q(),\n`ifdef S\n .clk(),\n`else\n .clk(clk),\n`endif\n .d(d)", ".q(), .d(d),\n`ifdef S\n .clk()\n`else\n .clk(clk)\n`endif\n",
                                   ".q(), .d(d),\n`ifdef S\n .clk(clk)\n`else\n .clk()\n`endif\n"])
def test_a_clock_left_open_in_one_branch_is_seen(tmp_path, conns):
    said = run(tmp_path, top(conns))["STD-CLK-01"]["findings"]
    assert said and "nothing" in said[0]["message"], said


@pytest.mark.parametrize("conns", [".q(),\n`ifdef S .clk(clk), `else .clk(clk), `endif\n .d(d)", ".q(), .d(d),\n`ifdef S\n .clk(clk)\n`else\n .clk\n`endif\n"])
def test_a_clock_connected_in_both_branches_passes(tmp_path, conns):
    assert "STD-CLK-01" not in failing(run(tmp_path, top(conns)))
