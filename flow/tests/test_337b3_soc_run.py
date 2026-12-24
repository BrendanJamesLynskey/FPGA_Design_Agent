"""Brief 337B3: what a scripted run with ``--soc on`` found, and the wall around files outside the design in such a run. No Vivado, no
model service; the tests that run Verilator skip without it."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

import pytest
import yaml

from agent.core.registry import dispatch
from agent.core.runner import LocalRunner
from agent.core.security import SecurityError
from agent.core.session import ROOT, Session
from agent.core.tools import _verilator_version
from agent.graph import run as gr
from agent.graph.roles import RoleJail, role_session
from flow import standards_check as sc
from flow.softcpu import agent as A

T1 = ROOT / "designs/t1_dimmer_counter"
MARK = "zz_PROBE_MARKER_337B3"
TOP = """module mbv_console_top (
  input  wire CLK100MHZ, input wire CPU_RESETN, input wire UART_TXD_IN, output wire UART_RXD_OUT,
  output wire [15:0] LED, output wire LED16_G);
  fda_mbv_soc u_soc (.clk(CLK100MHZ), .ext_resetn(CPU_RESETN), .uart_rxd(UART_TXD_IN), .uart_txd(UART_RXD_OUT),
                     .gpio_o(LED), .gpio2_o(LED16_G));
endmodule
"""


@pytest.fixture
def outside():
    """A file under the repository, outside any design: what a role must not be able to read."""
    d = ROOT / f"_probe_337b3_{uuid.uuid4().hex[:6]}"
    d.mkdir()
    (d / "secret.yaml").write_text(f"{MARK}: 1\n")
    yield f"{d.name}/secret.yaml"
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def soc_rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="soc_t", interview="off", soc="on")
    rt = gr.new_runtime(cfg, lambda messages, tools=None: None, runner=LocalRunner())   # without a runner the run needs the sandbox image
    rt.session.stage = "rtl-design-creation"
    yield rt
    shutil.rmtree(runs, ignore_errors=True)


def build_yaml(design: Path) -> None:
    rel = design.relative_to(ROOT).as_posix()
    (design / "rtl").mkdir(exist_ok=True)
    (design / "design.xdc").write_text("set_property PACKAGE_PIN E3 [get_ports CLK100MHZ]\n")
    (design / "build.yaml").write_text(yaml.safe_dump({"top": "mbv_console_top", "part": "xc7a100tcsg324-1", "sources": [f"{rel}/rtl/*.sv"],
                                                       "constraints": [f"{rel}/design.xdc"], "soc": {"gpio_out_bits": 16, "gpio2_out_bits": 1}}))


# ---- the test shell -----------------------------------------------------------------------------------------------------------

def test_soc_on_builds_without_the_test_shell(soc_rt):
    """The processor's UART is the board's serial pins, so the test shell (which takes them) cannot be in the design."""
    assert soc_rt.cfg.no_shell and (soc_rt.design / ".no_shell").is_file() and A.is_guarded(soc_rt.design)


def test_without_soc_nothing_changes(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    try:
        rt = gr.new_runtime(gr.Config(spec_md=T1 / "spec.md", name="plain_t", interview="off"), lambda m, t=None: None)
        assert not rt.cfg.no_shell and not (rt.design / ".no_shell").is_file() and not A.is_guarded(rt.design)
        assert RoleJail(rt.session.jail, "rtl").content_refusal("rtl/a.sv", '`include "a/b.svh"\n') is None
    finally:
        shutil.rmtree(runs, ignore_errors=True)


@pytest.mark.skipif(not (A.sandbox_available() and _verilator_version() and shutil.which("iverilog")), reason="needs the sandbox image (lint runs only there)")
def test_lint_passes_a_correct_top_around_the_processor(soc_rt):
    """Lint also elaborates under Icarus, which was given no black box for the processor: every such design failed with an unknown module."""
    build_yaml(soc_rt.design)
    (soc_rt.design / "rtl/top.sv").write_text(TOP)
    r = dispatch(soc_rt.session, "lint", {})
    assert "Unknown module type" not in r["output"] and "icarus elaboration" not in r["output"], r["output"][-1500:]


# ---- the standards gate on the supplied processor -----------------------------------------------------------------------------

def std(design: Path, soc: bool = True, asynchronous: bool = True, crossing_from: str = "async", top: str = TOP) -> dict[str, list[str]]:
    (design / "rtl").mkdir(parents=True, exist_ok=True)
    (design / "rtl/top.sv").write_text(top)
    cfg = {"top": "mbv_console_top", "part": "xc7a100tcsg324-1"}
    if soc:
        cfg["soc"] = {"gpio_out_bits": 16, "gpio2_out_bits": 1}
    (design / "build.yaml").write_text(yaml.safe_dump(cfg))
    (design / "spec.yaml").write_text(yaml.safe_dump({"top": "mbv_console_top", "reset": {"port": "CPU_RESETN", "asynchronous_input": asynchronous}}))
    (design / "architecture.yaml").write_text(yaml.safe_dump({
        "schema": "fpga-design-agent/architecture/v1", "blocks": [{"name": "fda_mbv_soc", "function": "processor"}], "interfaces": [],
        "clock_domains": [{"name": "sys", "clock": "CLK100MHZ", "freq_mhz": 100}], "reset": {"synchronisers": []},
        "crossings": [{"from": crossing_from, "to": "sys", "signal": "UART_TXD_IN", "primitive": "sync2", "inline_in": "fda_mbv_soc"}]}))
    c = sc.Check(design, ROOT, "base")
    c.rule_cdc()
    c.rule_reset_boundary()
    return {r: [f.message for f in c.findings[r]] for r in ("STD-CDC-01", "STD-RST-02")}


def test_the_processors_own_synchronisers_satisfy_the_standards(tmp_path):
    assert std(tmp_path / "d") == {"STD-CDC-01": [], "STD-RST-02": []}


def test_the_same_design_without_soc_still_fails_both(tmp_path):
    f = std(tmp_path / "d", soc=False)
    assert any("inline_in fda_mbv_soc is not a module" in m for m in f["STD-CDC-01"]) and any("goes straight to fda_mbv_soc" in m for m in f["STD-RST-02"])


def test_only_an_asynchronous_pin_is_crossed_inside_the_processor(tmp_path):
    assert std(tmp_path / "d", crossing_from="sys")["STD-CDC-01"]


def test_the_reset_still_may_not_reach_anything_else(tmp_path):
    bad = TOP.replace("  fda_mbv_soc u_soc", "  other u_o (.rst(CPU_RESETN));\n  fda_mbv_soc u_soc")
    assert any("goes straight to other" in m for m in std(tmp_path / "d", top=bad)["STD-RST-02"])


def test_the_reset_on_another_port_of_the_processor_fails(tmp_path):
    bad = TOP.replace(".ext_resetn(CPU_RESETN)", ".ext_resetn(1'b1)").replace(".gpio_o(LED)", ".gpio_i(CPU_RESETN), .gpio_o(LED)")
    assert any("goes straight to fda_mbv_soc" in m for m in std(tmp_path / "d", top=bad)["STD-RST-02"])


# ---- files outside the design -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name,text", [
    ("a.sv", '`include "pilots/337/mbv_console/hidden/spec.yaml"\n'),
    ("a.sv", '`include ".env"\n'),
    ("a.sv", '`define F "x.svh"\n`include `F\n'),
    ("a.sv", '`define I `include\n`I "pilots/x"\n'),
    ("a.sv", '`include /* c */ "pilots/x"\n'),
    ("a.sv", '`include <pilots/x>\n'),
    ("a.svh", '`include ".env"\n'),
    ("a.sv", 'initial $readmemh("pilots/x.hex", m);\n'),
    ("a.sv", 'initial $readmemb(FILE, m);\n'),
    ("a.vhd", 'file f : text open read_mode is "pilots/x";\n'),
])
def test_a_read_outside_the_design_is_found(name, text):
    assert A.outside_reads(name, text), text


@pytest.mark.parametrize("name,text", [
    ("a.sv", '`include "defs.svh"\n'),
    ("a.sv", '  `include "v_macros.svh"  // the checkers\n'),
    ("a.sv", 'initial $readmemh("rom.hex", m);\n'),
    ("ARCHITECTURE.md", "No `include is used.\nThe `include` directive is not needed.\n"),
    ("a.py", "# `include nothing\n"),
])
def test_a_plain_file_name_and_prose_pass(name, text):
    if name == "ARCHITECTURE.md":
        text = "The `include` directive is not needed.\n"
    assert A.outside_reads(name, text) == [], text


def test_the_write_of_such_a_file_is_refused(soc_rt):
    r = dispatch(role_session(soc_rt.session, "rtl"), "write_file", {"path": "rtl/a.sv", "content": '`include "pilots/x"\n'})
    assert r.get("refused") and not (soc_rt.design / "rtl/a.sv").exists(), r


@pytest.mark.skipif(not (A.sandbox_available() and _verilator_version()), reason="needs the sandbox image (lint runs only there)")
def test_lint_does_not_echo_a_file_outside_the_design(soc_rt, outside):
    """Lint runs on the host from the repository root: before this guard, a relative include printed the file's lines in the findings."""
    build_yaml(soc_rt.design)
    (soc_rt.design / "rtl/top.sv").write_text(f'`include "{outside}"\n' + TOP)      # put there past the write check
    r = dispatch(role_session(soc_rt.session, "rtl"), "lint", {})
    assert r.get("rule") == "source-scan" and MARK not in str(r), str(r)[:600]


@pytest.mark.parametrize("role", ["clarify", "model", "tests", "rtl", "firmware"])
def test_no_role_reads_the_pilots_hidden_files_with_its_file_tools(soc_rt, role):
    pilot = ROOT / "pilots/337/mbv_console"
    files = [f for sub in ("hidden", "ref", "tests", "faults", "cheats") for f in sorted((pilot / sub).rglob("*")) if f.is_file()]
    files += [f for f in sorted((ROOT / "results").glob("337*/**/*")) if f.is_file()][:20]
    s, n = role_session(soc_rt.session, role), 0
    for f in files:
        rel = f.relative_to(ROOT).as_posix()
        for path in (rel, str(f), "../../../" + rel, "@shell/../" + rel):
            r = dispatch(s, "read_file", {"path": path})
            assert r.get("refused") or r.get("ok") is False, (role, path, str(r)[:200])
            n += 1
    assert len(files) > 20 and n > 80


def test_formal_is_refused_in_a_soc_run(soc_rt):
    r = dispatch(soc_rt.session, "formal", {})
    assert not r["ok"] and "soft processor" in r["output"], r


# ---- the live configuration (--verif-level V2, the Claude Code arm) -------------------------------------------------------------

@pytest.mark.parametrize("soc", [True, False])
def test_the_arms_tool_server_sandboxes_the_bench_in_a_soc_run(soc_rt, soc, monkeypatch):
    """The Claude Code arm's tool server builds its own session, on the host's runner; a role there can call ``simulate``."""
    from agent.core.runner import ContainerRunner
    from agent.mcp_server.server import sandbox_soc_run
    if not soc:
        (soc_rt.design / ".soc_run").unlink()
    monkeypatch.setattr(rn, "container_available", lambda *a, **k: True)
    ses = Session(design=soc_rt.design, board="nexys_a7_100t")
    sandbox_soc_run(ses)
    assert isinstance(ses.runner, ContainerRunner if soc else LocalRunner)


def test_the_sandbox_of_the_bench_does_not_mount_the_graders_folder(soc_rt):
    from agent.core.runner import ContainerRunner
    argv = ContainerRunner(soc_rt.design, ROOT).container_argv(["python3", "-V"], None)
    mounts = [argv[i + 1].split(":")[0] for i, a in enumerate(argv) if a == "-v"]
    bad = [ROOT / "pilots", ROOT / "results"]
    assert mounts and not any(Path(m) == b or b in Path(m).parents or Path(m) in b.parents for m in mounts for b in bad), mounts


# --- host tools see only the design ---------------------------------------------------------------------------

from agent.core import constraints as con  # noqa: E402
from agent.core import constraints_sdc as sdc  # noqa: E402
from agent.core import runner as rn  # noqa: E402
from agent.core.tools import load_build_cfg, scan_sources  # noqa: E402


@pytest.mark.parametrize("entry", ["designs/x/rtl/*", "designs/x/rtl/a.txt", "designs/x/rtl/a.yaml", "designs/x/rtl/noext"])
def test_a_source_entry_that_is_not_hdl_is_refused(tmp_path, entry):
    assert A.source_refusals({"sources": [entry]}, tmp_path, tmp_path / "designs" / "x")


def test_hdl_sources_pass_and_netlists_do_not(tmp_path):
    d = tmp_path / "designs" / "x"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / "a.sv").write_text("module a; endmodule\n")
    assert A.source_refusals({"sources": ["designs/x/rtl/*.sv"]}, tmp_path, d) == []
    assert A.source_refusals({"sources": ["designs/x/rtl/*.sv"], "netlists": ["a.edf"]}, tmp_path, d)


def test_a_build_yaml_with_another_kind_of_source_is_refused_at_write_and_before_a_tool(soc_rt):
    d = soc_rt.design
    build_yaml(d)
    cfg = yaml.safe_load((d / "build.yaml").read_text())
    cfg["sources"].append(f"{d.relative_to(ROOT)}/rtl/*.txt")
    text = yaml.safe_dump(cfg)
    assert RoleJail(soc_rt.session.jail, "rtl").content_refusal("build.yaml", text)
    (d / "rtl").mkdir(exist_ok=True)
    (d / "rtl" / "a.txt").write_text("x\n")
    (d / "rtl" / "a.sv").write_text("module a; endmodule\n")
    (d / "rtl" / "a.sv").write_text("module a; endmodule\n")
    (d / "build.yaml").write_text(text)
    with pytest.raises(SecurityError, match="must end in"):
        load_build_cfg(soc_rt.session)
    assert any("must end in" in x for x in scan_sources(soc_rt.session, python=False, hdl=True))


def test_an_include_resolves_in_the_design_or_shell_and_never_at_the_root(tmp_path):
    d = tmp_path / "designs" / "x"
    (d / "rtl").mkdir(parents=True)
    (tmp_path / "shell").mkdir()
    (d / "rtl" / "defs.svh").write_text("")
    (tmp_path / "shell" / "s.svh").write_text("")
    ok = '`include "defs.svh"\n`include "s.svh"\n'
    assert A.outside_reads("rtl/a.sv", ok, tmp_path, d) == []
    assert A.outside_reads("rtl/a.sv", '`include "absent.svh"\n', tmp_path, d)
    (tmp_path / "defs.svh").write_text("")
    assert A.outside_reads("rtl/a.sv", '`include "defs.svh"\n', tmp_path, d)
    assert A.outside_reads("rtl/a.sv", '`include "defs.svh"\n', tmp_path)
    (tmp_path / "rom.hex").write_text("0\n")
    assert A.outside_reads("rtl/a.sv", 'initial $readmemh("rom.hex", m);\n', tmp_path, d)
    assert A.outside_reads("rtl/a.sv", 'initial $readmemh("other.hex", m);\n', tmp_path, d) == []


def test_a_link_in_the_design_is_refused(soc_rt, outside):
    d = soc_rt.design
    (d / "rtl").mkdir(exist_ok=True)
    (d / "rtl" / "l.svh").symlink_to(outside)
    assert any("symbolic link" in x for x in scan_sources(soc_rt.session, python=False, hdl=True))


def test_no_host_fallback_when_the_sandbox_is_missing(soc_rt, monkeypatch):
    monkeypatch.setattr(rn, "container_available", lambda *a, **k: False)
    with pytest.raises(A.Refused):
        A.host_tool(soc_rt.design, ROOT, "lint", ["verilator", "--version"], 30)
    from agent.mcp_server.server import sandbox_soc_run
    with pytest.raises(SystemExit):
        sandbox_soc_run(soc_rt.session)


ODD_LINES = [
    "set_false_path -from [get_ports {a#b}]; set_load 1 x",
    'set_false_path -from [get_ports "a#b"]; set_load 1 x',
    'set_property A "#" [current_design]',
    'set_property A x"y ";# z',
    'set_property A "x\n# "; set_load 1 x',
    "set_property A {x\n# }; set_load 1 x",
    "set_property A b\x0c# c",
    "set_property A [{pwd}] [current_design]",
    "set_property A [::pwd] [current_design]",
    'set_property A {*}";# z',
    "set_false_path -from [get_ports a] # why",
]


@pytest.mark.parametrize("text", ODD_LINES)
def test_a_hash_is_a_comment_only_where_a_command_starts(text):
    assert con.check_xdc_safety(text)
    assert sdc.check_sdc_safety(text)


@pytest.mark.parametrize("text", [
    "# a comment with { an open brace and \"a quote",
    "set_false_path -from [get_ports a] ;# why",
    "set_false_path -from [get_ports {led[0]}]; # why",
    "set_false_path -from [get_ports led[0]]",
    'create_clock -name c -period 10.0 -waveform {0 5} [get_ports { clk }];  #IO_L12P Sch=clk100mhz {x}',
    "set_property -dict {PACKAGE_PIN E3 IOSTANDARD LVCMOS33} [get_ports {clk}]\r",
])
def test_ordinary_constraints_and_comments_pass(text):
    assert con.check_xdc_safety(text) == []


def test_a_soc_run_reads_the_hidden_spec_once(soc_rt, tmp_path):
    f = tmp_path / "spec.yaml"
    f.write_text("name: x\n")
    soc_rt.cfg.hidden_spec, soc_rt.oracle_llm = f, lambda system, user: {}
    gr._spec_oracle(soc_rt)
    f.unlink()
    assert gr._spec_oracle(soc_rt)._file == "name: x\n"
