"""Shared by the two test files of brief 461: a page 1 and answers for the four-block pipeline of brief 382. No model, no private prompt text."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

EX = Path(__file__).resolve().parent / "fixtures" / "382_hpipe"
STUBS = {"graph/customer_pages/" + k: v for k, v in {
    "page_system": "STUB-PAGE", "page_mend": "\nSTUB-MEND\n{answer}\n{faults}", "page_earlier": "\nSTUB-EARLIER\n{page}", "readings_system": "STUB-READINGS",
    "fault_system": "STUB-FAULT", "fault_done": "\nSTUB-DONE\n{changed}", "fault_small": "\nSTUB-SMALL first=<{first}>", "fault_again": "\nSTUB-AGAIN\n{answer}\nWHY <{why}>",
    "judge_system": "STUB-JUDGE"}.items()}

LINES = [
    {"kind": "settled", "judge": "simulation", "line": "Each byte is doubled before it is added.", "quotes": ["Double each byte"],
     "check": "Send known bytes and compare the sums.", "must_fail_if": "A byte is added as it is."},
    {"kind": "settled", "judge": "simulation", "line": "The output word stays the same for as long as it waits to be taken, up to any number of clocks.", "quotes": ["valid/ready handshake"],
     "check": "Hold the output and watch the word until it is taken.", "must_fail_if": "The word changes while it waits."},
    {"kind": "settled", "judge": "files", "line": "The clock period is 10 ns.", "quotes": ["A small stream pipeline"], "check": "Read the constraint file.",
     "must_fail_if": "Another period is constrained.", "facts": [{"what": "clock_period_ns", "name": "clk", "value": "10"}]},
    {"kind": "decision", "line": "What does the result number do after the largest one?", "choices": ["Start again at 0 (proposed)", "Stop"], "quotes": ["running\nresult number"]},
    {"kind": "assumed", "line": "Width of the count of bytes", "value": "8 bits", "quotes": []},
]
PAGE = {"title": "Stream pipeline", "lines": LINES, "left_out": [{"what": "Reset of the sum", "why": "left out because of the page limit"}]}

DOUBLED = """FAULT: a byte is passed on as it is
FILE: scale.sv
<<<<<<< OLD
      if (s_valid) m_data <= {s_data, 1'b0};
=======
      if (s_valid) m_data <= {1'b0, s_data};
>>>>>>> NEW
"""
#: the word is right whenever it is taken and wrong before: the pipeline's own bench does not look then
MOVES = """FAULT: the word shown while it waits is not the word that is taken
FILE: rtl/fmt.sv
<<<<<<< OLD
  output reg  [15:0] m_word,
=======
  output wire [15:0] m_word,
>>>>>>> NEW
<<<<<<< OLD
  reg [4:0] seq;
=======
  reg [4:0] seq;
  reg [15:0] word_q;
  assign m_word = m_ready ? word_q : 16'hFFFF;
>>>>>>> NEW
<<<<<<< OLD
      m_word  <= '0;
      beats   <= '0;
    end else begin
      if (beat) beats <= beats + 8'd1;
      if (s_ready) begin
        m_valid <= s_valid;
        if (s_valid) begin
          m_word <= {seq, s_sum};
=======
      word_q  <= '0;
      beats   <= '0;
    end else begin
      if (beat) beats <= beats + 8'd1;
      if (s_ready) begin
        m_valid <= s_valid;
        if (s_valid) begin
          word_q <= {seq, s_sum};
>>>>>>> NEW
"""
WITNESS = """```python
PARAMS = {}
async def witness(dut, note):
    dut.in_valid.value, dut.in_data.value, dut.out_ready.value = 1, 3, 0
    for _ in range(40):
        await FallingEdge(dut.clk)
    note("word while it waits", dut.out_data.value)
    dut.out_ready.value = 1
    await Timer(1, "ns")
    note("word taken", dut.out_data.value)
```
"""


def as_json(page: dict) -> str:
    return "```json\n" + json.dumps(page) + "\n```"


class Model:
    """The scripted model. ``over``: tag -> answer, or an exception to raise. ``seen``: every (system, user, tag)."""

    def __init__(self, over: dict | None = None, page: dict = PAGE):
        self.over, self.page, self.seen = over or {}, page, []

    def __call__(self, system: str, user: str, tag: str) -> str:
        self.seen.append((system, user, tag))
        a = self.over.get(tag)
        if isinstance(a, BaseException):
            raise a
        if a is not None:
            return a
        if tag.startswith("page1"):
            return as_json(self.page)
        if tag == "readings":
            return json.dumps({"readings": [{"id": "L01", "reading": "It starts again at 0.", "file": "fmt.sv", "fragment": "seq    <= seq + 5'd1;"},
                                            {"id": "L05", "reading": "9 bits.", "file": "fmt.sv", "fragment": "reg [8:0] beats"}]})
        if tag.startswith("judge"):
            return json.dumps({"breaks_line": "yes", "why": "the recorded words differ"})
        return (DOUBLED if tag.startswith("fault_L02_") else MOVES) + WITNESS


def runtime(top: Path, root: Path, model: Model, runner=None, **cfg) -> SimpleNamespace:
    """What the pages need of a run: the pipeline as a finished design in ``<top>/hpipe``."""
    import shutil

    from agent.graph.llm import Meter
    design = top / "hpipe"
    if not design.exists():
        shutil.copytree(EX, design, ignore=shutil.ignore_patterns("__pycache__", "blocktests", "contracts.yaml"))
        (design / ".fda_no_shell").write_text("")
        from flow import srcorder
        (design / ".fda_no_shell").rename(design / srcorder.NO_SHELL_MARKER)
    return SimpleNamespace(cfg=SimpleNamespace(**{"customer_pages": "on", "customer_pages_limits": (), "interview": "off", **cfg}), run_id=top.name, run_dir=top, design=design, visit=1,
                           session=SimpleNamespace(root=root, runner=runner, stage=None, design=design), meter=Meter({"usd": 1.0}), resolver=None, pages_llm=model)
