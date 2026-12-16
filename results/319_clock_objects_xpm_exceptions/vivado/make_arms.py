#!/usr/bin/env python3
"""Brief 319: write the XDC arms for p319_mux.v. 'flow' is what flow/known_constraints.py writes now for the declared mux (the generated clocks on its output and the group
on them) and for an async pair with the MMCM output named by clock_pin; 'src' is the group on the source clocks that main wrote before (brief 208's CLKMUX-SRC-GROUPED).
Usage: make_arms.py <out dir>"""
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from flow import known_constraints as KC  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
here = Path(__file__).parent
base = (here / "base.xdc").read_text()
with tempfile.TemporaryDirectory() as t:
    d = Path(t) / "d"
    (d / "rtl").mkdir(parents=True)
    shutil.copy(here / "p319_mux.v", d / "rtl" / "p319_mux.v")
    (d / "design.xdc").write_text(base)
    cfg = {"top": "p319_mux", "part": "xc7a35tcpg236-1", "sources": [str(d / "rtl" / "p319_mux.v")], "constraints": [str(d / "design.xdc")]}
    (d / "build.yaml").write_text(yaml.safe_dump(cfg))
    arch = {"clock_domains": [{"name": "clk0", "clock": "clk0_p"}, {"name": "clk1", "clock": "clk1_p"}, {"name": "mux", "clock": "clkm"},
                              {"name": "mmcm", "clock": "mm_g", "clock_pin": "u_mmcm/CLKOUT0"}],
            "clock_muxes": [{"instance": "u_mux", "primitive": "BUFGMUX_CTRL", "inputs": ["clk0", "clk1"], "output": "mux", "condition": "static", "reason": "test"}],
            "crossings": [{"from": "clk1", "to": "mmcm", "signal": "d", "primitive": "xpm_cdc_single"}]}
    (d / "architecture.yaml").write_text(yaml.safe_dump(arch))
    ctx = KC.Ctx(d, Path(t), cfg=cfg)
    plan = KC.clock_group_plan(ctx, [("design.xdc", base)])
    print(yaml.safe_dump({k: [{kk: vv for kk, vv in r.items() if kk != "reason"} for r in v] for k, v in plan.items()}, sort_keys=False, width=200))
    mux_lines = "\n".join(w["line"] for w in plan["written"] if w.get("mode") == "mux")
    (out / "arm_flow.xdc").write_text("# what the flow writes for the declared BUFGMUX_CTRL (brief 319, UG949 template)\n" + mux_lines + "\n")
(out / "arm_src.xdc").write_text("# what main wrote before brief 319: an exclusive group on the source clocks of the mux\n"
                                 "set_clock_groups -name fda_exclusive_clk0_clk1 -physically_exclusive -group [get_clocks -of_objects [get_ports {clk0_p}]] "
                                 "-group [get_clocks -of_objects [get_ports {clk1_p}]]\n")
(out / "arm_none.xdc").write_text("# no group\n")
