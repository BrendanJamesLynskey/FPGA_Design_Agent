"""Brief 359: make the simulator output that agent/tests/test_359_assertion_owner.py reads, on a small neutral design and checker.

    python3 results/359_assertion_owner/capture.py <empty scratch directory>

Needs Verilator 5.036+ and Icarus on PATH and cocotb. Each case is its own design directory (rtl/, verif/checkers/, tests/) built by
flow.cocotb_run and run by pytest, as the ``simulate`` tool does; the file keeps what the stage 2 gate keeps: the first failing test
(agent.core.tools.first_failure) and the last 3000 characters of the output. Machine paths are replaced by /work/repo and /work/design.
"""
import json
import os
import re
import site
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent.core.tools import first_failure  # noqa: E402

OUT = ROOT / "agent" / "tests" / "fixtures" / "359_assertion_outputs.json"
HEAD = "`timescale 1ns/1ps\n"
PULSE = HEAD + """module pulse (input logic clk, input logic rst, output logic [1:0] q);
  always_ff @(posedge clk) begin
    if (rst) q <= 2'd0;
    else     q <= q + 2'd1;
  end
%s
endmodule
"""
TOP = HEAD + """module pulse_top (input logic clk, input logic rst, output logic [1:0] q);
  pulse u_pulse (.clk(clk), .rst(rst), .q(q));
  pulse_checker u_checker (.clk(clk), .rst(rst), .q(q));
endmodule
"""
CHECKER = HEAD + """module pulse_checker (input logic clk, input logic rst, input logic [1:0] q);
%s
endmodule
"""
BENCH = '''from pathlib import Path
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

D = Path(__file__).resolve().parents[1]


@cocotb.test()
async def test_counts(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value = 1
    await ClockCycles(dut.clk, 3)
    dut.rst.value = 0
    await ClockCycles(dut.clk, 20)


def test_rtl():
    from flow.cocotb_run import run
    run("pulse_359", "pulse_top", [D / "rtl" / "pulse.sv", D / "verif" / "checkers" / "pulse_checker.sv", D / "rtl" / "pulse_top.sv"],
        "test_pulse_rtl", D / "tests", build_root=D / "build", seed=1)
'''
PROP = "  A_never_two: assert property (@(posedge clk) disable iff (rst) q != 2'd2)"
ALWAYS = "  always @(posedge clk)\n    if (!rst) "
# case -> (checker body, text added to the RTL module, simulators)
CASES = {
    "immediate": (ALWAYS + "A_never_two: assert (q != 2'd2);", "", ["verilator"]),
    "immediate_msg": (ALWAYS + "A_never_two: assert (q != 2'd2) else $error(\"q reached two\");", "", ["verilator"]),
    "property": (PROP + ";", "", ["verilator"]),
    "property_msg": (PROP + " else $error(\"q reached two\");", "", ["verilator"]),
    "error": (ALWAYS + "if (q == 2'd2) $error(\"q reached two\");", "", ["verilator", "icarus"]),
    "fatal": (ALWAYS + "if (q == 2'd2) $fatal(1, \"q reached two\");", "", ["verilator", "icarus"]),
    "assert": (ALWAYS + "assert (q != 2'd2);", "", ["icarus"]),
    "assert_fatal": (ALWAYS + "assert (q != 2'd2) else $fatal(1, \"q reached two\");", "", ["icarus"]),
    "in_rtl": ("", PROP + ";", ["verilator"]),
    "syntax": (PROP + " else ;;) $error(\"assertion\");", "", ["verilator", "icarus"]),
    "unknown_module": ("  no_such_assertion_module u_assert (.clk(clk));", "", ["verilator", "icarus"]),
}
WIDTH = "  logic [3:0] wide;\n  logic [1:0] narrow;\n  assign wide = 4'd9;\n  assign narrow = wide;\n  A_w: assert property (@(posedge clk) narrow != q);"


def design(base: Path, case: str, checker: str, in_rtl: str) -> Path:
    d = base / case
    for sub, name, text in (("rtl", "pulse.sv", PULSE % in_rtl), ("rtl", "pulse_top.sv", TOP),
                            ("verif/checkers", "pulse_checker.sv", CHECKER % checker), ("tests", "test_pulse_rtl.py", BENCH)):
        (d / sub).mkdir(parents=True, exist_ok=True)
        (d / sub / name).write_text(text)
    return d


def log_errors(d: Path, clean) -> list[str]:
    """The first lines of the simulator's own log that report a failed assertion: a test that passes prints none of them in pytest's output."""
    log = d / "build" / "pulse_359" / "sim.log"
    lines = log.read_text(errors="replace").splitlines() if log.is_file() else []
    return [clean(ln)[:300] for ln in lines if re.search(r"^(ERROR|FATAL):|Assertion failed", ln)][:2]


def main(base: Path) -> None:
    def clean(s: str) -> str:
        for old, new in ((str(base), "/work/design"), (str(ROOT), "/work/repo"), (site.getusersitepackages(), "/work/site-packages"),
                         (str(Path.home()), "/work")):
            s = s.replace(old, new)
        return re.sub(r"/tmp/[^ '\"]*\.\.\.[^ '\"]*", "/work/...", s)      # pytest's own abbreviation of a long path

    out = {}
    for case, (checker, in_rtl, sims) in CASES.items():
        d = design(base, case, checker, in_rtl)
        for sim in sims:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", str(d / "tests" / "test_pulse_rtl.py")],
                               capture_output=True, text=True, timeout=600, env={**os.environ, "SIM": sim, "PYTHONPATH": str(ROOT)})
            text = clean((r.stdout + (("\n" + r.stderr) if r.stderr.strip() else "")).strip())
            out[f"{sim}/{case}"] = {"ok": r.returncode == 0, "first_failure": first_failure(text) if r.returncode else None,
                                    "text": text[-3000:], "log_errors": log_errors(d, clean)}
            print(f"{sim}/{case}: returncode {r.returncode}", flush=True)
    d = design(base, "width", WIDTH, "")
    r = subprocess.run(["verilator", "--lint-only", "-Wall", "-Wno-DECLFILENAME", "--top-module", "pulse_top", "rtl/pulse.sv",
                        "verif/checkers/pulse_checker.sv", "rtl/pulse_top.sv"], cwd=d, capture_output=True, text=True, timeout=600)
    out["verilator-lint/width"] = {"ok": r.returncode == 0, "first_failure": None, "text": clean(r.stdout + r.stderr)[-3000:], "log_errors": []}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
