"""Brief 254: the boundary probe (flow/boundary_probe.py) on synthetic benches: a window with no other input driven is a candidate, one with a push in the
window is covered, a helper-driven write is followed, a coincidence needs both inputs in one clock, and a requirement with no anchor port is not assessed."""

from __future__ import annotations

from pathlib import Path

import yaml

from flow import boundary_probe as bp

SPEC = {
    "ports": [{"name": "clk", "direction": "input", "width": 1}, {"name": "rst", "direction": "input", "width": 1},
              {"name": "h_we", "direction": "internal_input", "width": 1}, {"name": "h_re", "direction": "internal_input", "width": 1},
              {"name": "h_addr", "direction": "internal_input", "width": 12}, {"name": "h_rdata", "direction": "output", "width": 32}],
    "requirements": [
        {"id": "REQ-01", "text": "h_rdata shows the addressed register within 2 clocks of h_re."},
        {"id": "REQ-02", "text": "A write takes effect 1 clock after h_we."},
        {"id": "REQ-03", "text": "INIT wins over a push in the same clock."},
        {"id": "REQ-04", "text": "h_re and h_we in the same clock: the read returns the old value."},
        {"id": "REQ-05", "text": "CRC reads zlib.crc32 of the bytes pushed."},
        {"id": "REQ-06", "text": "START self-clears one clock after the write."},
    ],
}

HELPERS = '''
import cocotb
from cocotb.triggers import RisingEdge, ClockCycles

async def cyc(dut, we=0, re=0, addr=0):
    dut.h_we.value = we
    dut.h_re.value = re
    dut.h_addr.value = addr
    await RisingEdge(dut.clk)
'''


def make(tmp_path: Path, bench: str, plan: dict | None = None) -> Path:
    d = tmp_path / "d"
    (d / "tests").mkdir(parents=True)
    (d / "spec.yaml").write_text(yaml.safe_dump(SPEC))
    (d / "tests" / "b.py").write_text(HELPERS + bench)
    if plan:
        (d / "verif").mkdir()
        (d / "verif" / "testplan.yaml").write_text(yaml.safe_dump({"requirements": plan}))
    return d


def verdicts(d: Path) -> dict[str, str]:
    return {f["id"]: f["verdict"] for f in bp.probe_design(d)["findings"]}


def test_requirement_classes() -> None:
    ports = bp.input_ports(SPEC)
    assert "clk" not in ports and ports["h_addr"] == 12
    r = bp.classify("REQ-01", SPEC["requirements"][0]["text"], ports)
    assert (r.kind, r.n, r.anchors, r.assessed) == ("window", 2, ["h_re"], True)
    r = bp.classify("REQ-02", SPEC["requirements"][1]["text"], ports)
    assert (r.kind, r.n, r.anchors) == ("window", 1, ["h_we"])
    assert bp.classify("REQ-05", SPEC["requirements"][4]["text"], ports).kind == "none"
    r = bp.classify("REQ-06", SPEC["requirements"][5]["text"], ports)
    assert r.kind == "window" and not r.assessed                      # no input port named: not assessed
    r = bp.classify("REQ-03", SPEC["requirements"][2]["text"], ports)
    assert r.kind == "coincidence" and not r.assessed                 # INIT and push are not input ports


def test_read_then_wait_is_a_candidate(tmp_path: Path) -> None:
    d = make(tmp_path, '''
# req: REQ-01
@cocotb.test()
async def test_read(dut):
    await cyc(dut, re=1, addr=4)
    await cyc(dut)
    assert int(dut.h_rdata.value) == 1
    await cyc(dut, we=1, addr=4)
''')
    v = verdicts(d)
    assert v["REQ-01"] == "candidate" and v["REQ-06"] == "not_assessed"
    res = bp.probe_design(d)
    f = [x for x in res["findings"] if x["id"] == "REQ-01"][0]
    assert "+2 clocks" in f["evidence"][0]                             # the write came 2 clocks after the read: outside clocks 0..1
    c = bp.candidates(res)
    assert c and c[0]["candidate"] is True and c[0]["kind"] == "not_covered" and c[0]["ids"][0] in ("REQ-01", "REQ-02")


def test_write_one_clock_after_the_read_is_covered(tmp_path: Path) -> None:
    d = make(tmp_path, '''
# req: REQ-01
@cocotb.test()
async def test_read_then_push(dut):
    await cyc(dut, re=1, addr=4)
    await cyc(dut, we=1, addr=8)
    await cyc(dut)
''')
    assert verdicts(d)["REQ-01"] == "covered"


def test_helper_driven_write_is_followed(tmp_path: Path) -> None:
    d = make(tmp_path, '''
async def wr(dut, addr):
    await cyc(dut, we=1, addr=addr)
    await cyc(dut)

# req: REQ-01
@cocotb.test()
async def test_read_then_helper(dut):
    await cyc(dut, re=1, addr=4)
    await wr(dut, 8)
''')
    assert verdicts(d)["REQ-01"] == "covered"                          # wr -> cyc(we=1) at clock 1


def test_direct_signal_assignments_and_loops(tmp_path: Path) -> None:
    d = make(tmp_path, '''
# req: REQ-01
@cocotb.test()
async def test_loop(dut):
    for gap in range(3):
        dut.h_re.value = 1
        await RisingEdge(dut.clk)
        dut.h_re.value = 0
        await ClockCycles(dut.clk, gap)
        dut.h_we.value = 1
        await RisingEdge(dut.clk)
        dut.h_we.value = 0
''')
    assert verdicts(d)["REQ-01"] == "covered"                          # iteration 1: gap 1 -> write at +1; iteration 0 has none


def test_zero_drive_is_not_a_drive(tmp_path: Path) -> None:
    d = make(tmp_path, '''
# req: REQ-01
@cocotb.test()
async def test_zero(dut):
    await cyc(dut, re=1, we=0)
    await cyc(dut, we=0)
''')
    assert verdicts(d)["REQ-01"] == "candidate"


def test_tests_are_found_through_the_testplan(tmp_path: Path) -> None:
    bench = '''
@cocotb.test()
async def test_a(dut):
    await cyc(dut, re=1)
    await cyc(dut, we=1)

@cocotb.test()
async def test_b(dut):
    await cyc(dut, re=1)
    await cyc(dut)
'''
    d = make(tmp_path, bench, plan=[{"id": "REQ-01", "tests": ["b.test_b"]}])
    assert verdicts(d)["REQ-01"] == "candidate"                        # the traced test is test_b only
    d2 = make(tmp_path / "x", bench, plan=[{"id": "REQ-01", "tests": ["b.test_a"]}])
    assert verdicts(d2)["REQ-01"] == "covered"


def test_coincidence_needs_both_inputs_in_one_clock(tmp_path: Path) -> None:
    d = make(tmp_path, '''
# req: REQ-04
@cocotb.test()
async def test_apart(dut):
    await cyc(dut, re=1)
    await cyc(dut, we=1)
''')
    assert verdicts(d)["REQ-04"] == "candidate"
    d2 = make(tmp_path / "y", '''
# req: REQ-04
@cocotb.test()
async def test_together(dut):
    await cyc(dut, re=1, we=1)
''')
    assert verdicts(d2)["REQ-04"] == "covered"


def test_candidates_are_never_written_as_a_gap_report(tmp_path: Path) -> None:
    d = make(tmp_path, '''
# req: REQ-01
@cocotb.test()
async def test_read(dut):
    await cyc(dut, re=1)
    await cyc(dut)
''')
    assert bp.main([str(d)]) == 0
    assert (d / "build" / "gap_candidates.yaml").is_file() and not (d / "GAP_REPORT.yaml").exists()
    doc = yaml.safe_load((d / "build" / "gap_candidates.yaml").read_text())
    assert doc["candidates"] and all(c["candidate"] for c in doc["candidates"])
