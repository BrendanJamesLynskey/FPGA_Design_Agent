"""Brief 465: one small board design per reusable library block (docs/reuse.md), written by a scripted stand-in for the model and taken through the
real graph. Used by ``test_465_reuse_rtl.py`` (to the end of stage 2, in CI) and, by hand, for the Vivado stages, which CI cannot run:

    python -m agent.tests.reuse_designs ce_sync --stop 4        # stages 0 to 4: synthesis, methodology, CDC
    python -m agent.tests.reuse_designs crc32_step --stop 8     # also place and route; no bitstream

Every design runs from the board's clock and reset button and shows its result on the 16 LEDs, so no pin is invented."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LED = "H17 K15 J13 N14 R18 V17 U17 U16 V16 T15 U14 T16 V15 V14 V12 V11".split()
SW = "J15 L16 M13 R15 R17 T18 U18 R13".split()

STUBS = """// Simulation-only stand-in for the AMD reset synchroniser; Vivado supplies the real one (SYNTHESIS is defined there).
`ifndef SYNTHESIS
/* verilator lint_off DECLFILENAME */
/* verilator lint_off UNUSEDPARAM */
/* verilator lint_off MULTITOP */
module xpm_cdc_async_rst #(parameter int DEST_SYNC_FF = 4, parameter int INIT_SYNC_FF = 0, parameter int RST_ACTIVE_HIGH = 0) (
    input logic src_arst, input logic dest_clk, output logic dest_arst);
    logic [DEST_SYNC_FF-1:0] s;
    always_ff @(posedge dest_clk) s <= {s[DEST_SYNC_FF-2:0], src_arst};
    assign dest_arst = s[DEST_SYNC_FF-1];
endmodule
`endif
"""

HEAD = """`default_nettype none
// {title}
module {top} (
    input  wire         CLK100MHZ,
    input  wire         CPU_RESETN,{sw}
    output logic [15:0] LED
);
    // the reset button arrives at any time: asserted and released in step with clk
    wire clk = CLK100MHZ;
    wire run;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (.src_arst(CPU_RESETN), .dest_clk(clk), .dest_arst(run));
    wire rst = ~run;
"""

#: entry -> the design: what the Designer writes round the block, the model's result for each update of the LEDs, and what the request asks for
DESIGNS: dict[str, dict] = {
    "crc32_step": {
        "top": "crcled", "title": "CRC-32 of blocks of 16 counted words, on the LEDs", "parameters": {"IMPL": "word"},
        "says": ["The words count up from 0, 32 bits each, one word a clock.", "A CRC-32 (IEEE 802.3) is taken over each block of 16 words.",
                 "The LEDs show the low 16 bits of the CRC of the last whole block."],
        "resources": {"lut": [50, 400], "ff": [60, 250], "bram_tile": 0, "dsp": 0},
        "rtl": """
    logic [31:0] word;
    wire         done_v;
    wire  [31:0] crc;
    logic        last;
    wire         first = word[3:0] == 4'd0;
    always_ff @(posedge clk) begin
        if (rst) begin
            word <= '0;
            last <= 1'b0;
        end else begin
            word <= word + 32'd1;
            last <= word[3:0] == 4'd15;
        end
    end
    crc32_step #(.IMPL("word")) u_crc (.clk, .rst, .in_valid(run), .crc_in(first ? 32'hFFFF_FFFF : crc), .data_in(word), .out_valid(done_v), .crc_out(crc));
    always_ff @(posedge clk) begin
        if (rst) LED <= '0;
        else if (done_v && last) LED <= ~crc[15:0];
    end
""",
        "model": """
    def result(self, n):
        import struct
        import zlib
        return zlib.crc32(struct.pack("<16I", *range(16 * n, 16 * n + 16))) & 0xFFFF
"""},
    "pipe_reg": {
        "top": "sumled", "title": "Running sum of a stalled stream, on the LEDs", "parameters": {"W": 32, "N": 1},
        "says": ["The words count up from 1, 32 bits each, offered in some clocks only.",
                 "The words pass one pipeline register whose receiver stalls in some clocks.",
                 "The LEDs show the low 16 bits of the sum of the words received."],
        "resources": {"lut": [20, 300], "ff": [80, 300], "bram_tile": 0, "dsp": 0},
        "rtl": """
    logic [31:0] word;
    logic [15:0] lfsr;
    wire         s_ready, m_valid;
    wire  [31:0] m_data;
    logic        offer;                       // held until the word is taken
    wire         unused_last, unused_user;    // the block's side signals, which this stream does not have
    wire  [3:0]  unused_keep;
    wire         unused_ok = &{1'b0, m_data[31:16]};      // the sum is kept in 16 bits
    wire         take = lfsr[3] | lfsr[7];
    always_ff @(posedge clk) begin
        if (rst) begin
            word  <= 32'd1;
            lfsr  <= 16'hACE1;
            offer <= 1'b0;
        end else begin
            lfsr <= {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};
            if (offer && s_ready) word <= word + 32'd1;
            if (!offer || s_ready) offer <= lfsr[0] | lfsr[5];
        end
    end
    pipe_reg #(.W(32), .N(1)) u_reg (
        .aclk(clk), .aresetn(run),
        .s_axis_tvalid(offer), .s_axis_tready(s_ready), .s_axis_tdata(word), .s_axis_tlast(1'b0), .s_axis_tkeep(4'hF), .s_axis_tuser(1'b0),
        .m_axis_tvalid(m_valid), .m_axis_tready(take), .m_axis_tdata(m_data), .m_axis_tlast(unused_last), .m_axis_tkeep(unused_keep), .m_axis_tuser(unused_user));
    always_ff @(posedge clk) begin
        if (rst) LED <= '0;
        else if (m_valid && take) LED <= LED + m_data[15:0];
    end
""",
        "model": """
    def result(self, n):
        return sum(range(1, n + 2)) & 0xFFFF
"""},
    "fir": {
        "top": "firled", "title": "A 16-tap filter of a counted ramp, on the LEDs", "parameters": {},
        "says": ["The 16 coefficients are 3k + 1 for k from 0 to 15, written once after reset.", "The samples count up from 0 in steps of 37, signed 16 bits, wrapping.",
                 "The LEDs show the low 16 bits of each filtered sample, with all samples before the first taken as 0."],
        "resources": {"lut": [50, 600], "ff": [80, 900], "bram_tile": [0, 8], "dsp": [1, 8]},
        "rtl": """
    logic        loading;
    logic [3:0]  k;
    logic [15:0] coef, sample;
    wire         c_ready, s_ready, m_valid;
    wire  [35:0] y;
    wire         unused_busy;
    wire         unused_ok = &{1'b0, y[35:16]};           // the LEDs show the low 16 bits
    always_ff @(posedge clk) begin
        if (rst) begin
            loading <= 1'b1;
            k       <= '0;
            coef    <= 16'd1;
            sample  <= '0;
        end else begin
            if (loading && c_ready) begin
                k    <= k + 4'd1;
                coef <= coef + 16'd3;
                if (k == 4'd15) loading <= 1'b0;
            end
            if (!loading && s_ready) sample <= sample + 16'd37;
        end
    end
    fir u_fir (.clk, .rst, .busy(unused_busy), .c_valid(loading), .c_ready, .c_data(coef), .c_last(k == 4'd15),
               .s_valid(!loading), .s_ready, .s_data(sample), .m_valid, .m_ready(1'b1), .m_data(y));
    always_ff @(posedge clk) begin
        if (rst) LED <= '0;
        else if (m_valid) LED <= y[15:0];
    end
""",
        "model": """
    def result(self, n):
        return sum((3 * k + 1) * 37 * (n - k) for k in range(16) if n >= k) & 0xFFFF
"""},
    "ce_sync": {
        "top": "switchled", "title": "Eight switches brought to the clock, and their changes counted", "parameters": {"W": 8, "STAGES": 2, "M": 2},
        "says": ["The eight switches are held levels that change at any time.", "LED[7:0] shows the switches, taken over into the clock domain.",
                 "LED[15:8] counts the changes seen, modulo 256."],
        "resources": {"lut": [2, 100], "ff": [30, 120], "bram_tile": 0, "dsp": 0},
        "rtl": """
    wire  [7:0] level;
    logic [2:0] settle;                       // the levels are not judged until the synchroniser has filled
    ce_sync #(.W(8), .STAGES(2), .M(2)) u_sync (.clk, .d(SW), .q(level));
    always_ff @(posedge clk) begin
        if (rst) begin
            LED    <= '0;
            settle <= '0;
        end else begin
            if (settle != 3'd7) settle <= settle + 3'd1;
            LED[7:0] <= level;
            if (settle == 3'd7 && level != LED[7:0]) LED[15:8] <= LED[15:8] + 8'd1;
        end
    end
""",
        "model": """
    def result(self, n):
        return self.count << 8 | (self.sw or 0)
"""},
}

MODEL = '''"""Behavioural model of {top}: what the LEDs show after each update."""


class Model:
    def __init__(self, **parameters):
        self.reset()

    def reset(self):
        self.n, self.sw, self.count = 0, None, 0
{result}
    def step(self, inputs=None):
        """One update of the LEDs. With switches: {{'sw': value}} for a level held long enough."""
        if inputs and "sw" in inputs:
            self.count = (self.count + (self.sw is not None and self.sw != inputs["sw"])) % 256
            self.sw = inputs["sw"]
            return {{"led": self.count << 8 | self.sw}}
        led = self.result(self.n)
        self.n += 1
        return {{"led": led}}
'''

BENCH_HEAD = '''"""Whole-design bench of {top}, against model.py."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from model import Model  # noqa: E402
'''

BENCH_RUN = '''

async def run(dut, updates):
    """The LEDs' sequence of different values from one reset, against the model's."""
    dut.CPU_RESETN.value = 0
    for _ in range(10):
        await FallingEdge(dut.CLK100MHZ)
    assert int(dut.LED.value) == 0, "reset clears the LEDs"
    model, want, got = Model(), [0], [0]
    for _ in range(updates):
        w = model.step()["led"]
        want += [w] if w != want[-1] else []
    dut.CPU_RESETN.value = 1
    for _ in range(60 * updates):
        await FallingEdge(dut.CLK100MHZ)
        v = int(dut.LED.value)
        got += [v] if v != got[-1] else []
        if len(got) >= len(want):
            break
    assert got == want, f"the LEDs differ: got {{got[:8]}} want {{want[:8]}}"


# req: {ids}
@cocotb.test()
async def after_reset(dut):
    cocotb.start_soon(Clock(dut.CLK100MHZ, 10, unit="ns").start())
    await run(dut, 40)


# req: {ids}
@cocotb.test()
async def random_resets(dut):
    cocotb.start_soon(Clock(dut.CLK100MHZ, 10, unit="ns").start())
    for _ in range(4):
        await run(dut, random.randrange(20, 60))
'''

BENCH_SW = '''

async def run(dut, levels):
    dut.CPU_RESETN.value, dut.SW.value = 0, levels[0]
    for _ in range(12):
        await FallingEdge(dut.CLK100MHZ)
    assert int(dut.LED.value) == 0, "reset clears the LEDs"
    dut.CPU_RESETN.value = 1
    model = Model()
    for i, v in enumerate(levels):
        dut.SW.value = v
        await Timer(random.randrange(200, 400) if i == 0 else random.randrange(100, 300), unit="ns")
        await FallingEdge(dut.CLK100MHZ)
        want = model.step({{"sw": v}})["led"]
        assert int(dut.LED.value) == want, f"level {{i}} ({{v:02x}}): the LEDs show {{int(dut.LED.value):04x}}, want {{want:04x}}"


# req: {ids}
@cocotb.test()
async def each_switch(dut):
    cocotb.start_soon(Clock(dut.CLK100MHZ, 10, unit="ns").start())
    await run(dut, [0, *[1 << i for i in range(8)], 0xFF, 0x00])


# req: {ids}
@cocotb.test()
async def random_levels(dut):
    cocotb.start_soon(Clock(dut.CLK100MHZ, 10, unit="ns").start())
    await run(dut, [random.randrange(256) for _ in range(300)])
'''

BENCH_TAIL = '''

def test_{top}():
    from flow import cocotb_run
    design = HERE.parents[1]
    cocotb_run.run("{top}", "{top}", sorted((design / "rtl").glob("*.sv")), "test_{top}_rtl", HERE.parent, seed=1)
'''


def files(entry: str, design: str) -> dict[str, str]:
    """Every file the roles write for this entry's design; ``design``: its folder, relative to the repository."""
    from flow import reuse
    d = DESIGNS[entry]
    top, sw = d["top"], entry == "ce_sync"
    decl = {"entry": entry, "version": reuse.library_record(entry)["version"], "parameters": d["parameters"]}
    says = [f"The board is a Nexys A7-100T with one clock `CLK100MHZ` at 100 MHz, a reset button `CPU_RESETN` that is low while pressed, {'eight switches `SW[7:0]`, ' if sw else ''}16 LEDs `LED[15:0]`.",
            f"The top module is `{top}`.", *d["says"], "The reset button clears the LEDs."]
    reqs = [{"id": f"REQ-{i:02d}", "text": t, "proof": ["simulation"], "from": [f"CUST-{i:02d}"]} for i, t in enumerate(says, 1)]
    ids = ", ".join(r["id"] for r in reqs)
    ports = [("CLK100MHZ", "input", 1, "CLK100MHZ, pin E3"), ("CPU_RESETN", "input", 1, "CPU_RESETN, pin C12")] + ([("SW", "input", 8, "SW[7:0]")] if sw else []) + [
        ("LED", "output", 16, "LED[15:0]")]
    spec = {"schema": "fpga-design-agent/spec/v0", "name": top, "title": d["title"], "source": "spec.md", "board": "nexys_a7_100t", "part": "xc7a100tcsg324-1", "top": top,
            "clocks": [{"name": "sys_clk_pin", "port": "CLK100MHZ", "freq_mhz": 100, "period_ns": 10.0}],
            "reset": {"port": "CPU_RESETN", "polarity": "active_low", "kind": "synchronous", "asynchronous_input": True},
            "ports": [{"name": n, "dir": "in" if i == "input" else "out", "width": w, "role": r, "iostandard": "LVCMOS33"} for n, i, w, r in ports],
            "parameters": {}, "behaviour": {"function": says},
            "registers": {"map": [{"offset": "none", "name": "none", "access": "none", "reset": "none", "bits": "the design has no register window"}]},
            "timing": {"clock_constraint": "10 ns on CLK100MHZ"}, "requirements": reqs, "open_questions": [], "assumptions": []}
    blocks = [{"name": "library", "purpose": "the library block", "reuse": decl}, {"name": "rest", "purpose": "what feeds it and shows its result"}]
    crossings = [{"from": "async", "to": "sys", "signal": "CPU_RESETN", "primitive": "xpm_cdc_async_rst"}] + (
        [{"from": "async", "to": "sys", "signal": "SW", "primitive": "ce_sync"}] if sw else [])
    arch = {"schema": "fpga-design-agent/architecture/v1", "blocks": blocks,
            "interfaces": [{"name": "data", "between": ["rest", "library"], "protocol": "simple"}, {"name": "leds", "between": ["rest", "external"], "protocol": "simple"}],
            "clock_domains": [{"name": "sys", "clock": "CLK100MHZ", "freq_mhz": 100.0}], "reset": {"synchronisers": ["xpm_cdc_async_rst"]},
            "crossings": crossings, "predicted_resources": d["resources"]}
    pin = lambda p, port: f"set_property -dict {{ PACKAGE_PIN {p} IOSTANDARD LVCMOS33 }} [get_ports {{ {port} }}];"      # noqa: E731
    asyn = "CPU_RESETN SW[*]" if sw else "CPU_RESETN"
    xdc = "\n".join([pin("E3", "CLK100MHZ"), "create_clock -add -name sys_clk_pin -period 10.00 -waveform {0 5} [get_ports { CLK100MHZ }];", pin("C12", "CPU_RESETN"),
                     *([pin(p, f"SW[{i}]") for i, p in enumerate(SW)] if sw else []), *[pin(p, f"LED[{i}]") for i, p in enumerate(LED)],
                     "set_property CFGBVS VCCO [current_design]", "set_property CONFIG_VOLTAGE 3.3 [current_design]",
                     "# asynchronous inputs: each goes straight into a synchroniser, so there is no arrival time to check",
                     f"set_input_delay -clock sys_clk_pin 0.000 [get_ports {{ {asyn} }}]", f"set_false_path -from [get_ports {{ {asyn} }}]",
                     "# the LEDs are read by eye", "set_output_delay -clock sys_clk_pin 0.000 [get_ports { LED[*] }]", "set_false_path -to [get_ports { LED[*] }]", ""])
    tests = ["each_switch", "random_levels"] if sw else ["after_reset", "random_resets"]
    names = [f"test_{top}_rtl.{t}" for t in tests]
    plan = {"schema": "fpga-design-agent/testplan/v1", "design": top, "spec": f"{design}/spec.yaml", "model": f"{design}/model.py",
            "bench": {"modules": [f"test_{top}_rtl"], "dir": f"{design}/tests"},
            "checkers": f"{design}/verif/checkers", "formal_dir": f"{design}/verif/formal",
            "thresholds": {"seeds_min": 1, "functional_bins_pct": 100, "cover_properties_pct": 100, "line_pct": 95, "toggle_pct": 80, "mutation_score_pct": 85},
            "requirements": [{"id": r["id"], "spec": [f"behaviour.function[{i}]"] + (["reset", "registers.map.none", "registers.unmapped"] if i == len(reqs) - 1 else []),
                              "tests": names} for i, r in enumerate(reqs)],
            "proof": [{"requirement": r["id"], "method": "simulation", "artefact": names[1]} for r in reqs]}
    bench = (BENCH_HEAD + (BENCH_SW if sw else BENCH_RUN) + BENCH_TAIL).format(top=top, ids=ids)
    dump = lambda x: yaml.safe_dump(x, sort_keys=False, width=160)      # noqa: E731
    return {"spec.md": f"# {d['title']}\n\n" + "\n".join(f"- {t}" for t in says) + "\n",
            "spec.yaml": dump(spec), "architecture.yaml": dump(arch), "design.xdc": xdc,
            "ARCHITECTURE.md": f"# {top}\n\n{d['title']}.\n\n## Block diagram\n\n```\nrest -> [{entry}] -> rest -> led\n```\n",
            "build.yaml": dump({"top": top, "part": "xc7a100tcsg324-1", "sources": [f"{design}/rtl/*.sv"], "constraints": [f"{design}/design.xdc"], "generics": {}}),
            "model.py": MODEL.format(top=top, result=d["model"]), f"tests/test_{top}_rtl.py": bench, "verif/testplan.yaml": dump(plan),
            f"rtl/{top}.sv": HEAD.format(title=d["title"], top=top, sw="\n    input  wire  [7:0]  SW," if sw else "") + d["rtl"] + "endmodule\n\n`default_nettype wire\n",
            "rtl/xilinx_sim_stubs.sv": STUBS}


WROTE = {"clarify": ("spec.yaml",), "model": ("model.py",), "tests": ("tests/", "verif/"),
         "architect": ("architecture.yaml", "ARCHITECTURE.md", "build.yaml", "design.xdc"), "rtl": ("rtl/",)}


def role_of(system: str) -> str:
    from agent.tests.prompt_checks import has
    if has(system, "8632ae844c432880151fc892a53c48a481556271e741731313ffc01e7f820c27:27"):
        return "clarify"
    if has(system, "e4be652be8848ef383971d6e8b43066f1a8addd11d31d17bdb6e9a461b909023:20"):
        return "model"
    if (has(system, "c1819ba15bddbbf6f654bd0e4e9c0a38a63c3873312c6fdd6dac7e8230a25dce:12")
            or has(system, "809582ceaa46bca363cc457baa25c43c06367074989c996d04aa816d74cd2d68:14")):
        return "tests"
    return "architect" if "Tested entries:" in system or "STUB-REUSE-ARCHITECT" in system else "rtl"


def client(entry: str, where: dict, seen: list, change=None):
    """The stand-in: each role writes its files of the design. ``change(role, visit, files)``: edits what is written (a planted fault)."""
    from agent.graph.llm import Reply
    visits: dict[str, int] = {}

    def reply(messages, tools=None, **kw):
        s = messages[0]["content"]
        s = s if isinstance(s, str) else "".join(b.get("text", "") for b in s)
        if messages[-1]["role"] == "tool":
            seen.append({"tool": str(messages[-1]["content"])[:2000]})
            return Reply("DONE", [])
        role = role_of(s)
        visits[role] = visits.get(role, 0) + 1
        seen.append({"role": role, "system": s, "user": str(messages[1]["content"]) if len(messages) > 1 else ""})
        todo = {n: c for n, c in files(entry, where["design"]).items() if n.startswith(WROTE[role])}
        if change:
            todo = change(role, visits[role], todo)
        return Reply("", [{"id": f"c{i}", "name": "write_file", "args": {"file_path": "/" + n, "content": c}} for i, (n, c) in enumerate(todo.items())],
                     prompt_tokens=100, completion_tokens=20, cost=0.0)
    return reply


def start(entry: str, stop: int, runner=None, change=None, run_id: str | None = None, **cfg):
    """(runtime, graph, thread config, what the stand-in was sent) of a new run; ``drive`` runs it."""
    import tempfile

    from agent.graph import run as gr
    where, seen = {}, []
    text = files(entry, "x")["spec.md"]
    with tempfile.TemporaryDirectory() as t:
        spec = Path(t) / "spec.md"
        spec.write_text(text)
        c = gr.Config(spec_md=spec, name=DESIGNS[entry]["top"], board="nexys_a7_100t", review="off", interview="off", stop_after=stop, verif_level="V2", no_shell=True,
                      docs="off", sim_only=stop <= 2, **{"reuse": "on", **cfg})
        rt = gr.new_runtime(c, client(entry, where, seen, change), run_id=run_id or time.strftime("reuse465-%H%M%S-") + entry, **({"runner": runner} if runner else {}))
    where["design"] = str(rt.design.relative_to(gr.ROOT))
    return rt, gr.build_graph(gr.checkpointer_for(rt.run_dir)), {"configurable": {"thread_id": rt.run_id}, "recursion_limit": 200}, seen


def drive(rt, graph, lg) -> dict:
    graph.invoke({"run_id": rt.run_id, "stage": 0, "visits": {}, "history": []}, lg)
    return graph.get_state(lg).values


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("entry", choices=sorted(DESIGNS))
    ap.add_argument("--stop", type=int, default=4)
    a = ap.parse_args(argv)
    rt, graph, lg, seen = start(a.entry, a.stop)
    print("RUN", rt.run_dir, flush=True)
    st = drive(rt, graph, lg)
    print("HISTORY", [(h["n"], h["passed"]) for h in st["history"]], "STOP", st.get("stop"))
    for h in st["history"]:
        if not h["passed"]:
            print("  FAILED", h["n"], json.dumps(h.get("fails"))[:3000])
    if not st["history"][-1]["passed"]:
        print("  ROLES", [x["role"] for x in seen if "role" in x], "\n  TOOLS", [x["tool"][:200] for x in seen if "tool" in x and "rote" not in x["tool"]])
        print("  SAID", str(st.get("detail"))[:3000])
    return 0 if st["history"][-1]["passed"] and st["history"][-1]["n"] == a.stop else 1


if __name__ == "__main__":
    sys.exit(main())
