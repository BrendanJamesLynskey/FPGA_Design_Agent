"""Brief 306: the opt-in pad charge model. The table loads, a packed port gets no fabric part, and without pad ports the char flow's jobs file and the boundary Tcl are exactly what they were."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import ipchar, ooc_clock_src, pad_charge  # noqa: E402

STUB = """
set log {}
proc get_clocks {args} { return clkobj }
proc get_ports {args} {
    set filt ""; set pats {}; set i 0
    while {$i < [llength $args]} {
        set a [lindex $args $i]
        if {$a eq "-quiet"} {} elseif {$a eq "-filter"} { incr i; set filt [lindex $args $i] } else { set pats [concat $pats $a] }
        incr i
    }
    set all {{clk IN} {a IN} {b IN} {dout[0] OUT} {dout[1] OUT} {y OUT} {din[0] IN} {din[1] IN}}
    set r {}
    foreach p $all {
        lassign $p n d
        if {$filt ne ""} {
            if {[string match "DIRECTION == IN && NAME != *" $filt]} { if {$d ne "IN" || $n eq [lindex $filt end]} continue } \\
            elseif {$filt eq "DIRECTION == OUT"} { if {$d ne "OUT"} continue } \\
            elseif {$filt eq "DIRECTION == IN"} { if {$d ne "IN"} continue }
        }
        set ok 0
        foreach pat $pats { if {[string match [string map {\\[ {\\[} \\] {\\]}} $pat] $n]} { set ok 1 } }
        if {$ok} { lappend r $n }
    }
    return $r
}
proc get_property {p o} { return $o }
proc create_clock {args} { lappend ::log "create_clock $args" }
proc set_clock_latency {args} { lappend ::log "set_clock_latency $args" }
proc set_input_delay {args} { lappend ::log "set_input_delay $args" }
proc set_output_delay {args} { lappend ::log "set_output_delay $args" }
source %s
%s
puts [join $log "\\n"]
"""

# what flow/ooc_boundary.tcl issued before brief 306 for ports a b din[*] (inputs) and dout[*] y (outputs), reference clk, 0.25 of 4.0 ns (recorded from the pre-306 procedure)
DEFAULT_LOG = ("set_input_delay -clock clkobj 1.0 {a b {din[0]} {din[1]}}\n"
               "set_output_delay -clock clkobj 1.0 {{dout[0]} {dout[1]} y}")


def _tcl(call: str) -> list[str]:
    r = subprocess.run(["tclsh"], input=STUB % (ROOT / "flow/ooc_boundary.tcl", call), capture_output=True, text=True, check=True)
    return [x for x in r.stdout.splitlines() if x and not x.startswith("ooc_boundary:")]


def test_table_loads_and_names_its_sources():
    t = pad_charge.load()
    assert t["schema"] == 1 and "brief 304" in t["from"] and len(t["entries"]) == 9
    for e in t["entries"]:
        assert (ROOT / e["source"]).is_file(), e["source"]
        assert set(e) >= {"direction", "iostandard", "drive", "slew", "packed", "pad_ns", "reg_ns", "route_ns", "source"}


def test_tables_are_the_ones_the_scripts_make():
    """The pre-registered table (brief 304's records only) and the amended one (plus 306's builds) are reproducible from the committed reports."""
    sys.path.insert(0, str(ROOT / "results/306_pad_charge"))
    import model_from_304
    import table_v2
    v1 = ROOT / "results/306_pad_charge/records/pad_charge_table_v1_from_304.json"
    before1, before2 = v1.read_text(), pad_charge.TABLE.read_text()
    try:
        model_from_304.main()
        table_v2.main()
        assert v1.read_text() == before1 and pad_charge.TABLE.read_text() == before2
    finally:
        v1.write_text(before1)
        pad_charge.TABLE.write_text(before2)


def test_pre_registered_predictions_are_recorded():
    p = json.loads((ROOT / "results/306_pad_charge/records/predictions.json").read_text())
    assert {k: v["predicted_h_slew_mhz"] for k, v in p.items()} == {"B": 149.4, "C": 183.7, "D": 183.7, "E": 149.4, "F": 183.7}


def test_packed_port_gets_no_fabric_part():
    assert pad_charge.port_charge("in", True) == 1.51
    assert pad_charge.port_charge("in", False) == pytest.approx(1.51 + 4.243)
    assert pad_charge.port_charge("out", True, "LVCMOS33", 4, "SLOW") == 4.283
    assert pad_charge.port_charge("out", False, "LVCMOS33", 4, "SLOW") == pytest.approx(4.283 + 1.53)
    assert pad_charge.port_charge("out", True, "LVCMOS33", 12, "FAST") == 3.033
    assert pad_charge.lookup("out", True, "LVCMOS33", 4, "SLOW")["route_ns"] == 0.0


def test_loop_figure_and_no_extrapolation():
    assert pad_charge.loop_fmax_mhz(True, "LVCMOS33", 4, "SLOW") == 148.9          # 304's B (tool 150.4)
    assert pad_charge.loop_fmax_mhz(True, "LVCMOS33", 12, "FAST") == 182.9         # 304's C
    assert pad_charge.loop_fmax_mhz(False, "LVCMOS33", 4, "SLOW") == 80.3          # 304's A (tool 79.2)
    assert pad_charge.port_charge("out", True, "LVCMOS33", 4, "FAST") == 3.737     # measured by brief 306 (the first table guessed 3.033)
    assert pad_charge.port_charge("out", True, "LVCMOS33", 12, "FAST", bank=35) == 2.983 and pad_charge.port_charge("in", True, bank=35) == 1.461
    for bad in (dict(drive=8, slew="SLOW"), dict(iostandard="LVCMOS18", drive=4, slew="SLOW"), dict(drive=4, slew="SLOW", bank=34)):
        with pytest.raises(KeyError):
            pad_charge.lookup("out", True, **bad)
    with pytest.raises(KeyError):
        pad_charge.lookup("out", False, "LVCMOS33", 12, "FAST")                    # the unpacked output was measured at drive 4 slow only


def test_pad_spec():
    s = pad_charge.pad_spec("dout=out:LVCMOS33:12:FAST:packed")
    assert s == dict(port="dout", direction="out", iostandard="LVCMOS33", drive=12, slew="FAST", packed=True, bank=15)
    assert pad_charge.pad_spec("din=in:LVCMOS33:-:-:unpacked")["drive"] is None
    assert pad_charge.pad_spec("dout=out:LVCMOS33:12:FAST:packed:35")["bank"] == 35 and s["bank"] == 15
    for bad in ("dout", "dout=out:LVCMOS33:12:FAST", "dout=up:LVCMOS33:12:FAST:packed", "dout=out:LVCMOS33:12:FAST:maybe", "dout=out:LVCMOS33:12:FAST:packed:x"):
        with pytest.raises(ValueError):
            pad_charge.pad_spec(bad)


def _job(**kw):
    return {"block": "blk", "variant": "v", "params": {}, "generics": {"W": 8}, "top": "blk", "clock_ns": 4.0, "clock_port": "clk", "wd": Path("/w/x"), "sources": ["/s/blk.sv"], **kw}


def test_default_jobs_file_is_unchanged(tmp_path, monkeypatch):
    for v in (ooc_clock_src.ENV_PAD, ooc_clock_src.ENV_IO, ooc_clock_src.ENV_REF):
        monkeypatch.delenv(v, raising=False)
    f = tmp_path / "jobs.tcl"
    ipchar.write_jobs([_job()], "xc7a100tcsg324-1", f)
    last = f.read_text().splitlines()[-1]
    assert last == "lappend ipchar(jobs) {blk/x blk /w/x 4.0 {W 8} clk}"             # six items: no pad element
    assert ooc_clock_src.pad_ports() == [] and ooc_clock_src.pad_ports(None) == []


def test_pad_ports_add_one_item_with_table_delays(tmp_path, monkeypatch):
    monkeypatch.delenv(ooc_clock_src.ENV_IO, raising=False)
    f = tmp_path / "jobs.tcl"
    ipchar.write_jobs([_job(pad_ports=["dout=out:LVCMOS33:12:FAST:packed", "din=in:LVCMOS33:-:-:unpacked"])], "xc7a100tcsg324-1", f)
    last = f.read_text().splitlines()[-1]
    assert last.endswith("clk {{dout out 3.033} {din in 5.753}}}"), last
    monkeypatch.setenv(ooc_clock_src.ENV_IO, "none")
    with pytest.raises(ValueError):
        ipchar.write_jobs([_job(pad_ports=["dout=out:LVCMOS33:12:FAST:packed"])], "xc7a100tcsg324-1", f)


def test_env_overrides_the_block_setting(monkeypatch):
    monkeypatch.setenv(ooc_clock_src.ENV_PAD, "a=in:LVCMOS33:-:-:packed, b=out:LVCMOS33:4:SLOW:packed")
    assert ooc_clock_src.pad_ports(["x=in:LVCMOS33:-:-:packed"]) == ["a=in:LVCMOS33:-:-:packed", "b=out:LVCMOS33:4:SLOW:packed"]
    monkeypatch.setenv(ooc_clock_src.ENV_PAD, "none")
    assert ooc_clock_src.pad_ports(["x=in:LVCMOS33:-:-:packed"]) == []
    monkeypatch.delenv(ooc_clock_src.ENV_PAD)
    assert ooc_clock_src.pad_ports(["x=in:LVCMOS33:-:-:packed"]) == ["x=in:LVCMOS33:-:-:packed"]


@pytest.mark.skipif(shutil.which("tclsh") is None, reason="tclsh not installed")
def test_boundary_tcl_default_commands_unchanged_and_pad_override():
    assert "\n".join(_tcl("ooc_boundary clk 4.0 0.25 clk")) == DEFAULT_LOG
    assert "\n".join(_tcl("ooc_boundary clk 4.0 0.25 clk {}")) == DEFAULT_LOG
    got = _tcl("ooc_boundary clk 4.0 0.25 clk {{dout out 3.033} {din in 1.51}}")
    assert got == ["set_output_delay -clock clkobj 3.033 {{dout[0]} {dout[1]}}", "set_input_delay -clock clkobj 1.51 {{din[0]} {din[1]}}",
                   "set_input_delay -clock clkobj 1.0 {a b}", "set_output_delay -clock clkobj 1.0 y"]


