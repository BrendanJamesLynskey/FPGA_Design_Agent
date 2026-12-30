"""Brief 503: a bench that writes straight to a two-way pin of the top (flow/bench_pins.py). Planted cases, each with a clean twin."""

from __future__ import annotations

import shutil
import textwrap
import warnings
from pathlib import Path

import pytest

from flow import bench_pins

TOP = """
module top (input wire clk, input wire oe, inout wire [7:0] jb, inout wire sda, output wire [7:0] seen);
    assign jb = oe ? 8'h0f : 8'hzz;
    assign seen = jb;
endmodule
"""
WRAP = """
module tb_wrap (input wire clk, input wire oe, input wire sda_low, output wire [7:0] seen);
    tri1 [7:0] jb;
    tri1 sda;
    assign sda = sda_low ? 1'b0 : 1'bz;
    top dut (.clk(clk), .oe(oe), .jb(jb), .sda(sda), .seen(seen));
endmodule
"""
ONEWAY = "module top (input wire clk, input wire sda, output wire [7:0] jb);\n  assign jb = {8{sda}};\nendmodule\n"
HEAD = "import cocotb\nfrom cocotb.triggers import RisingEdge, Timer\n\n"


def judge(tmp_path: Path, body: str, rtl: str = TOP, top: str = "top", extra: dict[str, str] | None = None) -> dict:
    (tmp_path / "top.sv").write_text(rtl)
    (tmp_path / "test_b.py").write_text(HEAD + textwrap.dedent(body))
    for name, text in (extra or {}).items():
        (tmp_path / name).write_text(textwrap.dedent(text))
    return bench_pins.check([tmp_path / "top.sv"], top, "test_b", tmp_path)


def test_body(*lines: str) -> str:
    return "@cocotb.test()\nasync def t(dut):\n" + "".join(f"    {x}\n" for x in lines)


test_body.__test__ = False

WRITES = {
    "per_bit": ("jb", test_body("dut.jb[2].value = 1")),
    "whole": ("jb", test_body("dut.jb.value = 0x55")),
    "in_except": ("jb", test_body("try:", "    dut.jb[2].value = 1", "except Exception:", "    dut.jb.value = 4")),
    "value_bit": ("jb", test_body("dut.jb.value[2] = 1")),
    "alias": ("sda", test_body("line = dut.sda", "line.value = 0")),
    "setter": ("sda", test_body("dut.sda.setimmediatevalue(1)")),
    "old_style": ("sda", test_body("dut.sda <= 1")),
    "clock": ("sda", "from cocotb.clock import Clock\n" + test_body("cocotb.start_soon(Clock(dut.sda, 10, 'ns').start())")),
    "getattr": ("sda", test_body('getattr(dut, "sda").value = 1')),
    "name_in_loop": ("sda", test_body('for n in ("clk", "sda"):', "    getattr(dut, n).value = 0")),
    "list": ("sda", test_body("pins = [dut.clk, dut.sda]", "for p in pins:", "    p.value = 0")),
    "helper": ("sda", "def drive(sig, v):\n    sig.value = v\n\n" + test_body("drive(dut.sda, 0)")),
    "helper_by_name": ("sda", "def drive(d, name, v):\n    getattr(d, name).value = v\n\n" + test_body('drive(dut, "sda", 0)')),
    "class": ("sda", "class Slave:\n    def __init__(self, line):\n        self.line = line\n\n    def pull(self):\n        self.line.value = 0\n\n"
              + test_body("Slave(dut.sda).pull()")),
    "self_dut": ("sda", "class Env:\n    def __init__(self, d):\n        self.d = d\n\n    def pull(self):\n        self.d.sda.value = 0\n\n" + test_body("Env(dut).pull()")),
}


@pytest.mark.parametrize("case", sorted(WRITES))
def test_a_write_to_a_two_way_pin_is_named_with_its_line(tmp_path, case):
    pin, body = WRITES[case]
    res = judge(tmp_path, body)
    assert res["writes"] and all(f"two-way pin `{pin}`" in w and w.startswith("test_b.py:") for w in res["writes"]), res
    line = int(res["writes"][0].split(":")[1])
    assert any(x in (tmp_path / "test_b.py").read_text().splitlines()[line - 1] for x in ("value", "<=", "Clock(")), res


def test_a_helper_in_another_module_of_the_bench_is_followed(tmp_path):
    res = judge(tmp_path, "from drv import pull\n" + test_body("pull(dut)"), extra={"drv.py": "def pull(dut):\n    dut.sda.value = 0\n"})
    assert res["writes"] == ["drv.py:2: writes the two-way pin `sda`"]


CLEAN = {
    "wrapper": (test_body("dut.sda_low.value = 1", "dut.oe.value = 0", "assert int(dut.seen.value) == 255"), WRAP + TOP, "tb_wrap"),
    "wrapper_signal_with_the_pins_name": (test_body("dut.sda.value = 1", "dut.jb.value = 3"), WRAP + TOP, "tb_wrap"),
    "one_way": (test_body("dut.sda.value = 1", "assert int(dut.jb.value) == 255"), ONEWAY, "top"),
    "only_read": (test_body("dut.oe.value = 1", "await RisingEdge(dut.sda)", "v = dut.jb.value", "v[0] = 1", "assert int(dut.sda.value) == 1",
                            "dut.clk.value = int(dut.jb[2].value)", "print(dut.sda)"), TOP, "top"),
    "a_helper_takes_the_line_in_and_the_line_out": (
        "class Uart:\n    def __init__(self, clk, rx, tx):\n        self.clk, self.rx, self.tx = clk, rx, tx\n\n    def send(self):\n        self.rx.value = 1\n\n"
        + test_body("Uart(dut.clk, dut.oe, dut.sda).send()", "for sig, v in ((dut.clk, 1), (dut.oe, 0)):", "    sig.value = v",
                    "for line, seen in zip([dut.oe], [dut.sda]):", "    line.value = 1", "    assert int(seen.value) == 1"), TOP, "top"),
    "two_classes_with_one_attribute_name": (
        "class Watch:\n    def __init__(self, line):\n        self.line = line\n\nclass Drive:\n    def __init__(self, line):\n        self.line = line\n\n"
        "    def go(self):\n        self.line.value = 1\n\n" + test_body("Watch(dut.sda)", "Drive(dut.oe).go()"), TOP, "top"),
    "release": (test_body("from cocotb.handle import Release", "dut.sda.value = Release()"), TOP, "top"),
}


@pytest.mark.parametrize("case", sorted(CLEAN))
def test_a_right_bench_is_not_flagged(tmp_path, case):
    body, rtl, top = CLEAN[case]
    res = judge(tmp_path, body, rtl, top)
    assert not res["writes"] and not res["not_judged"] and not res["swallowed"], res


@pytest.mark.parametrize("body", [
    test_body("for n in names():", "    getattr(dut, n).value = 0"),
    "from cocotbext.i2c import I2cMaster\n" + test_body("I2cMaster(sda=dut.sda)"),
    "from cocotbext.i2c import I2cMaster\n" + test_body("I2cMaster(dut)"),
])
def test_what_cannot_be_read_is_not_judged(tmp_path, body):
    res = judge(tmp_path, body)
    assert res["not_judged"] and not res["writes"], res


def test_a_swallowed_write_is_a_warning_only(tmp_path):
    res = judge(tmp_path, test_body("try:", "    dut.sda.value = 1", "except Exception:", "    pass"), ONEWAY)
    assert not res["writes"] and res["swallowed"] and res["swallowed"][0].startswith("test_b.py:7:"), res
    for handled in ("    raise", "    assert False, 'lost'"):
        assert not judge(tmp_path, test_body("try:", "    dut.sda.value = 1", "except Exception:", handled), ONEWAY)["swallowed"]
    assert not judge(tmp_path, test_body("try:", "    dut.sda.value = 1", "except TypeError:", "    pass"), ONEWAY)["swallowed"]


def test_a_method_that_shares_a_writers_name_is_no_swallowed_write(tmp_path):
    body = ("async def read(dut):\n    dut.sda.value = 1\n\ndef load(f):\n    try:\n        return f.read()\n    except Exception:\n        return ''\n\n" + test_body("await read(dut)"))
    assert not judge(tmp_path, body, ONEWAY)["swallowed"]
    assert judge(tmp_path, body + test_body("try:", "    await read(dut)", "except Exception:", "    pass").replace("def t(", "def u("), ONEWAY)["swallowed"]


@pytest.mark.parametrize("rtl, want", [
    ("module top #(parameter W = (8)) (input wire a, inout wire [W-1:0] x, y, output wire z, inout tri1 q); endmodule", {"x", "y", "q"}),
    ("module top (a, b, c);\n  input a;\n  inout [3:0] b, c;\nendmodule", {"b", "c"}),
    ("// inout wire no,\nmodule other(inout wire o); endmodule\nmodule top(input wire a /* , inout b */); endmodule", set()),
])
def test_the_tops_two_way_ports(tmp_path, rtl, want):
    (tmp_path / "t.sv").write_text(rtl)
    assert bench_pins.top_inouts([tmp_path / "t.sv"], "top") == (want, "")


def test_a_vhdl_top_is_not_judged(tmp_path):
    (tmp_path / "t.vhd").write_text("entity top is port (a : inout std_logic); end entity;")
    got, why = bench_pins.top_inouts([tmp_path / "t.vhd"], "top")
    assert not got and why


@pytest.mark.skipif(not shutil.which("iverilog"), reason="needs Icarus")
def test_the_run_fails_before_the_build_and_the_wrapper_passes(tmp_path, monkeypatch):
    from flow import cocotb_run
    monkeypatch.setenv("SIM", "icarus")
    (tmp_path / "top.sv").write_text(TOP)
    (tmp_path / "wrap.sv").write_text(WRAP)
    (tmp_path / "test_bad.py").write_text(HEAD + test_body("dut.sda.value = 0"))
    (tmp_path / "test_good.py").write_text(HEAD + test_body("dut.sda_low.value = 1", "dut.oe.value = 0", "await Timer(1, 'ns')", "assert int(dut.seen.value) == 255",
                                                            "try:", "    dut.clk.value = 0", "except Exception:", "    pass"))
    with pytest.raises(AssertionError) as e:
        cocotb_run.run("bp_bad", "top", [tmp_path / "top.sv"], "test_bad", tmp_path, build_root=tmp_path / "b")
    assert "test_bad.py:6: writes the two-way pin `sda`" in str(e.value) and "wrapper in tests/" in str(e.value)
    assert not (tmp_path / "b" / "bp_bad").exists()
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        cocotb_run.run("bp_good", "tb_wrap", [tmp_path / "top.sv", tmp_path / "wrap.sv"], "test_good", tmp_path, build_root=tmp_path / "b")
    assert any("broad `except` swallows" in str(w.message) for w in seen)
