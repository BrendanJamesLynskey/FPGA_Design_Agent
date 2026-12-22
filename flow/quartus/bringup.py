"""Bring-up of a design on a board Quartus builds (brief 353): the steps flow/bringup.py runs when the board's transport is ``uart_no_ila``.

    python3 flow/bringup.py designs/<name> --board de10_lite --approved-sha256 <the .sof's approved SHA-256> [--identity-only]

  build_ok      the gated build in build/base: its gates pass, its sources are the ones on disk, it carries a BUILD_STAMP, its .sof is the approved one
  discover      the board lock; one USB-Blaster, the recorded one, with the board's JTAG ID; the named serial adapter, and not another board's
  program_base  flow/quartus/program_sof.py (SRAM only)
  identity      over the UART: DESIGN_ID, BUILD_STAMP and the scratch register
  uart_tests    the design's tests/test_*_hw.py, as on every board (left out with --identity-only, for a design that has none; the record says so)
  still_alive   after a pause: the same identity, the scratch value kept, no UART errors counted

The record has the fields of every bring-up, plus ``image_loaded`` (false: nothing was sent to the device; null: the programmer ran and its result is not known) and
``design_fault`` (true when the design's own files are the cause: its tests fail while the board still answers, or its build lacks what a bring-up needs; false for anything else, which a change of RTL is not known to cure).

What proves which image answered: BUILD_STAMP is a hash of the sources and constraints, so it names the design, not the exact file: two builds of the same sources give the same stamp.
BUILD_ID (register 0x05) is AMD's USR_ACCESS word and reads 0 here. The exact file is tied down by the SHA-256 check and the programmer's own checksum line, at the moment of loading."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from flow import bringup as B
from flow import hw
from flow.quartus import program_sof as ps
from flow.quartus import project as qp
from flow.quartus import serial_port as sp
from shell.host import protocol as p
from shell.host.fpga_shell import FpgaShell, ShellError

HOLD_S = 2.0
WIRING = ("no answer on the UART: check the adapter's wires (adapter TX to Arduino IO0, adapter RX to Arduino IO1, ground to ground, 3.3 V signals) and that the "
          "design's reset is not held")
PROVES = "the sources and constraints this image was built from (their hash), not the exact file: the file is tied by its SHA-256 and the programmer's checksum when it is loaded"


class QuartusRun(B.Run):
    def __init__(self, design: Path, board: str, results: Path, approved_sha256: str, identity_only: bool = False) -> None:
        super().__init__(design, board, False, results)
        self.approved, self.identity_only = approved_sha256, identity_only
        self.res.update(image_loaded=False, design_fault=False, identity_only=identity_only, vendor="quartus",
                        power="not judged: the Quartus back end makes no power estimate", operating_conditions="not read: this flow reads no temperature or voltage on this board")
        self.expected: dict[str, int] = {}
        self.sof = Path()

    # --- before the board -----------------------------------------------------------------
    def build_ok(self) -> dict[str, Any]:
        b = self.design / "build" / "base"
        gates, prep = (json.loads((b / f).read_text()) if (b / f).is_file() else None for f in ("gates.json", "prepare.json"))
        if not gates or not prep:
            raise B.StepFailed("there is no finished build in build/base")
        if gates.get("pass") is not True:
            raise B.StepFailed("the build's gates did not pass")
        import yaml
        cfg = yaml.safe_load((self.design / "build.yaml").read_text()) or {}
        try:
            files = qp._expand(cfg.get("sources") or []) + qp._expand(cfg.get("constraints") or [])
        except SystemExit as e:                      # project.py is a command: it ends the process when a pattern matches nothing
            raise B.StepFailed(str(e)) from None
        if qp.sources_sha256(files) != prep.get("sources_sha256"):
            raise B.StepFailed("the sources or constraints changed since the build: build again and have the new file approved")
        stamp = str(prep.get("build_stamp") or "")
        if str((prep.get("generics") or {}).get("BUILD_STAMP")) != str(int(stamp or "0", 16)):
            self.res["design_fault"] = True
            raise B.StepFailed("the build carries no BUILD_STAMP (the top has no such parameter), so the board could not say what it was built from")
        self.expected = {"design_id": self.design_id(files), "build_stamp": int(stamp, 16)}
        self.res["build_stamp"] = stamp
        self.sof = b / str((gates.get("bitstream") or {}).get("file") or f"{prep['top']}.sof")
        _, info = ps.check_file(self.sof, self.approved, str(self.board_name))
        if not self.identity_only and not list((self.design / "tests").glob("test_*_hw.py")):
            self.res["design_fault"] = True
            raise B.StepFailed("the design has no tests/test_*_hw.py, so its function could not be checked")
        return {"pass": True, "gates": True, **info}

    def design_id(self, files: list[Path]) -> int:
        """The DESIGN_ID the RTL gives the test shell, which must be the spec's when spec.yaml states one."""
        from flow import derived_constants as dc
        texts = {str(f): dc._strip_comments(f.read_text(errors="replace"), "vhdl" if f.suffix.lower() in (".vhd", ".vhdl") else "sv") for f in files if f.suffix.lower() in dc.HDL_SUFFIX}
        vals = {r["value"] for r in dc.design_id_bindings(texts) if r["value"] is not None}
        if len(vals) != 1:
            self.res["design_fault"] = True
            raise B.StepFailed(f"the DESIGN_ID could not be read from the RTL ({len(vals)} literal values on the shell instance)")
        got = vals.pop()
        f = self.design / "spec.yaml"
        if f.is_file():
            import yaml
            want = (yaml.safe_load(f.read_text()) or {}).get("design_id")
            if want is not None and int(str(want), 0) != got:
                self.res["design_fault"] = True
                raise B.StepFailed(f"spec.yaml gives design_id 0x{int(str(want), 0):08X}, the RTL 0x{got:08X}")
        return got

    # --- on the board ---------------------------------------------------------------------
    def quartus_discover(self) -> dict[str, Any]:
        import yaml
        entry = ps.local_entry(str(self.board_name))
        self.cable = ps.check_cable_name(entry.get("cable"))
        port = sp.choose_port(entry.get("uart"), str(self.board_name), sp.list_ports(), (yaml.safe_load(hw.BOARDS_FILE.read_text()) or {}).get("boards") or {})
        self.board = {"name": self.board_name, "uart": port["device"]}
        idcode = ps.choose_board(ps.list_cables(self.log_dir), self.cable, str(self.board_name))
        return {"pass": True, "cable": self.cable, "idcode": idcode, "uart_adapter": {k: port[k] for k in ("vid_pid", "product")}}

    def quartus_program(self) -> dict[str, Any]:
        try:
            r = ps.load_sof(self.sof, self.approved, str(self.board_name), self.cable, self.log_dir, "the SHA-256 given to the bring-up", lock_held=True)
        except ps.ProgramError as e:
            self.res["image_loaded"] = e.loaded
            raise
        self.res["image_loaded"] = True
        return r

    def identity(self) -> dict[str, Any]:
        try:
            with FpgaShell.open(self.board["uart"]) as sh:
                got = sh.identify()
                scratch = sh.scratch_test()
                sh.write(p.REG_STATUS, 0)
        except ShellError as e:
            return {"pass": False, "why": f"{WIRING} ({e})"}
        bad = [f"{k.upper()} is 0x{got[k]:08X}, expected 0x{v:08X}" for k, v in self.expected.items() if got[k] != v]
        if not scratch:
            bad.append("the scratch register does not read back what was written")
        out = {"pass": not bad, "design_id": f"0x{got['design_id']:08X}", "build_stamp": f"{got['build_stamp']:08x}", "scratch": scratch, "proves": PROVES,
               "build_id": "not available" if not got["build_id"] else f"0x{got['build_id']:08X}"}
        if bad:
            out["why"] = "the board does not answer as the approved design: " + "; ".join(bad)
        return out

    def quartus_tests(self) -> dict[str, Any]:
        """The design's tests. When they fail, the shell is asked for its identity again: if it still answers as this design, the link and the board are well and the
        failure is the design's (or its tests'); if not, the wiring, the power or a hung shell is the cause, and which of them is not known here."""
        try:
            r = self.uart_tests()
        except Exception as e:                       # noqa: BLE001 (a test that never ends, a port that went away)
            r = {"pass": False, "why": self.scrub(f"{type(e).__name__}: {e}")[:600]}
        if not r["pass"]:
            try:
                with FpgaShell.open(self.board["uart"]) as sh:
                    got = sh.identify()
                self.res["design_fault"] = all(got[k] == v for k, v in self.expected.items())
            except Exception:                        # noqa: BLE001
                self.res["design_fault"] = False
            if not self.res["design_fault"]:
                r["why"] = f"{r.get('why')}; and afterwards the board no longer answers as this design (wiring, power, or a design that hangs its shell)"
        return r

    def quartus_alive(self) -> dict[str, Any]:
        with FpgaShell.open(self.board["uart"]) as sh:
            sh.write(p.REG_SCRATCH, B.SENTINEL)
        time.sleep(HOLD_S)
        r = self.still_alive()
        if not r["pass"]:
            r["why"] = "after a pause the board no longer answers as it did (a reset, a power drop or UART errors): " + json.dumps({k: r[k] for k in ("build_stamp", "scratch_kept", "status")})
        return {**r, "held_s": HOLD_S}

    def quartus_steps(self) -> None:
        try:
            self.step("build_ok", self.build_ok)
            lock = ps.board_locked(f"bring-up of {self.name}")
            try:
                lock.__enter__()
            except ps.ProgramError as e:
                why = str(e)
                self.step("discover", lambda: {"pass": False, "why": self.scrub(why)})
            try:
                self.step("discover", self.quartus_discover)
                self.step("program_base", self.quartus_program)
                self.step("identity", self.identity)
                if not self.identity_only:
                    self.step("uart_tests", self.quartus_tests)
                if self.has_lab_steps():
                    self.step("lab_instruments", self.lab_instruments)
                self.step("still_alive", self.quartus_alive)
            finally:
                lock.__exit__(None, None, None)
        except B.StepFailed as e:
            s = self.res["steps"].get(str(e)) or {}
            self.res["why"] = str(s.get("why") or "no reason recorded")
            raise
