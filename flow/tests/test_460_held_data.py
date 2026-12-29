"""Brief 460: a value held behind a synchronised enable is answered by a simulation of the design's own bench with monitors on it (flow/quartus/held_data.py).

The property: a right sender passes with the sentence that says what a simulation shows; one load that is not held goes to the RTL; a bench that does not exercise the crossing
goes to the test author; and a path that nothing watched fails. The lists of paths are SYNTHETIC; the designs are the seeded ones and a handshake written here.
"""
from __future__ import annotations

import json
import shutil
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.graph import review as RV  # noqa: E402
from agent.graph import run as GR  # noqa: E402
from agent.graph import stages as ST  # noqa: E402
from flow.quartus import crossings as X  # noqa: E402
from flow.quartus import gates as QG  # noqa: E402
from flow.quartus import held_data as H  # noqa: E402
from flow.quartus.project import sources_sha256  # noqa: E402
from flow.tests import test_458_quartus_crossings as T458  # noqa: E402

FAULTS = ROOT / "flow" / "quartus" / "proof" / "faults"
BUS8 = [f"hold[{i}] to got[{i}]" for i in range(1, 8)] + ["req to got[0]"]             # synthesis merged hold[0] into req
WIDE = [f"hold[{i}] to got[{i}]" for i in range(40)]


def simulator() -> None:
    if not shutil.which("iverilog"):
        pytest.skip("needs Icarus Verilog (CI runs this file where it is, beside brief 382's)")


def prep(top: str, *files: Path) -> dict:
    return {"top": top, "files": [str(f) for f in files], "sources_sha256": sources_sha256(list(files))}


def seeded(name: str, held: list[str], monkeypatch, ns: str = "20 13.7", us: int = 110) -> dict:
    simulator()
    d = next(FAULTS.glob(name + "_*"))
    monkeypatch.setenv("TWO_CLOCKS_NS", ns)
    monkeypatch.setenv("TWO_CLOCKS_US", str(us))
    e = H.check(held, prep(f"{d.name}_top", ROOT / "shell/rtl/sync2.sv", *d.glob("*.sv")), H.tests_of(d), 300)
    assert {p for r in e["rows"] for p in r["pairs"]} == set(held)
    return e


def verdicts(e: dict) -> set[str]:
    return {r["verdict"] for r in e["rows"]}


# ---- the seeded designs, each clock once the faster -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("ns", ["20 13.7", "20 31.3"])
@pytest.mark.parametrize("name,held,verdict", [("f35", BUS8, "held"), ("f43", WIDE, "held"), ("f41", BUS8[:7], "moved"), ("f44", BUS8[:7], "moved")])
def test_the_simulation_tells_a_right_sender_from_a_wrong_one(monkeypatch, name, held, verdict, ns):
    e = seeded(name, held, monkeypatch, ns)
    assert verdicts(e) == {verdict}
    if verdict == "moved":
        assert "got[]" in e["rows"][0]["text"] and " ns of the simulation" in e["rows"][0]["text"]


@pytest.mark.parametrize("ns,us,said", [("20 13.7", 2, "0 load(s)"), ("20 20", 110, "whole numbers"), ("20 40", 110, "whole numbers"), ("40 20", 110, "whole numbers"), ("20 30", 110, "whole numbers"), ("40 30", 110, "whole numbers"),
                                        ("20 0", 110, "0 load(s)"), ("0 20", 110, "0 load(s)"), ("20 13.7", 70, "3 load(s)")])
def test_a_bench_that_does_not_exercise_the_crossing_is_the_test_authors(monkeypatch, ns, us, said):
    e = seeded("f35", BUS8, monkeypatch, ns, us)
    assert verdicts(e) == {"few"} and e["rows"][0]["text"].startswith(H.BENCH) and said in e["rows"][0]["text"] and "4 loads" in e["rows"][0]["text"]


def test_a_register_with_no_name_in_the_rtl_has_no_answer(monkeypatch):
    e = seeded("f35", [*BUS8, "hold[1] to state.IDLE"], monkeypatch)
    assert {r["verdict"] for r in e["rows"] if "hold[1] to state.IDLE" in r["pairs"]} == {"none"}


# ---- a handshake below the top: instances, a reset, a clear after use, a falling edge, an output register ------------------------------------

RTL = """
module tx (input logic ck_a, rst_n, ack_s, output logic req, output logic [3:0] val);
  always_ff @(negedge rst_n or posedge ck_a)
    if (!rst_n) begin req <= 1'b0; val <= 4'd0; end
    else if (!req && !ack_s) begin req <= 1'b1; val <= val + 4'd5; end
    else if (req && ack_s) begin req <= 1'b0; WRONG end
endmodule
module rx (input logic clk_b, rst_n, req_s, input logic [3:0] val, output logic ack, output logic [3:0] q);
  always_ff @(negedge clk_b or negedge rst_n)
    if (!rst_n) begin q <= 4'd0; ack <= 1'b0; end
    else begin
      ack <= req_s;
      if (req_s && !ack) q <= val; else if (!req_s) q <= '0;   // cleared after use, while the sender may already move on
    end
endmodule
module core (input logic clk_a, clk_b, rst_n, output logic [3:0] q);
  logic req, ack, req_s, ack_s; logic [3:0] val; logic [1:0] ra, rb;
  always_ff @(posedge clk_a) ra <= {ra[0], ack};
  always_ff @(negedge clk_b) rb <= {rb[0], req};
  assign ack_s = ra[1]; assign req_s = rb[1];
  tx u_tx (.ck_a(clk_a), .*); rx u_rx (.*);
endmodule
module other (input logic clk_a, clk_b, rst_n, output logic [3:0] q);
  assign q = '0;
endmodule
module board (input logic clk_a, clk_b, rst_n, output logic [3:0] q);
  core u_core (.*);
endmodule
"""
BENCH = """
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import Timer
from pathlib import Path

@cocotb.test()
async def go(dut):
    dut.rst_n.value = 0
    cocotb.start_soon(Clock(dut.clk_a, {a}, unit="ps").start())
    cocotb.start_soon(Clock(dut.clk_b, {b}, unit="ps").start())
    await Timer(100, unit="ns")
    dut.rst_n.value = 1
    await Timer(5, unit="us")
    assert {ok}

def test_go():
    from flow import cocotb_run
    d = Path(__file__).resolve().parents[1]
    cocotb_run.run("held_hs", "{top}", [d / "rtl" / "all.sv"], "test_hs_rtl", d / "tests")
"""
HS = [f"core:u_core|tx:u_tx|val[{i}] to core:u_core|rx:u_rx|q[{i}]~reg0" for i in range(4)]


def handshake(tmp: Path, wrong: str = "", top: str = "board", a: int = 20000, b: int = 13700, ok: str = "True", held: list[str] = HS) -> dict:
    simulator()
    for d in ("rtl", "tests"):
        (tmp / d).mkdir(parents=True)
    (tmp / "rtl" / "all.sv").write_text(RTL.replace("WRONG", wrong))
    (tmp / "tests" / "test_hs_rtl.py").write_text(BENCH.format(a=a, b=b, top=top, ok=ok))
    return H.check(held, prep("board", tmp / "rtl" / "all.sv"), H.tests_of(tmp), 300)


@pytest.mark.parametrize("top", ["board", "core"])                 # a bench of the module below the top watches the same registers
@pytest.mark.parametrize("a,b", [(20000, 13700), (20000, 31300), (10000, 97300)])
def test_a_right_handshake_is_held(tmp_path, top, a, b):
    e = handshake(tmp_path, top=top, a=a, b=b)
    assert verdicts(e) == {"held"}, e["rows"]


# ---- clocks that stop, resets in the middle, and the ways an always block is written ------------------------------------------------------------

PAIR = """
module pair (input logic ca, cb, rst, stop, output logic [3:0] q);
  logic [3:0] d; logic req; logic [5:0] n; logic [2:0] s;
  always_ff @(posedge ca) if (rst) begin d <= 0; req <= 0; n <= 0; end else begin n <= n + 1; if (n == 63) begin req <= ~req; d <= d + 4'd5; end MOVE end
  always_ff @(posedge cb) if (rst) s <= 0; else s <= {s[1:0], req};
  LOAD
endmodule
"""
PAIR_BENCH = """
import cocotb
from cocotb.triggers import Timer
from pathlib import Path

async def clock(sig, half, dut=None):
    while True:
        await Timer(half, unit="ps")
        if dut is None or not int(dut.stop.value):
            sig.value = 1 - int(sig.value)

@cocotb.test()
async def go(dut):
    dut.ca.value = dut.cb.value = dut.stop.value = 0
    dut.rst.value = 1
    cocotb.start_soon(clock(dut.ca, 10000, dut))
    cocotb.start_soon(clock(dut.cb, 6850))
    await Timer(200, unit="ns")
    dut.rst.value = 0
    {body}

def test_go():
    from flow import cocotb_run
    d = Path(__file__).resolve().parents[1]
    cocotb_run.run("held_pair", "pair", [d / "rtl" / "all.sv"], "test_pair_rtl", d / "tests")
"""
RUN = "await Timer(14, unit='us')"
STOPS = "old = 0\n    for _ in range(1500):\n        await Timer(10, unit='ns')\n        if int(dut.req.value) != old: old = 1 - old; dut.stop.value = 1; await Timer(100, unit='ns'); dut.stop.value = 0"
RESETS = "for k in range(40):\n        await Timer(1500 + 37 * k, unit='ns')\n        dut.rst.value = 1\n        await Timer(90, unit='ns')\n        dut.rst.value = 0"
LOAD = "always_ff @(posedge cb) if (rst) q <= 0; else if (s[2] != s[1]) q <= d;"


def pair(tmp: Path, load: str = LOAD, body: str = RUN, move: str = "", dst: str = "q") -> dict:
    simulator()
    for d in ("rtl", "tests"):
        (tmp / d).mkdir(parents=True)
    (tmp / "rtl" / "all.sv").write_text(PAIR.replace("LOAD", load).replace("MOVE", move))
    (tmp / "tests" / "test_pair_rtl.py").write_text(PAIR_BENCH.format(body=body))
    return H.check([f"d[{i}] to {dst}[{i}]" for i in range(4)], prep("pair", tmp / "rtl" / "all.sv"), H.tests_of(tmp), 300)


def test_loads_while_the_sending_clock_stands_still_do_not_count(tmp_path):
    e = pair(tmp_path, body=STOPS, move="if (n != 63) d <= d + 4'd3;")
    assert verdicts(e) == {"few"}, e["rows"]


def test_a_reset_in_the_middle_of_a_right_design_is_not_a_fault(tmp_path):
    e = pair(tmp_path, body=RESETS)
    assert verdicts(e) == {"held"}, e["rows"]


@pytest.mark.parametrize("load,dst", [
    ("always_ff @(posedge cb) q <= (s[2] != s[1]) ? d : q;", "q"),
    ("always @(posedge cb) #1 q <= (s[2] != s[1]) ? d : q;", "q"),
    ("logic x; always_ff @(posedge cb) if (rst) {x, q} <= 0; else if (s[2] != s[1]) {x, q} <= {s[0], d};", "q"),
    ("struct packed {logic v; logic [3:0] data;} r; assign q = r.data; always_ff @(posedge cb) if (rst) r <= 0; else if (s[2] != s[1]) r <= {1'b1, d};", "r.data"),
    ("wire phy_rxc = cb; wire rst_n = ~rst; always_ff @(negedge rst_n or posedge phy_rxc) if (!rst_n) q <= 0; else if (s[2] != s[1]) q <= d;", "q"),
    ("logic [1:0] st; always_ff @(posedge cb) begin st <= {1'b0, s[2] != s[1]}; case (st) 2'd1: q <= d; default: ; endcase if (rst) q <= 0; end", "q"),
    ("for (genvar i = 0; i < 1; i++) begin : g logic [3:0] v; always_ff @(posedge cb) begin : w v <= (s[2] != s[1]) ? d : v; end end assign q = g[0].v;", "g[0].v"),
])
def test_the_ways_a_register_is_written(tmp_path, load, dst):
    e = pair(tmp_path / "a", load, dst=dst)
    assert verdicts(e) == {"held"}, e["rows"]
    e = pair(tmp_path / "b", load, dst=dst, move="if (n != 63) d <= d + 4'd3;")
    assert verdicts(e) == {"moved"}, e["rows"]


def test_text_that_looks_like_a_monitors_does_not_count(tmp_path):
    e = pair(tmp_path, body="print('FDA_HELD on 0'); print('FDA_HELD enough 0')")
    assert verdicts(e) == {"few"}, e["rows"]


def test_a_bench_of_another_module_shows_nothing(tmp_path):
    e = handshake(tmp_path, top="other", held=HS)
    assert verdicts(e) == {"few"} and "simulation top" in e["rows"][0]["text"]


def test_tests_that_fail_are_no_evidence(tmp_path):
    e = handshake(tmp_path, ok="False")
    assert verdicts(e) == {"none"} and "do not pass" in e["rows"][0]["text"]


def test_files_changed_since_the_build_are_no_evidence(tmp_path):
    p = tmp_path / "a.sv"
    p.write_text("module a; endmodule\n")
    was = prep("a", p)
    p.write_text("module a; wire x; endmodule\n")
    assert verdicts(H.check(HS, was, [], 10)) == {"none"}


def test_a_name_the_simulator_cannot_find_is_no_evidence(tmp_path):
    e = handshake(tmp_path, held=[p.replace("|tx:u_tx|", "|tx:u_gone|") for p in HS])
    assert verdicts(e) == {"none"} and "u_gone" in e["rows"][0]["text"]


def test_no_test_at_all_is_the_test_authors(tmp_path):
    p = tmp_path / "all.sv"
    p.write_text(RTL)
    assert verdicts(H.check(HS, prep("board", p), [], 10)) == {"few"}


# ---- what the gates make of it --------------------------------------------------------------------------------------------------------------

def judged(tmp: Path, verdict: str, text: str = "said", sha: str | None = None) -> dict:
    T458.build(tmp, **{**T458.crossing(), "lines": T458.HELD})
    d = tmp / "build"
    sha = sha or json.loads((d / "prepare.json").read_text())["sources_sha256"]
    (d / H.EVIDENCE).write_text(json.dumps({"held": ["bus to d"], "sources_sha256": sha, "rows": [{"pairs": ["bus to d"], "verdict": verdict, "text": text}]}))
    return QG.evaluate(d)


def test_held_data_passes_and_the_customer_reads_what_it_does_not_show(tmp_path):
    r = judged(tmp_path, "held")
    assert not T458.failed(r) and r["gates"][X.CROSSINGS] is True
    page = RV.not_judged_html(ST.not_judged_lines({"gates_base": r}))
    assert H.LIMIT in page and "bus to d" in page


@pytest.mark.parametrize("verdict,sha", [("moved", None), ("few", None), ("none", None), ("something else", None), ("held", "1" * 64)])
def test_every_other_answer_fails(tmp_path, verdict, sha):
    r = judged(tmp_path, verdict, sha=sha)
    assert T458.failed(r) == {X.CROSSINGS} and X.HELD_LIMIT not in r["not_judged"]


@pytest.mark.parametrize("text", ["", "{", "[]", '{"rows": 3}'])
def test_evidence_that_cannot_be_read_fails_and_is_sent_to_no_role(tmp_path, text):
    judged(tmp_path, "held")
    (tmp_path / "build" / H.EVIDENCE).write_text(text)
    r = QG.evaluate(tmp_path / "build")
    _, fails = ST._stage_pass(r, "post_route")
    assert T458.failed(r) == {X.CROSSINGS} and ST.classify(next(s for s in ST.MACHINE if s.n == 6), fails) is None


def plan(tmp: Path, r: dict) -> dict:
    """The stage 2 visit that a failed stage 6 leads to."""
    _, fails = ST._stage_pass(r, "post_route")
    assert ST.classify(next(s for s in ST.MACHINE if s.n == 6), fails) == "rtl"
    d = tmp / "design"
    for f in ("model.py", "tests/test_a_rtl.py", "rtl/a.sv"):
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_text("module a; endmodule\n" if f.endswith("sv") else "")
    return GR.stage2_plan(types.SimpleNamespace(design=d), {"owners": {}, "fails": fails})


def test_the_failure_reaches_the_role_that_mends_it(tmp_path):
    few, moved = (H._verdict({"pairs": ["bus to d"]}, 0, log)[1] for log in ("FDA_HELD on 0\n", "FDA_HELD on 0\nFDA_HELD moved 0 1000 2000\n"))
    assert list(plan(tmp_path / "a", judged(tmp_path / "a", "few", few))) == ["tests"]
    assert list(plan(tmp_path / "b", judged(tmp_path / "b", "moved", moved))) == ["rtl"]
    r = judged(tmp_path / "c", "few", few)
    r["stages"]["post_route"]["findings"][X.CROSSINGS].insert(0, "the crossing from x to y ends at no synchroniser")
    assert list(plan(tmp_path / "c", r)) == ["tests", "rtl"]


def test_a_bench_that_was_given_leaves_the_failure_with_the_rtl(tmp_path):
    few = H._verdict({"pairs": ["bus to d"]}, 0, "FDA_HELD on 0\n")[1]
    _, fails = ST._stage_pass(judged(tmp_path, "few", few), "post_route")
    plan(tmp_path, judged(tmp_path / "b", "few", few))
    rt = types.SimpleNamespace(design=tmp_path / "design", cfg=types.SimpleNamespace(services=("req", "design")))
    assert list(GR.stage2_plan(rt, {"owners": {}, "fails": fails})) == ["rtl"]


def test_a_runner_that_died_is_tried_again(tmp_path):
    runner = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(returncode=1))
    rt = types.SimpleNamespace(design=tmp_path, run_dir=tmp_path, session=types.SimpleNamespace(runner=runner))
    g = {"stages": {"post_route": {"crossings": {"crossings": {"held": ["bus to d"]}}}}}
    assert GR._held_data(rt, "base", g) and GR._held_data(rt, "base", g)


def test_the_run_makes_the_evidence_itself_once_for_a_build_and_a_bench(tmp_path):
    b = tmp_path / "build" / "base"
    (tmp_path / "tests").mkdir()
    b.mkdir(parents=True)
    (b / H.EVIDENCE).write_text("written by somebody else")
    calls = []

    def run(kind, argv, cwd, timeout):
        assert kind == "held_data" and not (b / H.EVIDENCE).exists()
        calls.append(argv)
        (b / H.EVIDENCE).write_text("{}")
        return types.SimpleNamespace(returncode=0)
    rt = types.SimpleNamespace(design=tmp_path, run_dir=tmp_path, session=types.SimpleNamespace(runner=types.SimpleNamespace(run=run)))
    g = {"sources_sha256": "a", "stages": {"post_route": {"crossings": {"crossings": {"held": ["bus to d"]}}}}}
    assert GR._held_data(rt, "base", g) and not GR._held_data(rt, "base", g) and len(calls) == 1
    (tmp_path / "tests" / "test_a_rtl.py").write_text("changed")
    assert GR._held_data(rt, "base", g)
    (b / H.EVIDENCE).write_text("changed by a role")
    assert GR._held_data(rt, "base", g) and len(calls) == 3
    assert not GR._held_data(rt, "base", {"stages": {"post_route": {"crossings": {"crossings": {"held": []}}}}})


def test_the_simulation_runs_in_the_sandbox():
    from agent.core import runner
    assert "held_data" in runner.SANDBOX_KINDS


def test_the_run_finds_the_held_values_in_the_gates_own_record(tmp_path):
    """Brief 460B: the record was read one level too high and the tests above had the same wrong shape by hand, so no run ever started the simulation."""
    T458.build(tmp_path, **{**T458.crossing(), "lines": T458.HELD})
    r = QG.evaluate(tmp_path / "build")
    assert T458.failed(r) == {X.CROSSINGS}
    kinds = []
    runner = types.SimpleNamespace(run=lambda kind, *a, **k: kinds.append(kind) or types.SimpleNamespace(returncode=1))
    rt = types.SimpleNamespace(design=tmp_path, run_dir=tmp_path, session=types.SimpleNamespace(runner=runner))
    assert GR._held_data(rt, "base", r) and kinds == ["held_data"]
