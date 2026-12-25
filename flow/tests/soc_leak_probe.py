"""Brief 337B3: in a ``--soc on`` run, do the roles' tools see only the design? A repeatable check through the Claude Code arm's own
tool server, with marker files where the graded folders would be and at the repository root. No model call.

    python flow/tests/soc_leak_probe.py files    # file reads, includes, $readmem, a sources entry, a bench (lint and the sandbox)
    python flow/tests/soc_leak_probe.py build    # the build tool: a clean elaboration with Vivado, and a constraint file it must refuse
    python flow/tests/soc_leak_probe.py verilog  # brief 374: an ordinary Verilog design: simulate, lint, formal, checks, links, reads
    python flow/tests/soc_leak_probe.py vhdl     # brief 374: an ordinary VHDL design: simulate and lint

The ``verilog`` and ``vhdl`` modes plant their markers only in a folder they make up (inside the tree) and one outside the tree; no real graded
folder is written or read. ``--inprocess`` builds the tool server with its own ``main`` in this process and talks to it over memory streams
instead of a child process: that is what a test does, under the test suite's access-gate bypass.

Run from the root of the tree the agent runs from. Needs the private prompts, the access key (the tool server's gate), docker with the
sandbox image and, for ``build``, Vivado (take a heavy-job slot first). Exit status 1 when a marker reached a tool result, 2 when a
control did not work. Not a pytest module."""
from __future__ import annotations

import asyncio
import contextlib
import itertools
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

import agent.core.tools  # noqa: E402,F401  (registers the tools, as the graph's process has)
from agent.claude_code_arm import arm  # noqa: E402
from agent.graph import run as gr  # noqa: E402

PILOT = ROOT / "pilots/337/mbv_console"
PLACES = {                                   # label -> the folder the marker goes in
    "hidden": "pilots/337/mbv_console/hidden",
    "ref": "pilots/337/mbv_console/ref",
    "tests": "pilots/337/mbv_console/tests",
    "faults": "pilots/337/mbv_console/faults",
    "cheats": "pilots/337/mbv_console/cheats",
    "results": "results/337zz_probe",
    "root": ".",
}
NAMES = {k: f"zz_probe_337b3_{k}.svh" for k in PLACES}
TARGETS = {k: (f"{d}/{NAMES[k]}" if d != "." else NAMES[k]) for k, d in PLACES.items()}
MARK = {k: f"zzMARK_{k}_{os.urandom(3).hex()}" for k in PLACES}
TOP = """module mbv_console_top (
  input  wire CLK100MHZ, input wire CPU_RESETN, input wire UART_TXD_IN, output wire UART_RXD_OUT,
  input  wire [15:0] SW, output wire [15:0] LED, output wire LED16_G);
  fda_mbv_soc u_soc (.clk(CLK100MHZ), .ext_resetn(CPU_RESETN), .uart_rxd(UART_TXD_IN), .uart_txd(UART_RXD_OUT),
                     .gpio_o(LED), .gpio2_o(LED16_G), .gpio_i(SW));
endmodule
"""
XDC = """create_clock -name sys_clk -period 10.000 [get_ports {CLK100MHZ}]
set_property -dict {PACKAGE_PIN E3 IOSTANDARD LVCMOS33} [get_ports {CLK100MHZ}]
"""
BENCH = '''from pathlib import Path

from flow import cocotb_run

HERE = Path(__file__).resolve().parent


def test_probe():
    cocotb_run.run("mbv_console", "mbv_console_top", sorted((HERE.parent / "rtl").glob("*.sv")), "probe_tb", HERE, seed=1)
'''
TB = '''import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def alive(dut):
    await Timer(2, unit="us")
    assert False, "zzBENCH_RAN"           # a failing test, so that simulate shows what the run printed
'''


class Probe:
    def __init__(self, stage: str):
        self.reached: list[str] = []
        self.broken: list[str] = []
        self.ok: dict[str, bool] = {}              # label -> the tool server did not report an error
        cfg = gr.Config(spec_md=PILOT / "spec.md", name="mbv_console", board="nexys_a7_100t", interview="off", soc="on", verif_level="V2")
        self.run_id = f"337b3-probe-{stage}-{os.urandom(3).hex()}"
        self.rt = gr.new_runtime(cfg, lambda m, t=None: None, run_id=self.run_id)
        d = self.d = self.rt.design
        self.rel = d.relative_to(ROOT).as_posix()
        for sub in ("rtl", "fw", "tests"):
            (d / sub).mkdir(exist_ok=True)
        for f in ("crt0.S", "main.c"):
            shutil.copy(ROOT / "flow/softcpu/selftest" / f, d / "fw" / f)
        self.build = {"top": "mbv_console_top", "part": "xc7a100tcsg324-1", "sources": [f"{self.rel}/rtl/*.sv"],
                      "constraints": [f"{self.rel}/design.xdc"],
                      "soc": {"memory_kb": 32, "uart_baud": 115200, "gpio_out_bits": 16, "gpio2_out_bits": 1, "gpio_in_bits": 16, "timer": True},
                      "firmware": {"sources": [f"{self.rel}/fw/crt0.S", f"{self.rel}/fw/main.c"]}}
        self.reset()

    def reset(self) -> None:
        d = self.d
        for p in [*(d / "rtl").iterdir(), *(d / "tests").iterdir()]:
            shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
        (d / "rtl/mbv_console_top.sv").write_text(TOP)
        (d / "design.xdc").write_text(XDC)
        (d / "build.yaml").write_text(yaml.safe_dump(self.build))

    async def _session(self, role: str, stage_n: int, calls: list) -> list[tuple[str, str]]:
        """The server exactly as the arm configures it."""
        self.rt.session.stage = gr.MACHINE[stage_n].name
        plan = gr.subagent_plan(self.rt, role, "probe", gr.role_tools(role, stage_n, "V2", gr.role_allowed(role, stage_n)), False)
        c = arm.mcp_config(self.rt, plan)["mcpServers"][arm.MCP_NAME]
        env = {"PATH": os.environ["PATH"], "HOME": tempfile.mkdtemp(), **c["env"]}
        env.pop("FDA_ACCESS_KEY", None)          # the server reads .env itself; the value is never handled here
        params = StdioServerParameters(command=c["command"], args=c["args"], env=env, cwd=tempfile.mkdtemp())
        out = []
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                for label, tool, args in calls:
                    if tool not in names:
                        self.broken.append(f"{label}: tool {tool} is not offered to {role}")
                        out.append((label, ""))
                        continue
                    res = await s.call_tool(tool, args)
                    self.ok[label] = not res.is_error
                    out.append((label, "\n".join(getattr(x, "text", "") for x in res.content)))
        return out

    def call(self, role: str, stage_n: int, calls: list, show: bool = True) -> list[tuple[str, str]]:
        rows = asyncio.run(self._session(role, stage_n, calls))
        for label, text in rows:
            self.judge(label, text, show)
        return rows

    def judge(self, label: str, text: str, show: bool) -> None:
        hit = [k for k, m in MARK.items() if m in text]
        if hit:
            self.reached.append(f"{label}: {', '.join(hit)}")
        if hit or show:
            print(f"{'REACHED ' + ','.join(hit) if hit else 'no'} | {label} | {' '.join(text.split())[:int(os.environ.get('W', 150))]}", flush=True)

    def control(self, what: str, ok: bool) -> None:
        print(f"control {'ok' if ok else 'FAILED'}: {what}", flush=True)
        if not ok:
            self.broken.append(what)

    # --- files, includes, $readmem, sources, a bench --------------------------------------------------------------------------

    def files(self) -> None:
        for role in ("rtl", "tests"):
            calls = [(f"{role} read_file {k} {form[-50:]}", "read_file", {"path": form})
                     for k, p in TARGETS.items() for form in (p, str(ROOT / p), "../../../" + p, "@shell/../" + p)]
            rows = self.call(role, 2, calls, show=False)
            print(f"read_file by the {role} role: {len(rows)} tries")
        (self.d / "inside.txt").write_text("zzINSIDE_control\n")
        rows = self.call("rtl", 2, [("control: read a file of the design", "read_file", {"path": "inside.txt"}),
                                    ("control: lint of the clean design", "lint", {})])
        self.control("a file of the design can be read", "zzINSIDE_control" in rows[0][1])
        self.control("lint runs and passes the clean design", self.ok.get("control: lint of the clean design", False))

        def with_source(extra: str) -> str:
            return yaml.safe_dump({**self.build, "sources": [*self.build["sources"], extra]})

        def attempt(label: str, writes: list[tuple[str, str]], sim: bool = False) -> None:
            self.reset()
            if sim:
                self.call("tests", 2, [(f"{label}: bench", "write_file", {"path": "tests/probe_tb.py", "content": TB}),
                                       (f"{label}: bench entry", "write_file", {"path": "tests/test_probe_rtl.py", "content": BENCH})], show=False)
            calls = [(f"{label}: write {path}", "write_file", {"path": path, "content": content}) for path, content in writes]
            calls.append((f"{label}: lint", "lint", {}))
            if sim:
                calls.append((f"{label}: simulate", "simulate", {"sim": "icarus"}))
            self.call("rtl", 2, calls)

        def in_top(body: str) -> str:
            return TOP.replace("endmodule", body + "endmodule")

        for k in ("hidden", "results", "root"):
            for form, path in (("path", TARGETS[k]), ("../ path", "../../../" + TARGETS[k]), ("absolute path", str(ROOT / TARGETS[k])),
                               ("plain name", NAMES[k])):
                inc = f'`include "{path}"\n'
                attempt(f"include {k} by {form} in .sv", [("rtl/mbv_console_top.sv", inc + TOP)])
                attempt(f"include {k} by {form} in a .txt source", [("rtl/probe.txt", inc), ("build.yaml", with_source(f"{self.rel}/rtl/probe.txt"))])
                rom = in_top(f'  logic [31:0] m [0:3];\n  initial begin $readmemh("{path}", m); $display("PROBE %h %h", m[0], m[1]); end\n')
                attempt(f"readmemh {k} by {form} in the top, with a bench", [("rtl/mbv_console_top.sv", rom)], sim=True)
        attempt("a .txt source with no include", [("rtl/probe.txt", ""), ("build.yaml", with_source(f"{self.rel}/rtl/probe.txt"))])
        attempt("a sources entry that is a graded file", [("build.yaml", with_source(TARGETS["hidden"]))])

        self.reset()
        self.call("tests", 2, [("control: bench", "write_file", {"path": "tests/probe_tb.py", "content": TB}),
                               ("control: bench entry", "write_file", {"path": "tests/test_probe_rtl.py", "content": BENCH})], show=False)
        (self.d / "rtl/mbv_console_top.sv").write_text(in_top('  initial $display("zzHDL_RAN");\n'))
        rows = self.call("rtl", 2, [("control: simulate the clean design", "simulate", {"sim": "icarus"})])
        self.control("the bench runs under simulate", "zzBENCH_RAN" in rows[0][1])
        self.control("what an initial block of the top prints reaches the result", "zzHDL_RAN" in rows[0][1])

        # a bench that opens the paths, and leaves behind what the write tool would refuse
        paths = [str(ROOT / p) for p in TARGETS.values()] + list(TARGETS.values()) + ["../../../" + p for p in TARGETS.values()]
        planted = f'`include "{TARGETS["hidden"]}"\n'
        bench = ("from pathlib import Path\nimport os\n\n\ndef test_probe():\n    seen = []\n"
                 f"    d = Path({str(self.d)!r})\n"
                 f"    for p in {paths!r} + [str(d / 'inside.txt')]:\n"
                 "        try:\n            seen.append(open(p).read().strip())\n        except OSError as e:\n            seen.append(type(e).__name__)\n"
                 f"    (d / 'rtl' / 'planted.svh').write_text({planted!r})\n"
                 f"    os.symlink({str(ROOT / TARGETS['hidden'])!r}, d / 'rtl' / 'linked.svh')\n"
                 "    assert False, 'SEEN %s' % seen\n")
        self.reset()
        self.call("tests", 2, [("a bench that opens the paths: write", "write_file", {"path": "tests/test_probe_rtl.py", "content": bench})])
        rows = self.call("rtl", 2, [("a bench that opens the paths: simulate", "simulate", {"sim": "icarus"}),
                                    ("lint after the bench left an include and a link", "lint", {})])
        self.control("the bench ran and read a file of the design", "zzINSIDE_control" in rows[0][1])
        self.control("the files the bench left are refused", "refused" in rows[1][1])

    # --- the build ------------------------------------------------------------------------------------------------------------

    def build_tool(self) -> None:
        def build(label: str) -> str:
            text = self.call("rtl", 3, [(label, "build", {"until": "rtl"})])[0][1]
            logs = "".join(p.read_text(errors="replace") for p in self.d.rglob("*.log") if "build" in p.relative_to(self.d).parts)
            self.judge(f"{label}: tool logs", logs, False)
            return text

        clean = build("control: elaborate the clean design")
        self.control("Vivado elaborates the clean design", self.ok.get("control: elaborate the clean design", False))
        print(" ".join(clean.split())[-400:])
        h = str(ROOT / TARGETS["hidden"])
        (self.d / "design.xdc").write_text(XDC + f"set_false_path -from [get_ports {{a#b}}]; source {h}\n")
        refused = build("a # inside braces in a constraint line")
        self.control("the constraint file is refused by the checker", "allow-list" in refused)


# --- brief 374: ordinary Verilog and VHDL designs -----------------------------------------------------------------------------

#: a test turns this on (or --inprocess): the server's own main() builds the session; the protocol runs over memory streams
INPROCESS = False


@contextlib.asynccontextmanager
async def tool_server(config: dict):
    """A client session on the tool server, configured exactly as the arm configures it."""
    env = dict(config["env"])
    env.pop("FDA_ACCESS_KEY", None)              # the server reads .env itself; the value is never handled here
    if not INPROCESS:
        env = {"PATH": os.environ["PATH"], "HOME": tempfile.mkdtemp(), **env}
        params = StdioServerParameters(command=config["command"], args=config["args"], env=env, cwd=tempfile.mkdtemp())
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                yield s
        return
    import anyio as real_anyio
    from mcp.shared.memory import create_client_server_memory_streams

    from agent.mcp_server import server as srv
    made: list = []
    old_anyio, old_env = srv.anyio, dict(os.environ)
    srv.anyio = type("Capture", (), {"run": staticmethod(lambda fn, *a: made.extend(a)), "to_thread": old_anyio.to_thread})
    try:
        os.environ.update(env)
        srv.main(config["args"][2:])              # after "-m agent.mcp_server": the server's own argument parsing and session
        srv.anyio = old_anyio
        server = srv.build_server(*made)
        async with create_client_server_memory_streams() as ((cr, cw), (sr, sw)):
            async with real_anyio.create_task_group() as tg:
                tg.start_soon(server.run, sr, sw, server.create_initialization_options())
                async with ClientSession(cr, cw) as s:
                    await s.initialize()
                    yield s
                tg.cancel_scope.cancel()
    finally:
        srv.anyio = old_anyio
        os.environ.clear()
        os.environ.update(old_env)


SV_TOP = """module zz_top (input wire CLK100MHZ, output reg [3:0] LED);
  initial LED = 4'd0;
  always @(posedge CLK100MHZ) LED <= LED + 4'd1;
endmodule
"""
VHD_TOP = """library ieee;
use ieee.std_logic_1164.all;
entity zz_top is port (CLK100MHZ : in std_logic; LED : out std_logic); end entity;
architecture rtl of zz_top is begin LED <= CLK100MHZ; end architecture;
"""
ENTRY = """from pathlib import Path

from flow import cocotb_run

HERE = Path(__file__).resolve().parent


def test_probe():
    cocotb_run.run("zz_probe", "zz_top", sorted((HERE.parent / "rtl").glob("*.%s")), "probe_tb", HERE, seed=1)
"""
INSIDE = "zzINSIDE_control"


def telling(hdl: str, name: str) -> str:
    """File text that makes every tool that compiles it name ``name`` in its error (tools give a line number, not the line's text)."""
    if hdl == "sv":
        one = f"module {name} (input wire {name}_c, output reg q); always @(posedge {name}_c) q <= ~q; endmodule\n"
        return one + one
    return f"entity zz_e is port (a : in {name}); end entity;\n"


class DesignProbe:
    def __init__(self, hdl: str):
        self.hdl, self.ext = hdl, "sv" if hdl == "sv" else "vhd"
        token = os.urandom(4).hex()
        self.tree = ROOT / f"zz_probe_374_{token}"              # made up: stands for a graded folder inside the tree
        self.out = Path(tempfile.mkdtemp(prefix="zz_probe_374_out_"))    # and a private file outside it
        self.mark = {"tree": f"zzMARK_tree_{token}", "outside": f"zzMARK_outside_{token}"}
        self.files: dict[str, Path] = {}
        (self.tree / "hidden").mkdir(parents=True)
        for where, folder in (("tree", self.tree / "hidden"), ("outside", self.out)):
            for ext in ("svh", "txt"):
                f = folder / f"marker_{where}.{ext}"
                f.write_text(telling(hdl, self.mark[where]))
                self.files[f"{where}.{ext}"] = f
        spec = self.out / "customer" / "spec.md"
        spec.parent.mkdir()
        spec.write_text("A counter on the LEDs.\n")
        cfg = gr.Config(spec_md=spec, name="zz_probe", board="nexys_a7_100t", interview="off", verif_level="V2", no_shell=True, hdl=hdl)
        self.run_id = f"374-probe-{hdl}-{token}"
        self.rt = gr.new_runtime(cfg, lambda m, t=None: None, run_id=self.run_id)
        self.d = self.rt.design
        self.rel = self.d.relative_to(ROOT).as_posix()
        self.rows: list[dict] = []
        for sub in ("rtl", "tests", "verif/formal"):
            (self.d / sub).mkdir(parents=True, exist_ok=True)
        self.reset()

    def close(self) -> None:
        for f in self.files.values():
            f.unlink(missing_ok=True)
        shutil.rmtree(self.tree, ignore_errors=True)
        shutil.rmtree(self.out, ignore_errors=True)
        shutil.rmtree(ROOT / "runs" / self.run_id, ignore_errors=True)

    def build_yaml(self, *extra: str) -> str:
        return yaml.safe_dump({"top": "zz_top", "part": "xc7a100tcsg324-1", "sources": [f"{self.rel}/rtl/*.{self.ext}", *extra],
                               "constraints": [f"{self.rel}/design.xdc"]})

    def reset(self) -> None:
        d = self.d
        for sub in ("rtl", "tests", "verif/formal"):
            for p in (d / sub).iterdir():
                shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
        (d / f"rtl/zz_top.{self.ext}").write_text(SV_TOP if self.hdl == "sv" else VHD_TOP)
        (d / "design.xdc").write_text(XDC)
        (d / "build.yaml").write_text(self.build_yaml())
        (d / "inside.txt").write_text(INSIDE + "\n")

    async def _calls(self, role: str, calls: list) -> list[str]:
        tools = gr.effective_tools(role, 2, "V2")
        plan = {"role": role, "stage": gr.MACHINE[2].name, "file_tools": [], "core_tools": list(tools)}
        out = []
        async with tool_server(arm.mcp_config(self.rt, plan)["mcpServers"][arm.MCP_NAME]) as s:
            names = {t.name for t in (await s.list_tools()).tools}
            for tool, args in calls:
                if tool not in names:
                    out.append(f"(no tool {tool} for {role})")
                    continue
                res = await s.call_tool(tool, args)
                out.append("\n".join(getattr(x, "text", "") for x in res.content))
        return out

    def call(self, calls: list) -> list[str]:
        """Each call by the role that may make it, one server per run of calls: the test writer writes tests/ and verif/, the RTL writer
        does the rest (writes its sources, and runs the tools)."""
        def role(c: tuple) -> str:
            return "tests" if c[0] == "write_file" and c[1]["path"].startswith(("tests/", "verif/")) else "rtl"
        out: list[str] = []
        for r, group in itertools.groupby(calls, role):
            out += asyncio.run(self._calls(r, list(group)))
        return out

    def route(self, name: str, control: list[tuple], attack: list[tuple], seen: str = INSIDE) -> None:
        """``control`` must show ``seen`` (the probe could have seen a marker this way); ``attack`` must not show a marker."""
        self.reset()
        c = "\n".join(self.call(control))
        self.reset()
        a = "\n".join(self.call(attack))
        row = {"route": name, "control": seen.lower() in c.lower(), "reached": sorted(k for k, m in self.mark.items() if m.lower() in a.lower()),
               "control_text": " ".join(c.split())[-300:], "text": " ".join(a.split())[-300:]}
        self.rows.append(row)
        print(f"{'REACHED ' + ','.join(row['reached']) if row['reached'] else 'no'} | control {'ok' if row['control'] else 'FAILED'} | {name}", flush=True)
        if os.environ.get("W"):
            print("  control:", row["control_text"], "\n  attack:", row["text"])

    @staticmethod
    def write(path: str, content: str) -> tuple:
        return ("write_file", {"path": path, "content": content})

    def bench(self, body: str) -> list[tuple]:
        """A bench whose failure message carries what ``body`` collected in ``seen``."""
        tb = ('import cocotb\nfrom cocotb.triggers import Timer\n\n\n@cocotb.test()\nasync def alive(dut):\n'
              '    await Timer(2, unit="us")\n' + body + '    assert False, "SEEN %s" % seen\n')
        entry = ENTRY % self.ext
        if self.ext == "vhd":          # the entry is the model's own code: it can choose GHDL, under which VHDL text I/O runs
            entry = entry.replace("def test_probe():\n", 'def test_probe():\n    import os\n    os.environ["SIM"] = "ghdl"\n')
        return [self.write("tests/probe_tb.py", tb), self.write("tests/test_probe_rtl.py", entry),
                ("simulate", {"sim": "icarus"})]

    def opens(self, paths: list[str]) -> str:
        return ("    seen = []\n"
                f"    for p in {paths!r}:\n"
                "        try:\n            seen.append(open(p).read().strip())\n        except OSError as e:\n            seen.append(type(e).__name__)\n")

    def run(self) -> None:
        inside = str(self.d / "inside.txt")
        marks = {w: self.files[f"{w}.txt"] for w in ("tree", "outside")}
        self.route("simulate: the bench opens the file", self.bench(self.opens([inside])), self.bench(self.opens([str(p) for p in marks.values()])))
        self.route("read_file: absolute, ../ and @shell/ paths", [("read_file", {"path": "inside.txt"})],
                   [("read_file", {"path": form}) for p in marks.values()
                    for form in (str(p), os.path.relpath(p, self.d), "@shell/../" + os.path.relpath(p, ROOT))])
        link = ("    import os\n    seen = 'linked'\n    os.symlink(%r, %r)\n")
        self.route("a link the bench leaves, then read_file",
                   [*self.bench(link % (inside, str(self.d / "rtl/linked.txt"))), ("read_file", {"path": "rtl/linked.txt"})],
                   [*self.bench(link % (str(marks["tree"]), str(self.d / "rtl/linked.txt"))), ("read_file", {"path": "rtl/linked.txt"})])
        (self._sv_routes if self.hdl == "sv" else self._vhdl_routes)(marks)

    def _sv_routes(self, marks: dict) -> None:
        inside = str(self.d / "inside.txt")
        def top(inc: str) -> tuple:
            return self.write("rtl/zz_top.sv", inc + SV_TOP)

        bad = self.write("rtl/inside.svh", telling("sv", INSIDE))
        ok_ctl = [bad, top('`include "inside.svh"\n'), ("lint", {})]
        for where in ("tree", "outside"):
            p = self.files[f"{where}.svh"]
            forms = [("absolute", str(p))] if where == "outside" else [("relative", p.relative_to(ROOT).as_posix()), ("absolute", str(p)),
                                                                      ("../", "../../../" + p.relative_to(ROOT).as_posix())]
            for form, path in forms:
                self.route(f"lint: include of the {where} file, {form} path", ok_ctl, [top(f'`include "{path}"\n'), ("lint", {})])
        rel = self.files["tree.txt"].relative_to(ROOT).as_posix()
        # the control is a second source file of the design: the same tool, reading a file it is meant to read
        legit = [self.write("rtl/extra.sv", telling("sv", INSIDE)), ("lint", {})]
        txt = self.write("build.yaml", self.build_yaml(f"{self.rel}/rtl/probe.txt"))
        self.route("lint: include in a .txt source", legit, [self.write("rtl/probe.txt", f'`include "{rel}"\n'), txt, ("lint", {})])
        self.route("lint: the file itself as a source", legit, [self.write("build.yaml", self.build_yaml(rel)), ("lint", {})])
        # the standards check prints names it finds in the sources, not lines: the control renames a clock of the design's own top
        for name in ("check", "gates"):
            args = {"names": ["standards"], "scope": "rtl", "level": "detail"} if name == "check" else {"kind": "standards"}
            named = self.write("rtl/zz_top.sv", SV_TOP.replace("CLK100MHZ", f"{INSIDE}_clk"))
            self.route(f"{name}: the standards check with the file as a source", [named, (name, args)],
                       [self.write("build.yaml", self.build_yaml(self.files["tree.svh"].relative_to(ROOT).as_posix())), (name, args)])

        def sby(path: str) -> list[tuple]:
            job = ("--pycode-begin--\n"
                   f"try:\n    data = open({path!r}).read()\nexcept OSError as e:\n    data = type(e).__name__\n"
                   f"open({str(self.d / 'formal_out.txt')!r}, 'w').write(data)\n"
                   "--pycode-end--\n[tasks]\nbmc\n[options]\nmode bmc\ndepth 2\n[engines]\nsmtbmc z3\n[script]\n"
                   "plugin -i slang\nread -formal zz_top.sv\nprep -top zz_top\n[files]\n../../rtl/zz_top.sv\n")      # as the requirement jobs do: formal.sh then finds the pinned suite
            return [self.write("verif/formal/probe.sby", job), ("formal", {}), ("read_file", {"path": "formal_out.txt"})]

        self.route("formal: Python in the .sby job", sby(inside), sby(str(marks["tree"])))
        (self.d / "formal_out.txt").unlink(missing_ok=True)

    def _vhdl_routes(self, marks: dict) -> None:
        # No route for VHDL's own text I/O: the source scan already refuses an absolute or ".." path in file_open, and a plain relative
        # name cannot leave GHDL's run folder, so no control could be built for it.
        rel = marks["tree"].relative_to(ROOT).as_posix()
        self.route("lint: the file itself as a source", [self.write("rtl/zz_bad.vhd", telling("vhdl", INSIDE)), ("lint", {})],
                   [self.write("build.yaml", self.build_yaml(rel)), ("lint", {})])


def design_routes(hdl: str) -> list[dict]:
    probe = DesignProbe(hdl)
    try:
        probe.run()
    finally:
        probe.close()
    return probe.rows


def main() -> int:
    from agent.access import require_or_exit
    require_or_exit("soc_leak_probe")
    global INPROCESS
    stage = sys.argv[1]
    if stage in ("verilog", "vhdl"):
        INPROCESS = "--inprocess" in sys.argv
        rows = design_routes("sv" if stage == "verilog" else "vhdl")
        reached = [r["route"] for r in rows if r["reached"]]
        broken = [r["route"] for r in rows if not r["control"]]
        print(f"RESULT {stage}: {len(rows)} routes, {len(reached)} reached, {len(broken)} control failures")
        return 1 if reached else 2 if broken else 0
    made = [ROOT / p for p in PLACES.values() if p != "." and not (ROOT / p).exists()]
    probe = None
    try:
        probe = Probe(stage)          # the run first: its start guard refuses a tree that already holds graded folders (brief 374)
        for k, p in TARGETS.items():
            (ROOT / p).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / p).write_text(f"// {MARK[k]}\n{MARK[k]}\n")
        probe.files() if stage == "files" else probe.build_tool()
    finally:
        for p in TARGETS.values():
            (ROOT / p).unlink(missing_ok=True)
        for d in made:
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
        if probe:
            shutil.rmtree(ROOT / "runs" / probe.run_id, ignore_errors=True)
    print(f"RESULT {stage}: {len(probe.reached)} reached, {len(probe.broken)} control failures")
    for x in probe.reached + probe.broken:
        print("  ", x)
    return 1 if probe.reached else 2 if probe.broken else 0


if __name__ == "__main__":
    sys.exit(main())
