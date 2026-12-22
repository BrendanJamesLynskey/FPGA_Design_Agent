#!/usr/bin/env python3
"""Load a Quartus .sof into the FPGA's SRAM over the board's USB-Blaster, and nothing else (brief 353).

    python3 flow/quartus/program_sof.py designs/<name>/build/base/<top>.sof --approved-sha256 <64 hex> [--board de10_lite] [--cable "USB-Blaster [1-5]"]

:func:`load_sof` is the only function that starts the programmer, with one fixed command: ``quartus_pgm -c <cable> -m jtag -o p;approved.sof@1``.
Before that:

1. The file must be an SRAM image by name (``.sof``) and by content (the ``SOF`` magic word, whole records to the end of the file, the board's device,
   no configuration-flash record). A ``.pof`` renamed ``.sof`` is refused; so is every other file type.
2. It is copied to a private read-only file, and the copy's SHA-256 must be the approved one. The copy is what is loaded, so a file that changes after the check is
   not loaded.
3. The board lock is taken (hil/instruments/board_lock.py), unless the caller holds it.
4. ``jtagconfig`` must list exactly one cable, the one the caller named, with exactly one device, whose JTAG ID is the board file's.

After it, the programmer's own lines must say that it used that cable, that file and that checksum, found that JTAG ID, configured one device and succeeded with no
errors. A line that is missing is a failure, whatever the exit code. There is no flash, erase, key, fuse or security option here, with or without an approval.

A :class:`ProgramError` carries ``loaded``: False when nothing was sent to the device, None when the programmer ran and what it did is not known. Every load and
every refusal is a line in ``<log_dir>/hw_audit.jsonl``. The message texts are the tool's own templates (Quartus Prime Lite 25.1std); until a board has been
programmed this way they are checked against a fake programmer only.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Iterator

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from flow.quartus.project import ROOT, board_file  # noqa: E402
from hil.instruments import board_lock as bl  # noqa: E402

LOCK_PREFIX = "FPGA quartus-bringup"
CABLE = re.compile(r"USB-Blaster(II)? \[\d+-\d+(\.\d+)*\]")
FLASH_RECORD = 26                     # in a .pof: the configuration-flash sector map ("ICB ...;CFM0")
CHECKSUM_RECORD = 19                  # its last four bytes are the assembler's checksum, which the build's asm.rpt also gives as the JTAG usercode
REFUSAL = ("refused: only a .sof is loaded, into the FPGA's volatile SRAM. Configuration flash (.pof, .jic, .rpd), keys, fuses and security settings are not "
           "available in this flow, with or without an approval")
UDEV_HINT = " (the USB-Blaster needs a udev rule: docs/quartus_back_end.md)"


class ProgramError(Exception):
    def __init__(self, why: str, loaded: bool | None = False) -> None:
        super().__init__(why)
        self.loaded = loaded


# ---- the file -----------------------------------------------------------------------------------------------------------------------------

def parse_sof(data: bytes) -> dict[int, list[bytes]]:
    """The file's records by tag, or a ProgramError when it is not a whole .sof."""
    if data[:4] != b"SOF\0":
        kind = " (it is a .pof: a configuration-flash image)" if data[:4] == b"POF\0" else ""
        raise ProgramError(f"the file is not an SRAM image by its content{kind}; {REFUSAL}")
    recs: dict[int, list[bytes]] = {}
    n, i = 0, 12
    while i + 6 <= len(data):
        tag, size = struct.unpack_from("<HI", data, i)
        if i + 6 + size > len(data):
            break
        recs.setdefault(tag, []).append(data[i + 6:i + 6 + size])
        n, i = n + 1, i + 6 + size
    if i != len(data) or len(data) < 12 or n != struct.unpack_from("<I", data, 8)[0]:
        raise ProgramError("the .sof is damaged: it is cut short or has extra bytes")
    return recs


def check_file(sof: Path, approved_sha256: str, board: str) -> tuple[bytes, dict[str, Any]]:
    """The bytes of an acceptable file with ``{sha256, checksum, device}``, else a ProgramError. Reads the file once."""
    sof = Path(sof)
    if sof.suffix.lower() != ".sof":
        raise ProgramError(f"{sof.name}: only a .sof is accepted; {REFUSAL}")
    if not re.fullmatch(r"[0-9a-f]{64}", str(approved_sha256 or "")):
        raise ProgramError("no approved SHA-256 was given: a file is loaded only against the hash that was approved")
    try:
        data = sof.read_bytes()
    except OSError as e:
        raise ProgramError(f"cannot read {sof.name}: {e.strerror}") from None
    recs = parse_sof(data)
    if FLASH_RECORD in recs:
        raise ProgramError(f"the file holds a configuration-flash record; {REFUSAL}")
    part = str(board_file(board)["part"])
    device = b"".join(recs.get(2, [])).rstrip(b"\0").decode("ascii", "replace")
    if device != part:
        raise ProgramError(f"the .sof is for {device or 'no named device'}, the board {board} carries {part}")
    sums = recs.get(CHECKSUM_RECORD, [])
    if len(sums) != 1 or len(sums[0]) < 4:
        raise ProgramError("the .sof has no checksum record, so the programmer's report could not be compared with it")
    sha = hashlib.sha256(data).hexdigest()
    if sha != approved_sha256:
        raise ProgramError(f"{sof.name} is not the approved file: approved {approved_sha256[:12]}, now {sha[:12]}")
    return data, {"sha256": sha, "device": device, "checksum": f"0x{struct.unpack('<I', sums[0][-4:])[0]:08X}"}


# ---- the cable ----------------------------------------------------------------------------------------------------------------------------

def tool(name: str) -> str:
    root = os.environ.get("FDA_QUARTUS_ROOT") or str(Path.home() / "altera_lite" / "25.1std" / "quartus")
    p = Path(os.environ.get("FDA_QUARTUS_PGM_BIN") or Path(root) / "bin") / name
    if not p.is_file():
        raise ProgramError(f"{name} was not found at {p.parent}")
    return str(p)


def _run(argv: list[str], cwd: Path, log: Path, timeout: float) -> tuple[int, str]:
    """Output goes to a file, not a pipe: jtagconfig starts the JTAG daemon, which stays and would hold a pipe open."""
    with open(log, "wb") as f:
        rc = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, timeout=timeout).returncode
    return rc, log.read_text(errors="replace")


def list_cables(log_dir: Path) -> list[dict[str, Any]]:
    """``[{cable, ids, errors}]`` from ``jtagconfig``."""
    try:
        _, text = _run([tool("jtagconfig")], log_dir, log_dir / "jtagconfig.txt", 60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ProgramError(f"jtagconfig did not finish: {type(e).__name__}") from None
    out: list[dict[str, Any]] = []
    for line in text.splitlines():
        if m := re.match(r"\s*\d+\)\s+(.+?)\s*$", line):
            out.append({"cable": m.group(1), "ids": [], "errors": []})
        elif out and (m := re.match(r"\s+([0-9A-F]{8})\b", line)):
            out[-1]["ids"].append(m.group(1))
        elif out and line.strip():
            out[-1]["errors"].append(line.strip())
    return out


def choose_board(cables: list[dict[str, Any]], cable: str, board: str) -> str:
    """The board's JTAG ID when ``cables`` is exactly the named cable with exactly this board's device; else a ProgramError."""
    if not cables:
        raise ProgramError("no USB-Blaster was found: is the board connected by its USB port and powered?" + UDEV_HINT)
    if len(cables) > 1:
        raise ProgramError(f"{len(cables)} cables are attached ({', '.join(c['cable'] for c in cables)}): exactly one is allowed, so that no other board can be programmed")
    c = cables[0]
    if c["cable"] != cable:
        raise ProgramError(f"the attached cable is {c['cable']}, not the recorded {cable}")
    if c["errors"]:
        why = "; ".join(c["errors"])[:300]
        raise ProgramError(f"the JTAG chain on {cable} could not be read: {why}" + (UDEV_HINT if "permission" in why.lower() else ""))
    if len(c["ids"]) != 1:
        raise ProgramError(f"{len(c['ids'])} devices on {cable}: exactly one device is allowed")
    want = str(board_file(board)["jtag"]["idcode"]).upper().replace("0X", "")
    if c["ids"][0] != want:
        raise ProgramError(f"the device on {cable} has JTAG ID 0x{c['ids'][0]}, not 0x{want} of {board}")
    return "0x" + want


def check_cable_name(cable: str | None) -> str:
    if not cable or not CABLE.fullmatch(str(cable)):
        raise ProgramError("name the cable in full, as jtagconfig prints it, for example 'USB-Blaster [1-5]': the first cable found is never used")
    return str(cable)


@contextlib.contextmanager
def board_locked(what: str) -> Iterator[None]:
    """Hold _handoff/board.lock; a caller that already holds it says so with ``HIL_LOCK_HELD`` (its prefix), as in flow/hil.py."""
    lock = bl.BoardLock(f"{LOCK_PREFIX} {os.getpid()}: {what}, {time.strftime('%H:%M')}, expected end +15 min", os.environ.get("BOARD_LOCK") or bl.DEFAULT)
    held = os.environ.get("HIL_LOCK_HELD", "")
    if held and lock.path.is_file() and lock.path.read_text().startswith(held):
        yield
        return
    try:
        lock.take()
    except bl.BoardBusy as e:
        raise ProgramError(str(e)) from None
    except OSError as e:
        raise ProgramError(f"the board lock could not be taken: {e}") from None
    try:
        yield
    finally:
        lock.release()


# ---- the programmer's report --------------------------------------------------------------------------------------------------------------

def check_report(text: str, rc: int, cable: str, name: str, idcode: str, checksum: str) -> None:
    """Raise unless the programmer's output says, line by line, that this file was loaded into this device. Exit code 0 alone is not a pass."""
    def bad(why: str) -> ProgramError:
        return ProgramError(why + "; whether the device was configured is not known", None)
    errors = [l.strip() for l in text.splitlines() if re.match(r"\s*Error\b", l)]
    if errors:
        raise bad("the programmer reported " + " | ".join(errors)[:400])
    if rc != 0:
        raise bad(f"the programmer ended with exit {rc}")
    want = {"the cable it used": (r'\(213045\): Using programming cable "([^"]*)"', cable),
            "the file and its checksum": (r"\(213011\): Using programming file (.+? with checksum 0x[0-9A-Fa-f]+) for device \S+@1\b", f"{name} with checksum {checksum}"),
            "the device's JTAG ID code": (r"\(209017\): Device 1 contains JTAG ID code (0x[0-9A-Fa-f]+)", idcode),
            "a successful configuration": (r"\(209007\): Configuration succeeded -- (\d+) device\(s\) configured", "1"),
            "a successful operation": (r"\(209011\): (Successfully performed operation\(s\))", None),
            "a successful end with no errors": (r"Quartus Prime Programmer was successful\. (\d+) errors?", "0")}
    for what, (rx, value) in want.items():
        got = re.findall(rx, text)
        if not got:
            raise bad(f"the programmer did not report {what}")
        if value is not None and any(g.lower() != value.lower() for g in got):
            raise bad(f"the programmer reported {what} as {got[0]}, expected {value}")


# ---- the load -----------------------------------------------------------------------------------------------------------------------------

def load_sof(sof: Path, approved_sha256: str, board: str, cable: str, log_dir: Path, approval: str, lock_held: bool = False) -> dict[str, Any]:
    """Load ``sof`` into the SRAM of ``board``'s FPGA (see the module text) or raise ProgramError. ``approval`` says in words what the approved hash comes from."""
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    rec = {"board": board, "file": Path(sof).name, "approved_sha256": approved_sha256, "cable": cable, "approval": approval}

    def audit(event: str, **kw: Any) -> None:
        with open(log_dir / "hw_audit.jsonl", "a") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": event, **rec, **kw}) + "\n")

    started = False
    try:
        cable = check_cable_name(cable)
        data, info = check_file(sof, approved_sha256, board)
        with contextlib.nullcontext() if lock_held else board_locked(f"loading {Path(sof).name}"), tempfile.TemporaryDirectory(prefix="sof_") as td:
            copy = Path(td) / "approved.sof"
            copy.write_bytes(data)
            copy.chmod(0o400)
            idcode = choose_board(list_cables(log_dir), cable, board)
            if hashlib.sha256(copy.read_bytes()).hexdigest() != approved_sha256:
                raise ProgramError("the private copy is not the approved file")
            pgm = tool("quartus_pgm")
            audit("load_start", idcode=idcode)
            started = True
            try:
                rc, text = _run([pgm, "-c", cable, "-m", "jtag", "-o", "p;" + copy.name + "@1"], Path(td), log_dir / "quartus_pgm.txt", 300)
            except (OSError, subprocess.TimeoutExpired) as e:
                raise ProgramError(f"the programmer did not finish: {type(e).__name__}; whether the device was configured is not known", None) from None
            check_report(text, rc, cable, copy.name, idcode, info["checksum"])
    except ProgramError as e:
        audit("load_failed" if started else "refused", refused=not started, why=str(e))
        raise
    try:
        audit("loaded", idcode=idcode, checksum=info["checksum"])
    except OSError as e:
        raise ProgramError(f"the image was loaded, but the audit line could not be written: {e.strerror}", True) from None
    return {"pass": True, "target": "sram", "board": board, "file": Path(sof).name, "cable": cable, "idcode": idcode, "approval": approval, **info}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0], allow_abbrev=False)
    ap.add_argument("sof", type=Path)
    ap.add_argument("--approved-sha256", required=True)
    ap.add_argument("--board", default="de10_lite")
    ap.add_argument("--cable", help="as jtagconfig prints it; default: the cable of the board's entry in the local boards file")
    ap.add_argument("--log-dir", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    try:
        cable = a.cable or local_entry(a.board).get("cable")
        r: dict[str, Any] = load_sof(a.sof, a.approved_sha256, a.board, cable, a.log_dir or ROOT / "build" / "hw" / time.strftime("%Y%m%d_%H%M%S"), "--approved-sha256 on the command line")
    except ProgramError as e:
        r = {"pass": False, "why": str(e), "image_loaded": e.loaded}
    print(json.dumps(r, indent=2))
    if a.json:
        a.json.write_text(json.dumps(r, indent=2) + "\n")
    return 0 if r["pass"] else 1


def local_entry(board: str) -> dict[str, Any]:
    """The board's entry in the local boards file (``cable``, ``uart``), or a ProgramError that says what to write."""
    from flow import hw
    try:
        return hw.load_board(board)
    except (hw.HwError, OSError, ValueError, AttributeError, TypeError):
        raise ProgramError(f"no usable entry for {board} in the local boards file (~/.config/fpga_design_agent/boards.yaml): it needs `cable` (as jtagconfig prints it) and "
                           "`uart` (the serial adapter's device); see docs/quartus_back_end.md") from None


if __name__ == "__main__":
    sys.exit(main())
