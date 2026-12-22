#!/usr/bin/env python3
"""One-command bring-up on the attached board: discover, program, test over UART, capture with the ILA.

A board Quartus builds (``uart_no_ila``, the DE10-Lite) has its own steps, in flow/quartus/bringup.py; nothing of Vivado's is started.
The transport comes from the board file's ``host_access`` (flow/host_transport.py): ``uart`` (below) or, for a board with no PL
UART (the KR260), ``jtag_bus`` (brief 209a): power_ok, discover, program_base, ``bus_checks`` (the design's ``hw_checks.py`` ``run(bus)``
over the JTAG register bus, with the ID, USR_ACCESS build stamp and scratch checks of the common map) and still_alive; no ILA step
(a JTAG-bus design has no ``probes.yaml`` ILA build). Needs ``--cable-serial`` (never "the first target").

    python3 flow/bringup.py designs/t1_dimmer_counter [--board nexys_a7_100t] [--keep-captures]

Steps (each recorded with pass/fail and its time; the first failure stops the run):
  1. power_ok      both bitstreams pass the power gate for the board's power source (flow/hw.py)
  2. discover      flow/hw_discover.py: exactly one JTAG target, an xc7a100t, and its UART
  3. program_base  flow/program.py <design> base (SRAM only, by cable serial)
  4. uart_tests    pytest -m hw on designs/<name>/tests/test_*_hw.py with the build stamp
  5. program_ila   flow/program.py <design> ila (bitstream + .ltx)
  6. ila_captures  flow/ila_capture.tcl in Vivado, driven in step over the UART by
                   designs/<name>/hw_checks.py; each capture exported to CSV + VCD and checked
  4b. lab_instruments  brief 221: the design's lab_steps.yaml (instrument readings; passes when there is none)
  7. still_alive   the design still answers with the same identity and a scratch value
                   written before the captures (a reset or brown-out would clear it)
Writes results/f0b/<design>_bringup.json (this run) and results/f0b/runs/<design>_<time>.json;
logs and captures go to build/hw/<time>/ (with --keep-captures the CSV/VCD files and the pytest
log are copied to results/f0b/captures/). The cable serial appears only as its last 4
characters, and no /dev path is written to results/. Exit 0 only if every step passed.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import json
import platform
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import hw, hw_discover, ila, program  # noqa: E402
from flow import host_transport  # noqa: E402
from shell.host import protocol as p  # noqa: E402
from shell.host.fpga_shell import FpgaShell  # noqa: E402

RESULTS = hw.ROOT / "results" / "f0b"
SENTINEL = 0x5EED_F0B0


def _load_checks(design: Path) -> Any:
    """The design's hw_checks.py by file path: an agent run's design lives under runs/<id>/, not under designs/
    (the reference designs import it as designs.<name>.hw_checks, which a path load also allows)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"hw_checks_{design.name}", design / "hw_checks.py")
    if spec is None or spec.loader is None:
        raise StepFailed(f"cannot load {design / 'hw_checks.py'}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def pytest_env(design: Path) -> dict[str, str]:
    """The environment for the UART-test pytest: the repo root (the root conftest.py with --hw-port/--hw-stamp, and
    ``shell``/``flow``) and the design directory (an agent design's tests import its blind ``model`` module and
    ``hw_checks`` by bare name; it lives under runs/<id>/, not on sys.path), as flow/cocotb_run.py does."""
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(hw.ROOT), str(design)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    return env


class StepFailed(Exception):
    pass


class Run:
    def __init__(self, design: Path, board: str | None, keep: bool, results: Path = RESULTS, cable_serial: str | None = None,
                 bus_factory: Callable[[str], Any] | None = None, lab_runner: Callable[[Path], dict[str, Any] | None] | None = None) -> None:
        self.transport = host_transport.board_transport(board)
        self.cable_serial = cable_serial
        self.bus_factory = bus_factory or host_transport.VivadoBus      # the tests pass a mock
        self.lab_runner = lab_runner                                    # brief 221: the tests pass mock instruments; None = the owner's real run
        self.results = results
        self.design = design
        self.name = design.name
        self.board_name = board
        self.keep = keep
        self.stamp_time = time.strftime("%Y%m%d_%H%M%S")
        self.log_dir = hw.ROOT / "build" / "hw" / self.stamp_time
        self.log_dir.mkdir(parents=True, exist_ok=True)
        commit, dirty = hw.git_commit()
        self.res: dict[str, Any] = {
            "design": str(design.relative_to(hw.ROOT) if design.is_relative_to(hw.ROOT) else design.name), "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "git_commit": commit, "git_dirty": dirty, "steps": {}, "pass": False}
        self.secrets: list[str] = []

    # --- bookkeeping ------------------------------------------------------------------
    def step(self, name: str, fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        print(f"bringup: {name} ...", flush=True)
        t0 = time.monotonic()
        try:
            r = fn()
        except Exception as e:  # noqa: BLE001 - any failure is recorded as this step's
            r = {"pass": False, "why": self.scrub(f"{type(e).__name__}: {e}")}
        r["seconds"] = round(time.monotonic() - t0, 1)
        self.res["steps"][name] = r
        print(f"bringup: {name}: {'PASS' if r.get('pass') else 'FAIL'} ({r['seconds']} s)"
              + ("" if r.get("pass") else f": {r.get('why', r.get('errors', ''))}"), flush=True)
        if not r.get("pass"):
            raise StepFailed(name)
        return r

    def scrub(self, text: str) -> str:
        for s in self.secrets:
            if s:
                text = text.replace(s, hw.redact(s) or "")
        return re.sub(r"/dev/\S+", "<uart>", text)

    # --- steps --------------------------------------------------------------------------
    def power(self) -> dict[str, Any]:
        r = {v: hw.power_ok(self.design / "build" / v, self.board_name) for v in ("base", "ila")}
        return {"pass": all(x["pass"] for x in r.values()), **r}

    def discover(self) -> dict[str, Any]:
        r = hw_discover.discover(self.board_name or "nexys_a7_100t", self.log_dir / "discover")
        self.board = hw.load_board(self.board_name or "nexys_a7_100t")
        self.secrets = [self.board["cable_serial"], hw_discover.usb_serial(self.board["cable_serial"])]
        self.res["cable_serial"] = hw.redact(self.board["cable_serial"])
        self.res["vivado_version"] = r.get("vivado_version")
        return r

    def program(self, variant: str) -> dict[str, Any]:
        gate = hw.power_ok(self.design / "build" / variant, self.board["name"])   # again, right before programming
        if not gate["pass"]:
            return {"pass": False, "power_ok": gate, "why": gate["why"]}
        r = program.program(self.design, variant, self.board["name"], self.log_dir / f"program_{variant}")
        if variant == "base":
            self.res["build_stamp"] = r["build_stamp"]
        if r.get("pass"):
            # the shell's BUILD_STAMP against the manifest (JTAG USR_ACCESS was checked in program()); a mismatch
            # stops the run here
            with FpgaShell.open(self.board["uart"]) as sh:
                r["build_id_uart"] = program.check_shell_build_id(sh.identify(), r.get("manifest_stamp"), r.get("build_id"))
        return r

    def uart_tests(self) -> dict[str, Any]:
        tests = sorted((self.design / "tests").glob("test_*_hw.py"))
        if not tests:
            raise StepFailed(f"no tests/test_*_hw.py in {self.design}")
        junit = self.log_dir / "uart_tests.xml"
        cmd = [sys.executable, "-m", "pytest", "-q", "-m", "hw", "-p", "no:cacheprovider",
               "--hw-port", self.board["uart"], "--hw-stamp", self.res["build_stamp"],
               f"--junitxml={junit}", *map(str, tests)]
        r = subprocess.run(cmd, cwd=hw.ROOT, env=pytest_env(self.design), capture_output=True, text=True, timeout=900)
        (self.log_dir / "uart_tests.txt").write_text(self.scrub(r.stdout + r.stderr))
        xml = junit.read_text() if junit.is_file() else ""
        junit.write_text(self.scrub(xml))
        m = re.search(r'tests="(\d+)"', xml)
        f = re.search(r'failures="(\d+)"', xml)
        e = re.search(r'errors="(\d+)"', xml)
        s = re.search(r'skipped="(\d+)"', xml)
        counts = {k: int(v.group(1)) if v else None for k, v in
                  (("tests", m), ("failures", f), ("errors", e), ("skipped", s))}
        names = re.findall(r'<testcase [^>]*name="([^"]+)"[^>]*time="([0-9.]+)"', xml)
        ok = r.returncode == 0 and counts["tests"] and not counts["failures"] and not counts["errors"] \
            and not counts["skipped"]
        out = {"pass": bool(ok), **counts, "cases": {n: float(t) for n, t in names},
               "files": [str(t.relative_to(hw.ROOT) if t.is_relative_to(hw.ROOT) else t.name) for t in tests]}
        if not ok:
            both = (r.stdout + "\n" + r.stderr).splitlines()
            why = "\n".join(l for l in both if "Error" in l or "assert" in l)[-1500:]
            out["why"] = self.scrub(why or "\n".join(both)[-600:] or f"pytest exit {r.returncode}, no output")   # never an empty reason
        return out

    def ila_captures(self) -> dict[str, Any]:
        checks = _load_checks(self.design)
        build = self.design / "build" / "ila"
        top = json.loads((build / "prepare.json").read_text())["top"]
        ltx = build / f"{top}.ltx"
        names = {n: (port, off, w) for n, port, off, w in ila.read_probe_slices(build / "probe_map.txt")}
        cap_dir = self.log_dir / "ila"
        cap_dir.mkdir(parents=True, exist_ok=True)
        plan = ["set fda_depth 1024", "set fda_captures {}"]
        for c in checks.CAPTURES:
            comps = " ".join(f"[list {names[k][0]} {int(v)} {names[k][1]} {names[k][2]}]" for k, v in c.compares.items())
            plan.append(f"lappend fda_captures [list {c.name} {c.condition} {c.position} [list {comps}]]")
        (cap_dir / "plan.tcl").write_text("\n".join(plan) + "\n")

        hw.preflight()
        log = open(cap_dir / "ila_capture.stdout.txt", "w")
        proc = subprocess.Popen(hw.vivado_cmd(hw.ROOT / "flow" / "ila_capture.tcl",
                                              [self.board["cable_serial"], str(ltx), str(cap_dir),
                                               str(cap_dir / "plan.tcl")],
                                              cap_dir / "ila_capture.log"),
                                cwd=cap_dir, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        results: dict[str, Any] = {}

        def wait_for(path: Path, timeout: float) -> bool:
            t0 = time.monotonic()
            while not path.exists():
                if proc.poll() is not None or time.monotonic() - t0 > timeout:
                    return False
                time.sleep(0.1)
            return True

        try:
            with FpgaShell.open(self.board["uart"]) as sh:
                sh.write(p.REG_SCRATCH, SENTINEL)
                for c in checks.CAPTURES:
                    c.setup(sh)
                    (cap_dir / f"{c.name}.go").write_text("go\n")
                    if not wait_for(cap_dir / f"{c.name}.armed", 300):
                        errs = [l.strip() for l in (cap_dir / "ila_capture.stdout.txt").read_text(errors="replace")
                                .splitlines() if l.startswith("ERROR:")][:3] if (cap_dir / "ila_capture.stdout.txt").exists() else []
                        raise StepFailed(f"{c.name}: the ILA was never armed (see ila_capture.stdout.txt)"
                                         + ("; Vivado: " + " | ".join(errs) if errs else ""))
                    time.sleep(0.2)
                    c.stimulus(sh)
                    t0 = time.monotonic()
                    while not (cap_dir / f"{c.name}.done").exists():
                        if (cap_dir / f"{c.name}.timeout").exists() or proc.poll() is not None \
                                or time.monotonic() - t0 > 180:
                            raise StepFailed(f"{c.name}: no capture (trigger never fired or Vivado stopped)")
                        time.sleep(0.1)
                    samples = ila.load_capture(cap_dir / f"{c.name}.csv", build / "probe_map.txt",
                                               cap_dir / "hw_probes.txt")
                    r = c.check(samples)
                    r["trigger"] = {"condition": c.condition, "position": c.position, "compares": c.compares}
                    results[c.name] = r
                checks.restore(sh)
            rc = proc.wait(timeout=300)
        finally:
            if proc.poll() is None:
                # the vivado wrapper runs the real binary as a child: stop the whole group
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            log.close()
        text = (cap_dir / "ila_capture.stdout.txt").read_text(errors="replace")
        (cap_dir / "ila_capture.stdout.txt").write_text(self.scrub(text))
        if rc != 0 or "FDA-CAPTURE-DONE" not in text:
            raise StepFailed(f"ila_capture.tcl exit {rc}")
        if self.keep:
            dest = self.results / "captures"
            dest.mkdir(parents=True, exist_ok=True)
            for c in checks.CAPTURES:
                for ext in ("csv", "vcd"):
                    shutil.copy(cap_dir / f"{c.name}.{ext}", dest / f"{self.name}_{c.name}.{ext}")
            shutil.copy(cap_dir / "hw_probes.txt", dest / f"{self.name}_hw_probes.txt")
            shutil.copy(build / "probe_map.txt", dest / f"{self.name}_probe_map.txt")
            shutil.copy(cap_dir / "plan.tcl", dest / f"{self.name}_plan.tcl")
        return {"pass": all(r["pass"] for r in results.values()), "captures": results,
                "rule": (checks.__doc__ or "").split("Comparison rules", 1)[-1].split("USB power")[0].strip()}

    def still_alive(self) -> dict[str, Any]:
        with FpgaShell.open(self.board["uart"]) as sh:
            ident = sh.identify()
            scratch = sh.read(p.REG_SCRATCH)
            status = sh.status()
        ok = (f"{ident['build_stamp']:08x}" == self.res["build_stamp"] and scratch == SENTINEL
              and not any(status.values()))
        return {"pass": ok, "build_stamp": f"{ident['build_stamp']:08x}", "scratch_kept": scratch == SENTINEL,
                "status": status}

    def quartus_steps(self) -> None:
        raise StepFailed("a board Quartus builds is brought up by flow/quartus/bringup.py")       # overridden there (brief 353)

    def has_lab_steps(self) -> bool:
        return (self.design / "lab_steps.yaml").is_file()      # a design with no instrument steps has the same step list as before brief 221

    def lab_instruments(self) -> dict[str, Any]:
        """Brief 221: the design's instrument steps (``lab_steps.yaml``: scripted readings, manual readings the owner types, wiring and drive
        confirmations). No file: nothing to do (passes). Real instruments are opened only here, in a run the owner starts."""
        from hil import lab_bringup
        if self.lab_runner is not None:
            res = self.lab_runner(self.design)
        else:
            res = lab_bringup.run_for_design(self.design, dry_run=False, ask=lab_bringup._tty_ask, confirm=lab_bringup._tty_confirm)
        if res is None:
            return {"pass": True, "note": "the design has no instrument steps (no lab_steps.yaml)"}
        bad = [f"{r['step']}: {r['result']} {r.get('detail', '')}".strip() for r in res["rows"] if r["result"] in ("fail", "refused", "error", "not_confirmed")]
        out = {"pass": res["pass"], "mode": res["mode"], "rows": [{k: r.get(k) for k in ("step", "requirement", "instrument", "channel", "method", "result", "value", "unit", "expected", "error_ppm")}
                                                                    for r in res["rows"]]}
        if bad:
            out["why"] = self.scrub("; ".join(bad))[:1500]
        return out

    # --- the JTAG register bus transport (brief 209a) -----------------------------------------
    def jtag_discover(self) -> dict[str, Any]:
        if not self.cable_serial:
            raise StepFailed("a JTAG-bus board needs --cable-serial (the cable is selected by serial, never the first target)")
        self.secrets = [self.cable_serial]
        self.res["cable_serial"] = hw.redact(self.cable_serial)
        return {"pass": True, "transport": "jtag_bus", "note": "the bus is opened by serial in bus_checks"}

    def jtag_program(self) -> dict[str, Any]:
        r = program.program(self.design, "base", self.board_name, self.log_dir / "program_base")
        self.res["build_stamp"] = r.get("build_stamp")
        self.res["usr_access"] = r.get("build_id")
        return r

    def bus_checks(self) -> dict[str, Any]:
        mod = host_transport.load_hw_checks(self.design)
        stamp = self.res.get("usr_access")
        expected = int(str(stamp), 16) if stamp not in (None, "") else None
        bus = self.bus_factory(self.cable_serial)
        try:
            res = host_transport.run_checks(mod, bus, expected)
            bus.wr(host_transport.REG_SCRATCH, host_transport.SENTINEL)         # the still_alive step reads it back
        finally:
            close = getattr(bus, "close", None)
            if close:
                close()
        bad = [f"{n}: {d}" for n, ok, d in res if not ok]
        out = {"pass": not bad, "checks": [{"name": n, "ok": ok, "detail": d} for n, ok, d in res], "expected_build": expected}
        if bad:
            out["why"] = self.scrub("; ".join(bad))[:1500]
        return out

    def jtag_still_alive(self) -> dict[str, Any]:
        bus = self.bus_factory(self.cable_serial)
        try:
            ident, build, scratch = (bus.rd(host_transport.REG_ID), bus.rd(host_transport.REG_BUILD), bus.rd(host_transport.REG_SCRATCH))
        finally:
            close = getattr(bus, "close", None)
            if close:
                close()
        mod = host_transport.load_hw_checks(self.design)
        ok = ident == mod.DESIGN_ID and scratch == host_transport.SENTINEL
        return {"pass": ok, "design_id": f"{ident:#010x}", "build": f"{build:#010x}", "scratch_kept": scratch == host_transport.SENTINEL}

    # --- whole run ------------------------------------------------------------------------
    def run(self) -> int:
        t0 = time.monotonic()
        # one hw_server for the whole run (started here unless one is running; stopped at the end)
        server = contextlib.nullcontext() if self.transport == "uart_no_ila" else hw.HwServer(self.log_dir)      # brief 353: nothing of Vivado's runs for a Quartus board
        try:
            server.__enter__()
            if self.transport == "uart_no_ila":
                self.quartus_steps()
            elif self.transport == "jtag_bus":
                self.step("discover", self.jtag_discover)
                self.step("program_base", self.jtag_program)
                self.step("bus_checks", self.bus_checks)
                if self.has_lab_steps():
                    self.step("lab_instruments", self.lab_instruments)
                self.step("still_alive", self.jtag_still_alive)
            else:
                self.step("power_ok", self.power)
                self.step("discover", self.discover)
                self.step("program_base", lambda: self.program("base"))
                self.step("uart_tests", self.uart_tests)
                if self.has_lab_steps():
                    self.step("lab_instruments", self.lab_instruments)       # the base bitstream is still loaded
                self.step("program_ila", lambda: self.program("ila"))
                self.step("ila_captures", self.ila_captures)
                self.step("still_alive", self.still_alive)
            self.res["pass"] = True
        except StepFailed as e:
            self.res["failed_step"] = str(e)
        except hw.HwError as e:
            self.res["failed_step"] = "hw_server"
            self.res["why"] = self.scrub(str(e))
        finally:
            server.__exit__(None, None, None)
        self.res["seconds"] = round(time.monotonic() - t0, 1)
        self.res["tools"] = tool_versions(self.res.get("vivado_version"))
        self.results.mkdir(parents=True, exist_ok=True)
        (self.results / "runs").mkdir(exist_ok=True)
        text = self.scrub(json.dumps(self.res, indent=2, default=str)) + "\n"
        (self.results / f"{self.name}_bringup.json").write_text(text)
        (self.results / "runs" / f"{self.name}_{self.stamp_time}.json").write_text(text)
        (self.log_dir / "bringup.json").write_text(text)
        if self.keep:
            (self.results / "captures").mkdir(parents=True, exist_ok=True)
            if (self.log_dir / "uart_tests.txt").is_file():
                shutil.copy(self.log_dir / "uart_tests.txt", self.results / "captures" / f"{self.name}_uart_tests.txt")
        print(f"bringup: {'PASS' if self.res['pass'] else 'FAIL'} in {self.res['seconds']} s; "
              f"{self.results / (self.name + '_bringup.json')}; logs {self.log_dir}")
        return 0 if self.res["pass"] else 1


def tool_versions(vivado: str | None) -> dict[str, str | None]:
    def ver(mod: str, attr: str) -> str | None:
        try:
            return str(getattr(importlib.import_module(mod), attr))
        except Exception:                          # a missing module is recorded as null, never a crash of the run record
            return None
    return {"vivado": vivado, "python": platform.python_version(), "pyserial": ver("serial", "VERSION"),
            "pytest": ver("pytest", "__version__")}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("design", type=Path)
    ap.add_argument("--board")
    ap.add_argument("--results-dir", type=Path, default=RESULTS,
                    help="where to write <design>_bringup.json and runs/ (default results/f0b; agent runs pass "
                         "the design's build directory so they never touch committed results)")
    ap.add_argument("--keep-captures", action="store_true",
                    help="copy this run's CSV/VCD captures and test log to results/f0b/captures/")
    ap.add_argument("--cable-serial", help="JTAG-bus boards only: the cable's serial (the cable is never chosen as 'the first target')")
    ap.add_argument("--approved-sha256", help="boards Quartus builds only, and required there: the approved SHA-256 of the .sof (brief 353)")
    ap.add_argument("--identity-only", action="store_true", help="boards Quartus builds only: load, check the identity and that it stays alive; the design has no tests/test_*_hw.py")
    a = ap.parse_args(argv)
    design = (hw.ROOT / a.design).resolve() if not a.design.is_absolute() else a.design
    if host_transport.board_transport(a.board) == "uart_no_ila":
        if not a.approved_sha256:
            ap.error(f"{a.board} needs --approved-sha256: nothing is loaded without the approved hash of the .sof")
        if a.cable_serial or a.keep_captures:
            ap.error(f"--cable-serial and --keep-captures do not apply to {a.board}: its cable is in the local boards file and it has no captures")
        from flow.quartus.bringup import QuartusRun
        return QuartusRun(design, a.board, a.results_dir, a.approved_sha256, a.identity_only).run()
    if a.approved_sha256 or a.identity_only:
        ap.error("--approved-sha256 and --identity-only are for boards Quartus builds")
    return Run(design, a.board, a.keep_captures, a.results_dir, a.cable_serial).run()


if __name__ == "__main__":
    sys.exit(main())
