"""Brief 337B2: the agent's side of the supplied soft processor. Keys, path refusals, staleness, the wall around the grader's folder, routing, the
firmware writer with a scripted model, and (where the tools are installed) the compile and the simulation on the behavioural model. No Vivado, no
model service."""
from __future__ import annotations

import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import yaml

import agent.core.tools  # noqa: F401  (registers the tools: brief 337B3, so one test run alone finds them)
from agent.core.runner import container_available
from agent.core.security import SecurityError
from agent.core.session import ROOT
from agent.graph import run as gr
from agent.graph.llm import Reply
from agent.graph.repair import stage2_owners
from agent.graph.roles import RoleJail, role_inputs
from flow.softcpu import agent as A
from flow.softcpu import config as C

sys.path.insert(0, str(ROOT / "pilots/337/mbv_console/tests"))
import grade as G  # noqa: E402

PILOT = ROOT / "pilots/337/mbv_console"
T1 = ROOT / "designs/t1_dimmer_counter"
HIDDEN = ("ref", "tests", "faults", "cheats")
SANDBOX = A.have_compiler() and container_available(image=A.IMAGE)
needs_compiler = pytest.mark.skipif(not SANDBOX, reason="needs the RISC-V compiler (Vivado) and the sandbox image")
SOC = {"memory_kb": 32, "uart_baud": 115200, "gpio_out_bits": 16, "gpio2_out_bits": 1, "gpio_in_bits": 16, "timer": True}
MAIN = '#include <stdint.h>\n#include "fda_soc.h"\nint main(void) { *(volatile uint32_t *)FDA_GPIO_OUT_BASE = 0x1234u; for (;;) { } }\n'


class OkRunner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        from agent.core.runner import RunResult
        return RunResult(0, f"{kind}: ok", "", 0.0)


#: the scripted model of the run (the runtime binds its client when it is made)
SCRIPT: dict = {}


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="soc_t", interview="off")
    r = gr.new_runtime(cfg, lambda messages, tools=None: SCRIPT["client"](messages, tools), runner=OkRunner())
    r.session.stage = "rtl-design-creation"
    yield r
    shutil.rmtree(runs, ignore_errors=True)


def soc_design(d: Path, main: str = MAIN, **soc) -> Path:
    """A minimal design with a processor: crt0 and main under fw/, a top that wires the pins."""
    rel = d.relative_to(ROOT).as_posix()
    (d / "rtl").mkdir(parents=True, exist_ok=True)
    (d / "fw").mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "flow/softcpu/selftest/crt0.S", d / "fw/crt0.S")
    (d / "fw/main.c").write_text(main)
    shutil.copy(PILOT / "ref/design.xdc", d / "design.xdc")
    shutil.copy(PILOT / "ref/rtl/mbv_console_top.sv", d / "rtl/top.sv")
    (d / "build.yaml").write_text(yaml.safe_dump({
        "top": "mbv_console_top", "part": "xc7a100tcsg324-1", "sources": [f"{rel}/rtl/*.sv"], "constraints": [f"{rel}/design.xdc"],
        "soc": {**SOC, **soc}, "firmware": {"sources": [f"{rel}/fw/crt0.S", f"{rel}/fw/main.c"]}}))
    return d


def edit(d: Path, **kv) -> None:
    cfg = yaml.safe_load((d / "build.yaml").read_text())
    cfg.update(kv)
    (d / "build.yaml").write_text(yaml.safe_dump(cfg))


def test_build_yaml_accepts_soc_and_firmware_with_the_flows_checks(rt):
    from agent.core.tools import load_build_cfg
    soc_design(rt.design)
    assert load_build_cfg(rt.session)["soc"]["memory_kb"] == 32
    edit(rt.design, soc={**SOC, "memory_kb": 7})
    with pytest.raises(SecurityError, match="memory_kb"):
        load_build_cfg(rt.session)


def test_a_program_outside_the_design_is_refused_as_a_source(rt):
    from agent.core.tools import load_build_cfg
    soc_design(rt.design)
    edit(rt.design, firmware={"sources": ["pilots/337/mbv_console/ref/fw/main.c"]})
    with pytest.raises(SecurityError, match="inside the design"):
        load_build_cfg(rt.session)


@pytest.mark.parametrize("name,text,why", [
    ("include", '#include "/etc/hostname"\n', "#include"),
    ("include_up", '#include "../../pilots/337/mbv_console/ref/fw/main.c"\n', "#include"),
    ("include_macro", '#define F "x.h"\n#include F\n', "#include"),
    ("incbin", '__asm__(".incbin \\"/etc/hostname\\"");\n', "incbin"),
])
def test_a_source_that_reaches_outside_is_refused(rt, name, text, why):
    soc_design(rt.design, main=text + MAIN)
    r = A.compile_design(rt.design, ROOT)
    assert not r["ok"] and r["kind"] == "refused" and why in r["errors"], r


@pytest.mark.parametrize("script", ["INCLUDE /etc/hostname\n", "SECTIONS { .x : { /etc/hostname(.text) } }\n", 'INPUT("a.o")\n'])
def test_a_linker_script_that_reads_a_file_is_refused(rt, script):
    soc_design(rt.design)
    (rt.design / "fw/link.ld").write_text(script)
    rel = rt.design.relative_to(ROOT).as_posix()
    edit(rt.design, firmware={"sources": [f"{rel}/fw/main.c"], "linker_script": f"{rel}/fw/link.ld"})
    r = A.compile_design(rt.design, ROOT)
    assert not r["ok"] and r["kind"] == "refused", r


def test_the_supplied_linker_script_would_pass_the_refusals():
    assert A.refusals_linker("link.ld", C.linker_script(C.soc_params({"soc": SOC}))) == []


@pytest.mark.parametrize("role", ["clarify", "model", "tests", "rtl", "firmware"])
def test_no_role_can_read_the_graders_folder(rt, role):
    jail = RoleJail(rt.session.jail, role)
    seen = 0
    for sub in HIDDEN:
        for f in sorted((PILOT / sub).rglob("*"))[:3]:
            for path in (f.relative_to(ROOT).as_posix(), str(f), "../../" + f.relative_to(ROOT).as_posix(), "@shell/../" + f.relative_to(ROOT).as_posix()):
                try:
                    got = jail.resolve(path)
                except SecurityError:
                    pass
                else:                                   # a path inside the design (no such file there), never the grader's
                    assert rt.design.resolve() in got.parents or (rt.design.resolve() == got), (path, got)
                    assert not got.is_file(), (path, got)
                seen += 1
    assert seen > 12
    soc_design(rt.design)
    assert not any("pilots/" in k for k in role_inputs(rt.session, role, previous=True))


@needs_compiler
def test_the_compiler_sandbox_does_not_hold_the_graders_folder(rt):
    """A path the text checks cannot see (split across string pieces): the file is simply not there in the sandbox."""
    hidden = PILOT / "ref/fw/main.c"
    split = str(hidden)
    soc_design(rt.design, main=f'__asm__(".inc" "bin \\"{split[:9]}" "{split[9:]}\\"");\n' + MAIN)
    r = A.compile_design(rt.design, ROOT)
    assert not r["ok"] and r["kind"] == "compile" and "file not found" in r["errors"], r


def test_without_the_sandbox_nothing_is_compiled(rt, monkeypatch):
    soc_design(rt.design)
    monkeypatch.setattr(A, "_container", lambda *a: None)
    monkeypatch.setattr(A, "have_compiler", lambda: True)
    monkeypatch.setattr(A, "compiler_prefix", lambda: "/nowhere/bin/riscv-")
    monkeypatch.delenv("FDA_FW_HOST", raising=False)
    assert A.compile_design(rt.design, ROOT)["kind"] == "no_sandbox"


def test_the_sheet_is_written_before_any_c(rt):
    soc_design(rt.design)
    shutil.rmtree(rt.design / "fw")
    seen: list = []
    gr.firmware_turn(rt, {}, lambda role, reasons: seen.append((role, reasons, (rt.design / "build/soc/interface.md").read_text())))
    assert seen[0][:2] == ("firmware", None) and "0x40600000" in seen[0][2]
    assert "build/soc/fda_soc.h" in role_inputs(rt.session, "firmware")


def test_the_firmware_writer_is_not_run_for_another_design(rt):
    shutil.copytree(T1 / "rtl", rt.design / "rtl", dirs_exist_ok=True)
    shutil.copy(T1 / "build.yaml", rt.design / "build.yaml")
    gr.firmware_turn(rt, {}, lambda *a: pytest.fail("ran"))
    assert A.sim_sources(rt.design) == []


@needs_compiler
def test_compile_reports_size_and_errors_and_a_changed_parameter_makes_it_stale(rt):
    soc_design(rt.design)
    r = A.compile_design(rt.design, ROOT)
    assert r["ok"] and 0 < r["used_bytes"] < r["memory_bytes"] == 32768, r
    assert A.status(rt.design, ROOT) == (True, "")
    soc_design(rt.design, memory_kb=16)
    assert "stale" in A.status(rt.design, ROOT)[1]
    (rt.design / "fw/main.c").write_text("int main(void) { return missing; }\n")
    r = A.compile_design(rt.design, ROOT)
    assert not r["ok"] and r["kind"] == "compile" and "missing" in r["errors"]
    assert not A.status(rt.design, ROOT)[0]


@needs_compiler
def test_a_scripted_firmware_writer_writes_and_compiles(rt, monkeypatch):
    soc_design(rt.design)
    (rt.design / "fw/main.c").unlink()
    seen: list = []

    def client(messages, tools=None):
        done = sum(1 for m in messages if m["role"] == "tool")
        seen.append([t["function"]["name"] for t in tools or []] if not done else messages[-1]["content"])
        if done == 0:
            return Reply("", [{"id": "c0", "name": "write_file", "args": {"file_path": "/fw/main.c", "content": MAIN}},
                              ], prompt_tokens=10, completion_tokens=5, cost=0.0)
        if done == 1:
            return Reply("", [{"id": "c1", "name": "fda_compile_firmware", "args": {}}], prompt_tokens=10, completion_tokens=5, cost=0.0)
        return Reply("DONE", [], prompt_tokens=10, completion_tokens=5, cost=0.0)

    monkeypatch.setitem(SCRIPT, "client", client)
    gr.run_writing_role(rt, "firmware", "You write the program.", ("compile_firmware",), False)
    assert (rt.design / "fw/main.c").read_text() == MAIN, seen
    assert any(isinstance(x, str) and "bytes used" in x for x in seen), seen
    assert "fda_compile_firmware" in seen[0]


def test_routing():
    base = {"lint": {"ok": True}, "contract": {"ok": True}, "verif": {"reached": "V3"}}
    owners, _ = stage2_owners({**base, "simulate": {"ok": False, "kind": "firmware", "text": "main.c: error: x"}})
    assert list(owners) == ["firmware"]
    mismatch = {"ok": False, "first_failure": {"test": "t", "message": ["AssertionError: LED"]}, "text": "assert"}
    assert list(stage2_owners({**base, "simulate": mismatch})[0]) == ["rtl"]
    assert list(stage2_owners({**base, "simulate": {**mismatch, "fault_owner": "firmware"}})[0]) == ["firmware"]
    assert list(stage2_owners({**base, "simulate": {**mismatch, "fault_owner": "rtl"}})[0]) == ["rtl"]


@needs_compiler
@pytest.mark.skipif(not shutil.which("iverilog"), reason="needs Icarus and cocotb")
def test_the_self_test_tells_a_wiring_fault_from_a_program_fault(rt):
    pytest.importorskip("cocotb")
    soc_design(rt.design)
    run = [sys.executable, str(ROOT / "flow/softcpu/selftest/run.py"), str(rt.design), "mbv_console_top"]
    assert A.prepare_sim(rt.design, ROOT)["ok"]
    assert subprocess.run(run, cwd=ROOT, capture_output=True).returncode == 0
    top = rt.design / "rtl/top.sv"
    text = top.read_text()
    top.write_text(text.replace(".ext_resetn   (CPU_RESETN)", ".ext_resetn   (1'b1)"))
    assert top.read_text() != text
    assert subprocess.run(run, cwd=ROOT, capture_output=True).returncode == 1


def test_the_scan_refuses_a_backslash_inside_a_string(tmp_path):
    """Two inert cheats found in review hid Verilog in an attribute string (``\\044`` for the dollar sign). Vivado escapes such a string in the netlist, so
    nothing ran; the grader now refuses the construct itself. The scan is a second barrier, not a proof: what runs is only the netlist."""
    hidden_call = tmp_path / "a.sv"
    hidden_call.write_text('module m; (* keep = "\\" *) initial \\044finish; (* x = "\\044display(1)" *) wire w; endmodule\n')
    octal = tmp_path / "b.sv"
    octal.write_text('(* note = "\\044finish" *) module n; endmodule\n')
    plain = tmp_path / "c.sv"
    plain.write_text('(* dont_touch = "true" *) module p; endmodule // "\\n" in a comment is nothing\n')
    assert any("backslash" in x for x in G.scan([hidden_call])) and any("backslash" in x for x in G.scan([octal]))
    assert G.scan([plain]) == []


BENCH = '''import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import Timer

ROOT = Path(__file__).resolve().parents[DEPTH]
sys.path.insert(0, str(ROOT))
from flow import cocotb_run


@cocotb.test()
async def leds(dut):
    dut.UART_TXD_IN.value = 1
    dut.CPU_RESETN.value = 0
    cocotb.start_soon(Clock(dut.CLK100MHZ, 10, unit="ns").start())
    await Timer(2, unit="us")
    dut.CPU_RESETN.value = 1
    await Timer(20, unit="us")
    assert int(dut.LED.value) == 0x1234, hex(int(dut.LED.value))


def test_leds():
    d = Path(__file__).resolve().parents[1]
    cocotb_run.run("soc_t_leds", "mbv_console_top", sorted((d / "rtl").glob("*.sv")), Path(__file__).stem, Path(__file__).parent)
'''


@needs_compiler
def test_the_simulate_tool_runs_the_designs_bench_with_the_program_in_the_sandbox(rt):
    """The path a run takes: compile, model, the design's own cocotb bench in the container; and on a wiring fault the self-test's verdict."""
    from agent.core.registry import dispatch
    from agent.core.runner import ContainerRunner
    soc_design(rt.design)
    (rt.design / "tests").mkdir(exist_ok=True)
    depth = len((rt.design / "tests/x").relative_to(ROOT).parts) - 1
    (rt.design / "tests/test_soc_rtl.py").write_text(BENCH.replace("DEPTH", str(depth)))
    rt.session.runner = ContainerRunner(rt.design, ROOT)
    r = dispatch(rt.session, "simulate", {"sim": "icarus"})
    assert r["ok"], r["output"][-3000:]
    top = rt.design / "rtl/top.sv"
    top.write_text(top.read_text().replace(".gpio_o       (LED),", ".gpio_o       ({lo, hi}),").replace("  fda_mbv_soc u_soc (", "  wire [7:0] lo, hi;\n  assign LED = {hi, lo};\n  fda_mbv_soc u_soc ("))
    r = dispatch(rt.session, "simulate", {"sim": "icarus"})
    assert not r["ok"] and r.get("fault_owner") == "rtl", r["output"][-3000:]
    (rt.design / "fw/main.c").write_text("int main(void) { return nothing; }\n")
    r = dispatch(rt.session, "simulate", {"sim": "icarus"})
    assert not r["ok"] and r.get("kind") == "firmware" and "nothing" in r["output"], r


def test_a_wiring_refusal_is_not_recorded_as_a_build_failure_or_a_catch(tmp_path):
    sys.path.insert(0, str(PILOT / "faults"))
    import run_faults as F
    line = "ERROR: wiring.tcl: the processor does not drive the design's pins (1 finding(s)): ext_resetn: a constant"
    reason = line.split("wiring.tcl: ")[1]
    assert F.build_failure(tmp_path, {"build_failed": True, "why": f"the design does not synthesise: {line} | ERROR: x"}) == (F.REFUSED, reason)
    (tmp_path / "netlist").mkdir()
    (tmp_path / "netlist" / "netlist.out").write_text(f"##     puts \"ERROR: wiring.tcl: $msg\"\n{line}\n")
    assert F.build_failure(tmp_path, {"build_failed": True, "failed": []}) == (F.REFUSED, reason)


def test_any_other_build_failure_stays_not_a_catch(tmp_path):
    sys.path.insert(0, str(PILOT / "faults"))
    import run_faults as F
    assert F.build_failure(tmp_path, {"build_failed": True, "why": "the design does not synthesise: ERROR: [Synth 8-1] bad"})[0] == F.NOT_A_CATCH
    (tmp_path / "netlist").mkdir()
    (tmp_path / "netlist" / "netlist.out").write_text("ERROR: [Synth 8-1] bad\n")
    assert F.build_failure(tmp_path, {"build_failed": True, "failed": []}) == (F.NOT_A_CATCH, None)
