"""Brief 376: in a ``--soc on`` run the standards check could not finish. Every run's standards check runs inside the sandbox (brief 374), and in a soc run
it then tried to start a second sandbox for Verilator (brief 337B3), importing ``agent``, which the sandbox does not hold: a traceback, no result, and
stage 2 could not pass. Found by the rehearsal, before a model was asked anything. Needs the sandbox image; skips without it."""
from __future__ import annotations

import shutil
import uuid

import pytest
import yaml

from agent.core.registry import dispatch
from agent.core.session import ROOT
from agent.graph import run as gr
from flow.softcpu import agent as A

pytestmark = pytest.mark.skipif(not A.sandbox_available(), reason="needs the sandbox image (the standards check of a run runs there)")

LATCH = """module mbv_console_top (input wire CLK100MHZ, input wire en, input wire d, output reg LED16_G);
  always @(*) if (en) LED16_G = d;
endmodule
"""


@pytest.fixture
def soc_rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=ROOT / "designs/t1_dimmer_counter/spec.md", name="soc_t", interview="off", soc="on")
    rt = gr.new_runtime(cfg, lambda messages, tools=None: None)      # no runner given: the run's own, the sandbox
    rt.session.stage = "rtl-design-creation"
    yield rt
    shutil.rmtree(runs, ignore_errors=True)


def test_the_standards_check_of_a_soc_run_finishes_and_runs_verilator(soc_rt):
    d = soc_rt.design
    rel = d.relative_to(ROOT).as_posix()
    (d / "rtl").mkdir(exist_ok=True)
    (d / "rtl/mbv_console_top.sv").write_text(LATCH)
    (d / "build.yaml").write_text(yaml.safe_dump({"top": "mbv_console_top", "part": "xc7a100tcsg324-1", "sources": [f"{rel}/rtl/*.sv"],
                                                  "soc": {"gpio_out_bits": 16, "gpio2_out_bits": 1}}))
    r = dispatch(soc_rt.session, "gates", {"kind": "standards"})
    assert "Traceback" not in r["output"] and r["gates"], r["output"][-1500:]
    assert "STD-LATCH-01" in r["output"] and "Verilator LATCH" in r["output"], r["output"][-3000:]
