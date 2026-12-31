"""Brief 519: two house rules that stopped sound designs, and the output delay that passed wrong ones. Beside each mend stand the faults it could now miss."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from agent.graph import stages
from flow import checks, gates, io_check
from flow import known_constraints as KC
from flow.checks import elab
from flow.checks import resets as RS

ROOT = Path(__file__).resolve().parents[2]
LEVELS = Path(__file__).parent / "fixtures" / "gate_rules_519" / "levels.sv"
needs_tool = pytest.mark.skipif(elab.find_tool() is None, reason="yosys (OSS CAD Suite) not installed")


def _cfg(**k: object) -> dict:
    return {"synchronisers": set(RS.RECOGNISED), "declared": set(), "async_inputs": set(), "reset_ports": set(), **k}


# ---- a false path from an asynchronous pin ----------------------------------------------------------------------------------------
def _report(inputs: dict[str, list[str]], outputs: dict[str, list[str]]) -> str:
    def part(n: int, name: str, side: str, d: dict[str, list[str]]) -> str:
        bare, fp = d.get("bare", []), d.get("fp", [])
        s = f"{n}. checking {name} ({len(bare) + len(fp)})\n------------------------------\n"
        s += f" There are {len(bare)} {side} with no delay specified.\n\n" + "".join(p + "\n" for p in bare) + "\n"
        word = "input" if n == 5 else "output"
        s += f" There {'is' if len(fp) == 1 else 'are'} {len(fp)} {'input ' if n == 5 else ''}port{'' if len(fp) == 1 else 's'} with no {word} delay but user has a false path constraint{'.' if n == 5 else ''} (MEDIUM)\n\n"
        return s + "".join(p + "\n" for p in fp) + "\n\n"
    return part(5, "no_input_delay", "input ports", inputs) + part(6, "no_output_delay", "ports", outputs) + "7. checking multiple_clock (0)\n------------------------------\n There are 0\n"


SPEC = "ports:\n- {name: SDA, dir: inout, async: true, reason: slow bus}\n- {name: SW, dir: in, width: 3, async: true}\nio_interfaces:\n- {name: w, kind: asynchronous, direction: in, ports: [ONE]}\n"


def _judge(tmp: Path, text: str, inputs: list[str], spec: str = SPEC) -> tuple[bool, set[str], dict[str, str]]:
    (tmp / "spec.yaml").write_text(spec)
    (tmp / "io_paths_synth.txt").write_text("\n".join(inputs) + "\n# end\n")
    ok, why = gates.false_path_inputs(tmp, "synth", text, tmp)
    out = ok & gates.false_path_ports(text, "no_output_delay")
    counts = {k: int(n) for k, n in re.findall(r"checking (\w+) \((\d+)\)", text)}
    return gates.unconstrained_ok(counts, gates.parse_check_timing_ports(text), set(), false_in=ok, false_out=out), ok, why


def test_a_declared_pin_that_only_synchronisers_read_may_have_a_false_path(tmp_path: Path) -> None:
    text = _report({"fp": ["SDA", "ONE", "SW[0]"]}, {"fp": ["SDA"]})
    good, ok, why = _judge(tmp_path, text, ["INPUT|SDA|1|1|0", "INPUT|ONE|2|2|0", "INPUT|SW[0]|1|1|0"])
    assert good and ok == {"SDA", "ONE", "SW[0]"} and not why
    w = gates._false_path_warning(ok, "post_synth")
    assert w[0]["name"] == "inputs_false_path_not_timed" and "SDA" in w[0]["note"] and gates._false_path_warning(set(), "post_synth") == []


@pytest.mark.parametrize("inputs,outputs,dump,spec,says", [
    ({"fp": ["SDA"]}, {}, ["INPUT|SDA|2|1|0"], SPEC, "of the 2 register or block pins it reaches, 1 are the first stage"),          # one branch goes elsewhere
    ({"fp": ["SW[0]", "SW[1]"]}, {}, ["INPUT|SW[0]|1|1|0", "INPUT|SW[1]|1|0|0"], SPEC, "0 are the first stage"),                    # one bit of a bus does
    ({"fp": ["SDA"]}, {}, ["INPUT|SDA|1|1|0"], "ports:\n- {name: SDA, dir: inout}\n", "not declared asynchronous"),
    ({"fp": ["SDA"]}, {}, ["INPUT|SDA|1|1|0"], SPEC + "- {name: t, kind: system_synchronous, direction: in, ports: [SDA]}\n", "not declared asynchronous"),      # it says both
    ({"fp": ["SDAX"]}, {}, ["INPUT|SDAX|1|1|0"], SPEC, "not declared asynchronous"),
    ({"fp": ["SDA"]}, {}, [], SPEC, "does not say what reads it"),
    ({"fp": ["SDA"]}, {}, ["INPUT|SDA|0|0|0"], SPEC, "nothing reads it"),
    ({"fp": ["SDA"]}, {}, ["INPUT|SDA|90|-1|-1"], SPEC, "too many")])
def test_any_other_false_path_still_stops_and_the_message_says_what_is_missing(tmp_path: Path, inputs: dict, outputs: dict, dump: list[str], spec: str, says: str) -> None:
    good, _, why = _judge(tmp_path, _report(inputs, outputs), dump, spec)
    assert not good and any(says in w for w in why.values()), why


def test_a_pin_with_no_constraint_at_all_or_an_output_beside_it_still_stops(tmp_path: Path) -> None:
    dump = ["INPUT|SDA|1|1|0", "INPUT|ONE|1|1|0"]
    assert not _judge(tmp_path, _report({"bare": ["ONE"], "fp": ["SDA"]}, {}), dump)[0]
    assert not _judge(tmp_path, _report({"fp": ["SDA"]}, {"bare": ["SDA"]}), dump)[0]             # the drive of the two-way pin has no word said about it
    assert not _judge(tmp_path, _report({"fp": ["SDA"]}, {"fp": ["SDA", "LED"]}), dump)[0]         # an output of its own
    assert gates.false_path_ports(_report({"bare": ["A"], "fp": ["B"]}, {}), "no_input_delay") == {"B"}


def test_the_builder_is_told_what_the_pin_lacks() -> None:
    st = {"ran": True, "gates": {"post_synth_no_unconstrained_endpoints": False}, "unconstrained_ports": {"no_input_delay": ["SDA"]},
          "false_path_inputs": {"SDA": "of the 2 register or block pins it reaches, 1 are the first stage of a synchroniser"}}
    ok, bad = stages._stage_pass({"stages": {"post_synth": st}}, "post_synth")
    assert not ok and "SDA has a false path and no input delay: of the 2" in bad[0]
    for d in ("input", "inout"):              # the advice no longer sends the builder to a placeholder that would hide the pin
        t = KC._fix_for({"port": "SDA", "ref": "SDA", "class": "input", "dir": d, "why": "", "false_path_only": True}, None)
        assert "async: true" in t and "synchroniser" in t and "placeholder" not in t


# ---- one signal at both levels ----------------------------------------------------------------------------------------------------
MODULES = re.findall(r"(?:^`HEAD\(|^module )((?:ok|f)_\w+)", LEVELS.read_text(), re.M)


def _source(top: str, **k: object) -> tuple[list[dict], dict]:
    parts: dict[str, str] = {}
    cfg = _cfg(**k)
    fs = RS.source_findings(LEVELS.parent, [LEVELS], cfg, root=ROOT, top=top, parts=parts)
    assert parts["source"] == "ran"
    return [f for f in fs if f["code"] == "RST-POL-02"], cfg


@needs_tool
@pytest.mark.parametrize("top", MODULES)
def test_only_a_measured_level_is_no_reset(top: str) -> None:
    f, cfg = _source(top)
    if top == "ok_fixed":                     # the mend the message gives
        assert not f and "holds its inverse" in RS.FIX["RST-POL-02"]
        return
    assert len(f) == 1 and f[0].get("blocking", True) == (top != "ok_level"), f
    assert bool(cfg.get("levels")) == (top == "ok_level")


@needs_tool
def test_a_declared_reset_pin_keeps_the_gate_whatever_it_is_used_for() -> None:
    for k in ({"reset_ports": {"pin"}}, {"async_inputs": {"pin"}}):
        f, _ = _source("ok_level", **k)
        assert f[0].get("blocking", True)


def _rows(root: str, hi: list[str], lo: list[str]) -> list[dict[str, str]]:
    base = {"ref": "FDRE", "pin": "R", "pin_inverted": "0", "clock": "c", "hier": "", "root_kind": "cell", "root": root, "root_ref": "FDRE", "path": "", "root_clock": "c",
            "root_async_reg": "1", "root_hier": "", "d_ref": "", "q_refs": "", "sync_struct": "", "sync_chain": ""}
    return [{**base, "cell": c, "root_inverted": v} for v, cs in (("0", hi), ("1", lo)) for c in cs]


def test_the_netlist_rule_follows_the_source_only_for_the_registers_the_source_named() -> None:
    lv = {"u_b.sync[1]": {"u_b.up[0]", "u_b.up[1]", "u_b.dn[0]"}}
    good = _rows("u_b/sync_reg[1]", ["u_b/dn_reg[0]"], ["u_b/up_reg[0]", "u_b/up_reg[1]"])

    def pol(rows: list[dict], levels: dict) -> list[bool]:
        return sorted(f.get("blocking", True) for f in RS.netlist_findings(rows, _cfg(levels=levels)) if f["code"] == "RST-POL-01")
    assert pol(good, lv) == [False]
    assert pol(good, {}) == [True]                                                                                  # nothing shown in the source
    assert pol(good + _rows("u_b/sync_reg[1]", ["u_b/armed_reg"], []), lv) == [True]                                  # one more register is cleared
    assert pol(_rows("u_c/sync_reg[1]", ["u_b/dn_reg[0]"], ["u_b/up_reg[0]"]), lv) == [True]                          # another signal
    assert pol(good + _rows("rst_reg", ["a_reg"], ["b_reg"]), lv) == [False, True]                                    # a true one beside it


@needs_tool
def test_the_check_suite_shows_it_and_does_not_stop(tmp_path: Path) -> None:
    for top, status in (("ok_level", "pass"), ("f_state", "fail")):
        d = tmp_path / top
        d.mkdir()
        (d / "levels.sv").write_text(LEVELS.read_text())
        (d / "build.yaml").write_text(f"top: {top}\nsources: [{top}/levels.sv]\n")
        r = checks.run_one("resets", d, "rtl", root=tmp_path)
        assert r["status"] == status and [f["blocking"] for f in r["findings"]] == [status == "fail"], r


@needs_tool
def test_the_verdict_does_not_depend_on_the_folder_the_check_is_started_from(tmp_path: Path) -> None:
    code = ("import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); from flow.checks import resets as R; r = Path(sys.argv[1]);"
            "s = r / 'shell/rtl/reset_sync.sv'; p = {}; c = R.reset_config(r / 'none');"
            "print([f['code'] for f in R.source_findings(r / 'none', [s], c, root=r, top='reset_sync', parts=p)], p)")
    out = {subprocess.run([sys.executable, "-c", code, str(ROOT)], cwd=c, capture_output=True, text=True, env=dict(os.environ)).stdout.strip() for c in (ROOT, tmp_path)}
    assert out == {"[] {'source': 'ran'}"}


# ---- the clock's way over the board -----------------------------------------------------------------------------------------------
def _i(kind: str, direction: str, **ds: float) -> dict:
    base = {"tsu_ns": 4.0, "th_ns": 1.0} if direction == "out" else {"tco_max_ns": 6.0, "tco_min_ns": 2.0}
    return {"name": "x", "kind": kind, "direction": direction, "ports": ["P"], "clock": "c", "data_sheet": {**base, "trace_ns": 0.6, **ds}}


@pytest.mark.parametrize("kind,direction,mx,mn", [
    ("source_synchronous", "out", 5.1, 0.1), ("forwarded_clock", "out", 4.1, -0.9), ("system_synchronous", "out", 4.6, -0.4),
    ("source_synchronous", "in", 6.1, 2.1), ("forwarded_clock", "in", 7.1, 3.1), ("system_synchronous", "in", 6.6, 2.6)])
def test_the_clocks_trace_is_added_or_taken_off_as_ug949_has_it(kind: str, direction: str, mx: float, mn: float) -> None:
    assert io_check.expected_delays(_i(kind, direction, clock_trace_ns=0.5)) == pytest.approx({"max": mx, "min": mn})
    # UG949 pp. 163-164, with the arrivals written out
    to_fpga, to_dev = {"source_synchronous": (0.5, 0.0), "forwarded_clock": (0.0, 0.5)}.get(kind, (0.0, 0.0))
    s = to_fpga - to_dev if direction == "out" else to_dev - to_fpga
    a, b = (4.0, -1.0) if direction == "out" else (6.0, 2.0)
    assert (mx, mn) == pytest.approx((a + 0.6 + s, b + 0.6 + s))


def _run(i: dict, mx: float, mn: float, extra: str = "") -> tuple[list[str], list[str]]:
    c = "set_input_delay" if i["direction"] == "in" else "set_output_delay"
    x = f"create_clock -name c -period 20 [get_ports CK]\n{extra}\n# from the data sheet\n{c} -clock c -max {mx} [get_ports P]\n# from the data sheet\n{c} -clock c -min {mn} [get_ports P]\n"
    r = io_check.evaluate(None, "synth", [("a.xdc", x)], [i], [], [])
    return [f["message"] for f in r["failures"]], [f"{w['code']} {w['note']}" for w in r["warnings"]]


def test_a_delay_from_the_old_formula_fails_where_it_is_unsafe_and_its_right_twin_passes() -> None:
    a, b = _i("source_synchronous", "out", clock_trace_ns=0.5), _i("forwarded_clock", "out", clock_trace_ns=0.5)
    assert _run(a, 5.1, 0.1) == ([], []) and _run(b, 4.1, -0.9) == ([], [])
    fa, fb = _run(a, 4.6, 0.1)[0], _run(b, 4.1, -0.4)[0]
    assert len(fa) == len(fb) == 1 and "-max 4.6 ns" in fa[0] and "5.1 ns" in fa[0] and "-min -0.4 ns" in fb[0] and "-0.9 ns" in fb[0]
    assert "0.5 ns is added, because the device sends the clock" in fa[0] and "0.5 ns is taken off, because this FPGA sends the clock" in fb[0]


@pytest.mark.parametrize("kind,direction,mx,mn,unsafe", [
    ("source_synchronous", "out", 4.6, -0.4, "-max is too small"), ("forwarded_clock", "out", 4.6, -0.4, "-min is too large"),
    ("source_synchronous", "in", 6.6, 2.6, "-min is too large"), ("forwarded_clock", "in", 6.6, 2.6, "-max is too small")])
def test_a_clock_trace_nobody_gave_is_a_warning_that_names_it_and_convicts_nobody(kind: str, direction: str, mx: float, mn: float, unsafe: str) -> None:
    i = _i(kind, direction)
    fails, warns = _run(i, mx, mn)
    assert not fails and len(warns) == 1 and warns[0].startswith("IO-CLOCK-TRACE") and "clock_trace_ns is not declared" in warns[0] and unsafe in warns[0]
    s = io_check.clock_trace_sign(i) * 0.5                       # the designer counted the clock's trace: right, and also when the sign turns
    assert not _run(i, mx + s, mn + s)[0]
    assert _run(i, mx - 1.0, mn)[0] and _run(i, mx, mn + 1.5)[0]  # further off than any trace as long as the data's explains
    assert _run({**i, "data_sheet": {**i["data_sheet"], "clock_trace_ns": 0.0}}, mx, mn) == ([], [])


@pytest.mark.parametrize("bad", [None, "0.5ns"])
def test_a_clock_trace_that_is_no_number_is_said_and_the_delays_are_still_judged(bad: object) -> None:
    i = _i("forwarded_clock", "out", clock_trace_ns=bad)
    fails, warns = _run(i, 3.0, 0.5)
    assert len(fails) == 2 and any("is not a number" in w for w in warns)


def test_a_common_board_clock_is_said_to_be_judged_without_skew() -> None:
    fails, warns = _run(_i("system_synchronous", "out"), 4.6, -0.4)
    assert not fails and len(warns) == 1 and "same moment" in warns[0] and "trace_min_ns" in warns[0] and "is not used" not in warns[0]
    assert "is not used" in _run(_i("system_synchronous", "out", clock_trace_ns=0.5), 4.6, -0.4)[1][0]
    skewed = _i("system_synchronous", "out", trace_min_ns=0.4, trace_max_ns=0.9)            # what the message says to do with a known skew
    assert io_check.expected_delays(skewed) == pytest.approx({"max": 4.9, "min": -0.6})


def test_a_clock_on_an_output_pin_is_one_the_fpga_sends_whatever_the_kind_says() -> None:
    gen = "create_generated_clock -name c -source [get_pins u/C] -divide_by 1 [get_ports CKO]"
    i = _i("source_synchronous", "out", clock_trace_ns=0.5)
    assert _run(i, 4.1, -0.9, gen)[0] == [] and _run(i, 5.1, 0.1, gen)[0]
    ddr = {"direction": "in", "kind": "source_synchronous", "clock_period_ns": 8.0, "data_sheet": {"dv_before_ns": 1.0, "dv_after_ns": 1.0}}
    assert io_check.clock_trace_note(ddr) == ""


@pytest.mark.parametrize("d,add,off", [("input", "add it to both if this FPGA does", "take the clock's trace off both if the device sends"),
                                       ("output", "add the clock's trace to both if the device sends", "take it off both if this FPGA does")])
def test_the_line_the_flow_proposes_agrees(d: str, add: str, off: str) -> None:
    t = KC._fix_for({"port": "P", "ref": "P", "class": d, "dir": d, "why": ""}, None)
    assert add in t and off in t
