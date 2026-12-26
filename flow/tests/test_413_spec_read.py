"""Brief 413: one reading of the spec (flow/spec_read.py). Every spelling here was found in a kept run's spec.yaml unless the row says otherwise."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from flow import spec_read as R

ROOT = Path(__file__).resolve().parents[2]
PORTS = [{"name": "clk", "direction": "input"}, {"name": "rst_x", "direction": "input"}, {"name": "q", "direction": "output"}]


@pytest.mark.parametrize("key", ["port", "name", "signal"])
@pytest.mark.parametrize("ports", [PORTS, []])
def test_the_port_under_each_key(key, ports):
    r = R.reset({"reset": {key: "rst_x"}, "ports": ports})
    assert (r.state, r.port) == ("input", "rst_x")


def test_a_plain_string_a_list_and_a_reset_only_in_ports():
    assert R.reset({"reset": "rst_x", "ports": PORTS}).port == "rst_x"
    r = R.reset({"reset": "rst_x, active low", "ports": PORTS})                                 # not in a kept spec
    assert (r.port, r.active_low) == ("rst_x", True)
    r = R.reset({"reset": [{"name": "rst_x", "polarity": "active low", "model": "reset"}], "ports": PORTS})
    assert (r.port, r.active_low, r.model) == ("rst_x", True, "reset")
    r = R.reset({"reset": None, "ports": [{"name": "CPU_RESETN", "dir": "in"}]})
    assert (r.state, r.port, r.active_low, r.stated) == ("input", "CPU_RESETN", True, False)


LOW = ["active_low", "active low", "active-low", "active low (button pressed reads 0)", "active-low (button pressed gives 0)",
       "active-low, asynchronous assert, synchronised release on clk", "active-low button, synchronised internally", "low",
       "low (the DE10-Lite buttons read 0 while pressed)", "0", 0, "Active Low", "negative"]          # the last two are not in a kept spec
HIGH = ["active_high", "active high", "active-high", "active high, synchronous to clk", "active-high (assumed, see open_questions)", "high", "1", 1, "positive"]


@pytest.mark.parametrize("key", ["polarity", "active", "active_level", "level"])
@pytest.mark.parametrize("text,low", [*((t, True) for t in LOW), *((t, False) for t in HIGH)])
def test_the_level_in_each_spelling(key, text, low):
    r = R.reset({"reset": {"name": "rst_x", key: text}, "ports": PORTS})
    assert (r.active_low, r.stated, r.low) == (low, True, low)


def test_a_level_nobody_stated_is_not_stated():
    r = R.reset({"reset": {"name": "rst_x"}, "ports": PORTS})
    assert (r.active_low, r.stated, r.low) == (None, False, False)
    assert R.reset({"reset": {"name": "rst_n"}}).low and not R.reset({"reset": {"name": "rst"}}).low
    assert not R.reset({"reset": {"name": "rst_n", "polarity": "active high"}}).low              # what is written wins over the name


@pytest.mark.parametrize("raw", [None, "none", "None", "n/a", "no", "-", "null", {"port": "none"}, {"name": "none", "note": "no reset, no state"},
                                 [{"name": "none", "note": "no reset port, no state"}], {"port": "none", "polarity": "none"}, {"model": "reprogram"}, {}, []])
def test_no_reset(raw):
    r = R.reset({"reset": raw, "ports": [{"name": "clk", "direction": "input"}]})
    assert (r.state, r.port) == ("none", None)


def test_unclear_is_never_none():
    ports = [{"name": "clk", "direction": "input"}]
    r = R.reset({"reset": {"name": "rst", "polarity": "active_high"}, "ports": ports})           # a net inside the top, or a port left out of ``ports``
    assert (r.state, r.port, r.net, r.low) == ("unclear", None, "rst", False) and "`rst`" in r.why
    r = R.reset({"reset": None, "ports": ports}, "Pressing the reset button clears the count.")
    assert r.state == "unclear" and "the request speaks of a reset" in r.why
    assert R.reset({"reset": None, "ports": ports}, "There is no reset input.").state == "none"
    assert R.reset({"reset": None, "ports": ports}, "The register's reset value is 0.").state == "none"


def test_a_name_that_is_a_port_wins_and_a_nets_level_is_not_the_ports():
    r = R.reset({"reset": {"port": "cpu_resetn", "name": "rst_n"}, "ports": [{"name": "cpu_resetn", "direction": "input"}]})
    assert (r.port, r.low) == ("cpu_resetn", True)
    r = R.reset({"reset": {"name": "rst", "polarity": "active_high"}, "ports": [{"name": "CPU_RESETN", "direction": "input"}]})
    assert (r.port, r.low) == ("CPU_RESETN", True)
    r = R.reset({"reset": {"port": "KEY[0]", "active": "low"}, "ports": [{"name": "KEY", "direction": "input", "width": 2}]})
    assert (r.port, r.low) == ("KEY[0]", True)


@pytest.mark.parametrize("entry,want", [({"direction": "input"}, "in"), ({"dir": "in"}, "in"), ({"dir": "output"}, "out"), ({"direction": "out"}, "out"),
                                        ({"direction": "inout"}, "inout"), ({"direction": "internal"}, "internal"), ({"dir": "internal"}, "internal"),
                                        ({"direction": "internal_input"}, "internal"), ({"direction": "internal_out"}, "internal"), ({}, "")])
def test_the_direction_in_each_spelling(entry, want):
    assert R.direction(entry) == want


@pytest.mark.parametrize("clock,mhz", [({"freq_mhz": 100}, 100), ({"freq_mhz": "100"}, 100), ({"frequency_mhz": 25.0}, 25), ({"freq_hz": 100000000}, 100),
                                       ({"frequency_hz": 25000000}, 25), ({"frequency": "100 MHz"}, 100), ({"freq": "25 MHz"}, 25), ({"period_ns": 8}, 125),
                                       ({"period": "10 ns"}, 100), ({"frequency": 100}, None), ({}, None)])
def test_a_clocks_frequency_in_each_spelling(clock, mhz):
    assert R.clock_mhz({"name": "clk", **clock}) == (pytest.approx(mhz) if mhz else None)


def test_clock_names_and_registers():
    assert R.clock_ports({"clocks": [{"name": "sys", "port": "CLK100MHZ"}]}) == ["CLK100MHZ", "sys", "clk"] and R.clock_ports({}) == ["clk"]
    rows = R.register_rows({"registers": {"map": [{"name": "A", "address": "0x04"}, {"name": "B", "addr": 8}, {"name": "C", "offset": 0}]}})
    assert [r["offset"] for r in rows] == ["0x04", 8, 0]


# ---- the callers -------------------------------------------------------------------------------------------------------------------------------
def test_the_lockstep_bench_and_the_generated_assertions_take_the_same_reset():
    from flow import sva_req
    for level, low in (("active low", True), ("active_low", True), ("active high", False)):
        spec = {"reset": {"name": "rst_x", "polarity": level}, "ports": PORTS}
        assert sva_req.reset_of(spec) == ("rst_x", low) == (R.reset(spec).port, R.reset(spec).low)
    src = (ROOT / "flow" / "lockstep.py").read_text()
    assert "spec_read.reset(spec)" in src and '!= "active-low"' not in src


def test_a_clock_in_any_spelling_reaches_the_board_check(tmp_path):
    from flow import derived_constants as D
    for clock in ("freq_mhz: 50", "frequency: 50 MHz", "period_ns: 20", "frequency_hz: 50000000"):
        (tmp_path / "spec.yaml").write_text(f"clocks: [{{name: CLK100MHZ, {clock}}}]\n")
        assert [f["code"] for f in D.spec_yaml_findings(tmp_path, ROOT, "nexys_a7_100t") if f["code"] == "CONST-CLK-02"] == ["CONST-CLK-02"], clock
    (tmp_path / "spec.yaml").write_text("clocks: [{name: CLK100MHZ, frequency: 100 MHz}]\n")
    assert not [f for f in D.spec_yaml_findings(tmp_path, ROOT, "nexys_a7_100t") if f["code"] == "CONST-CLK-02"]


def test_ports_written_with_dir_are_ports():
    from agent.core import constraints as C
    from flow import pin_groups as PG
    spec = {"clocks": [{"name": "sys", "port": "clk"}], "ports": [{"name": "clk", "dir": "in"}, {"name": "n", "dir": "internal"}, {"name": "led", "dir": "out"}]}
    assert set(C.spec_port_names(spec)) == {"clk", "led"} and list(C.spec_clock_port_names(spec)) == ["clk"]
    assert PG._is_output(spec["ports"][2]) and not PG._is_output(spec["ports"][0])


# ---- a new place that reads the reset for itself ---------------------------------------------------------------------------------------------
READS = {"port", "name", "signal", "polarity", "active", "active_level", "level", "active_low", "active_high"}
#: how many such lines a file may have because its ``reset`` is not spec.yaml's: a block's contract with one fixed shape, a proof target's own table
OTHER_RESETS = {"flow/contracts.py": 2, "flow/mutation_equiv.py": 2}


def _key(n: ast.AST) -> str | None:
    if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant):
        return n.slice.value
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and n.args and isinstance(n.args[0], ast.Constant):
        return n.args[0].value
    return None


def own_readings(source: str) -> list[int]:
    """The lines that take a port or a level out of a ``reset`` entry: ``x["reset"]["port"]``, or a name given ``x.get("reset")`` in the same function."""
    out: set[int] = set()
    tree = ast.parse(source)
    for scope in [tree, *(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))]:
        names = {t.id for n in ast.walk(scope) if isinstance(n, (ast.Assign, ast.NamedExpr)) and any(_key(x) == "reset" for x in ast.walk(n.value))
                 for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) for t in ast.walk(t) if isinstance(t, ast.Name)} if scope is not tree else set()
        for n in ast.walk(scope):
            if _key(n) in READS:
                of = n.value if isinstance(n, ast.Subscript) else n.func.value
                if any(_key(x) == "reset" or isinstance(x, ast.Name) and x.id in names for x in ast.walk(of)):
                    out.add(n.lineno)
    return sorted(out)


def test_the_scan_sees_a_reading_of_its_own():
    assert own_readings('def f(spec):\n    r = spec.get("reset") or {}\n    return r.get("port")\n') == [3]
    assert own_readings('low = "low" in str(spec["reset"].get("polarity"))\n') == [1]
    assert own_readings('def f(spec):\n    if (r := spec["reset"]):\n        return r["name"]\n') == [3]
    assert own_readings('def f(spec):\n    return spec_read.reset(spec).port, spec["reset"].get("model")\n') == []


def test_nothing_reads_the_specs_reset_without_the_reader():
    found = {}
    for top in ("agent", "flow", "navigator", "hwsw", "tools", "hil"):
        for f in sorted((ROOT / top).rglob("*.py")):
            rel = str(f.relative_to(ROOT))
            if "/tests/" in rel or rel == "flow/spec_read.py":
                continue
            if len(lines := own_readings(f.read_text(errors="replace"))) != OTHER_RESETS.get(rel, 0):
                found[rel] = lines
    assert not found, f"read the port and the level with flow.spec_read.reset(spec): {found}"
