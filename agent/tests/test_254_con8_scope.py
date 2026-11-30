"""Brief 254 item 5 (hh from brief 253): FDA-CON-8 after a rewind to stage 1 on a core/top package.

Brief 253 (``results/253_spec_return_live/README.md``, plant_r6 and plant_r7): a spec return that rewound to stage 1 failed the stage 1 gate ``check_constraints``
on FDA-CON-8 every visit, because the pilot's ``spec.yaml`` lists the register core's bus ports (clk, rst, h_we, ..., written ``input``/``output``, with
"core module only" in the role text) and the board top has only the board ports. The gate does nothing on a first visit (no RTL yet), so the conflict shows only
after a rewind or at stage 3. The package is not wrong: its task text says the bench drives the core, so the spec must list the core's ports. The Clarifier is never
told to write ``direction: internal`` (brief 239's escape). So the check's scope is what changes: a spec port that is a port of another module of the design is the
core's, not the top's. A port found nowhere is still FDA-CON-8.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from agent.core import constraints as con
from agent.core import dispatch
from agent.tests.test_05c2_fixes import rt  # noqa: F401  (the runtime fixture)

ROOT = Path(__file__).resolve().parents[2]
BOARD = ROOT / "boards" / "kr260"
SPEC_253 = ROOT / "results" / "253_spec_return_live" / "records" / "plant_r9" / "spec.yaml"      # the committed spec of the 253 run that completed
TOP_PORTS = {"clk_25", "led", "sfp_tx_disable"}
CORE_PORTS = {"clk", "rst", "h_we", "h_re", "h_addr", "h_wdata", "h_rdata", "build_id"}


def test_the_253_spec_fails_the_old_scope_and_passes_the_new_one() -> None:
    spec = yaml.safe_load(SPEC_253.read_text())
    names = con.spec_port_names(spec)
    assert CORE_PORTS <= set(names)                                              # the spec lists the core's ports as plain input/output
    old = con.check_top_ports("p3_crc_engine_top", TOP_PORTS, names, None, BOARD, shell=False)
    assert sorted(x["message"].split("port ")[1].split(",")[0] for x in old if x["rule"] == "FDA-CON-8") == sorted(CORE_PORTS)
    new = con.check_top_ports("p3_crc_engine_top", TOP_PORTS, names, None, BOARD, shell=False, other_module_ports=CORE_PORTS)
    assert not [x for x in new if x["rule"] == "FDA-CON-8"]


def test_a_module_prefix_on_the_spec_name_is_read_by_its_last_word() -> None:
    names = con.spec_port_names({"ports": [{"name": "core: h_we", "direction": "input"}, {"name": "core.h_re", "direction": "input"}, {"name": "core: nope", "direction": "input"}]})
    f = con.check_top_ports("t", {"clk_25"}, names, None, BOARD, shell=False, other_module_ports={"h_we", "h_re"})
    assert [x["message"].split("port ")[1].split(",")[0] for x in f if x["rule"] == "FDA-CON-8"] == ["core: nope"]


def test_a_port_found_nowhere_is_still_reported() -> None:
    names = ["clk_25", "led", "sfp_tx_disable", "h_we", "nowhere"]
    f = con.check_top_ports("t", {"clk_25", "sfp_tx_disable"}, names, None, BOARD, shell=False, other_module_ports={"h_we", "h_re"})
    assert sorted(x["message"].split("port ")[1].split(",")[0] for x in f if x["rule"] == "FDA-CON-8") == ["led", "nowhere"]


TOP = """module core_top (input logic clk_25, output logic [1:0] led);
  core u (.clk(clk_25), .h_we(1'b0), .led_o(led));
endmodule
"""
CORE = """module core (input logic clk, input logic h_we, output logic [1:0] led_o);
endmodule
"""


def test_check_constraints_tool_accepts_the_core_ports_and_still_checks_the_top(rt) -> None:  # noqa: F811
    d = rt.session.design
    (d / "rtl").mkdir(exist_ok=True)
    for old in (d / "rtl").glob("*.sv"):
        old.unlink()
    (d / "rtl" / "core_top.sv").write_text(TOP)
    (d / "rtl" / "core.sv").write_text(CORE)
    ports = [{"name": n, "direction": "input"} for n in ("clk_25", "clk", "h_we")] + [{"name": "led", "direction": "output"}, {"name": "led_o", "direction": "output"}]
    (d / "spec.yaml").write_text(yaml.safe_dump({"ports": ports}))
    rel = d.relative_to(rt.session.root)
    (d / "build.yaml").write_text(yaml.safe_dump({"top": "core_top", "part": "xc7a100tcsg324-1", "sources": [f"{rel}/rtl/*.sv"], "constraints": [f"{rel}/design.xdc"]}))
    (d / "design.xdc").write_text("")
    r = dispatch(rt.session, "check_constraints", {})
    assert not [x for x in r["findings"] if x["rule"] == "FDA-CON-8"], r["findings"]
    (d / "spec.yaml").write_text(yaml.safe_dump({"ports": ports + [{"name": "sw", "direction": "input"}]}))
    r = dispatch(rt.session, "check_constraints", {})
    assert [x for x in r["findings"] if x["rule"] == "FDA-CON-8" and "sw" in x["message"]]
