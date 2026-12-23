"""Brief 353: a fake USB-Blaster programmer and a fake serial port, so the DE10-Lite programming and bring-up path runs in CI with no board and no Quartus.

``fake_tools`` writes two executables, ``jtagconfig`` and ``quartus_pgm``, that print what a scenario says and log how they were called. The message wording is
the wording of the tool's own message templates (Quartus Prime Lite 25.1std); no line here is a recorded run. ``FakeBoard`` is a pseudo-terminal answered by the
test shell's Python model (shell/model/shell_model.py): it stays silent until the fake programmer has loaded a file, as a board with no design does.
``sof_bytes`` and ``pof_bytes`` build small files with the record layout of the real ones (a magic word, then tag, length, data)."""
from __future__ import annotations

import json
import os
import struct
import sys
import threading
import tty
from pathlib import Path
from types import SimpleNamespace

from shell.model.shell_model import ShellModel

IDCODE = "031050DD"
CABLE = "USB-Blaster [1-5]"
CHECKSUM = 0x00123ABC
DEVICE = "10M50DAF484C7G"

TOOL = r'''#!%(py)s
import json, os, re, sys
S = json.loads(%(scenario)r)
name, args = os.path.basename(sys.argv[0]), sys.argv[1:]
with open(%(log)r, "a") as f:
    f.write(json.dumps([name, *args]) + "\n")
if name == "jtagconfig":
    if not S["cables"]:
        print("No JTAG hardware available"); sys.exit(1)
    for i, c in enumerate(S["cables"], 1):
        print(f"%%d) %%s" %% (i, c["cable"]))
        if c.get("error"):
            print("  " + c["error"])
        for d in c.get("ids", []):
            print(f"  {d}   10M50DA(.|ES)/10M50DC")
        print()
    sys.exit(0)
cable = args[args.index("-c") + 1]
sof = re.match(r"p;(.+)@1$", args[args.index("-o") + 1]).group(1)
data = open(sof, "rb").read()
if S.get("omit") != "everything":
    out = ["Info: Running Quartus Prime Programmer", "    Info: Version 25.1std.0 Build 1129 10/21/2025 SC Lite Edition",
           f'Info (213045): Using programming cable "{cable}"',
           f"Info (213011): Using programming file {sof} with checksum 0x{S['checksum']:08X} for device 10M50DAF484@1",
           "Info (209060): Started Programmer operation at Tue Dec 22 20:00:00 2026", "Info (209016): Configuring device index 1",
           f"Info (209017): Device 1 contains JTAG ID code 0x{S['pgm_id']}"]
    if S.get("error"):
        out += [S["error"], "Error (209012): Operation failed", "Error: Quartus Prime Programmer was unsuccessful. 2 errors, 0 warnings"]
    else:
        out += ["Info (209007): Configuration succeeded -- 1 device(s) configured", "Info (209011): Successfully performed operation(s)",
                "Info (209061): Ended Programmer operation at Tue Dec 22 20:00:02 2026", "Info: Quartus Prime Programmer was successful. 0 errors, 0 warnings"]
    print("\n".join(l for l in out if not (S.get("omit") and S["omit"] in l)))
if not S.get("error"):
    open(%(loaded)r, "wb").write(data)
sys.exit(S.get("rc", 3 if S.get("error") else 0))
'''


def fake_tools(tmp: Path, **scenario) -> SimpleNamespace:
    """The two fake tools in ``tmp/bin``. Scenario keys: cables, checksum, pgm_id, omit (drop the lines with this text), error, rc."""
    s = {"cables": [{"cable": CABLE, "ids": [IDCODE]}], "checksum": CHECKSUM, "pgm_id": IDCODE, **scenario}
    b = tmp / "bin"
    b.mkdir(parents=True, exist_ok=True)
    log, loaded = b / "calls.jsonl", b / "loaded.bin"
    for n in ("jtagconfig", "quartus_pgm"):
        (b / n).write_text(TOOL % {"py": sys.executable, "scenario": json.dumps(s), "log": str(log), "loaded": str(loaded)})
        (b / n).chmod(0o755)
    return SimpleNamespace(bin=b, loaded=loaded, calls=lambda: [json.loads(l) for l in log.read_text().splitlines()] if log.is_file() else [])


def _rec(tag: int, data: bytes) -> bytes:
    return struct.pack("<HI", tag, len(data)) + data


def _file(magic: bytes, word: int, recs: list[bytes]) -> bytes:
    return magic + b"\0" + struct.pack("<II", word, len(recs)) + b"".join(recs)


def sof_bytes(device: str = DEVICE, checksum: int = CHECKSUM, extra: list[bytes] | None = None, fill: bytes = b"\x5a") -> bytes:
    return _file(b"SOF", 0, [_rec(1, b"Quartus Prime Compiler (synthetic test file)\0"), _rec(2, device.encode() + b"\0"), _rec(3, b"Untitled\0"),
                             _rec(19, b"\0" * 12 + struct.pack("<I", checksum)), _rec(17, fill * 256), *(extra or []), _rec(8, b"\0\0")])


def pof_bytes() -> bytes:
    return _file(b"POF", 0x10000, [_rec(1, b"Quartus Prime Programmer (synthetic test file)\0"), _rec(2, b"10M50DAF484\0"), _rec(17, b"\xff" * 256), CFM, _rec(8, b"\0\0")])


CFM = _rec(26, b"\0" * 12 + b"ICB 00000000 00010000;mCFM0")


class FakeBoard:
    """The board's UART as a pseudo-terminal. ``mode``: ok, silent."""

    def __init__(self, loaded: Path, design_id: int, build_stamp: int, mode: str = "ok") -> None:
        self.model, self.loaded, self.mode = ShellModel(design_id=design_id, build_stamp=build_stamp), loaded, mode
        self.fd, slave = os.openpty()
        tty.setraw(slave)
        self.slave, self.path, self.rx = slave, os.ttyname(slave), b""
        self.stop = False
        self.t = threading.Thread(target=self._serve, daemon=True)
        self.t.start()

    def _serve(self) -> None:
        import select
        while not self.stop:
            if not select.select([self.fd], [], [], 0.05)[0]:
                continue
            try:
                d = os.read(self.fd, 256)
            except OSError:
                return
            self.rx += d
            if self.mode != "silent" and self.loaded.is_file():
                a = self.model.feed(d)
                if a:
                    os.write(self.fd, a)

    def port(self, **kw) -> SimpleNamespace:
        return SimpleNamespace(**{"device": self.path, "vid": 0x2E8A, "pid": 0x000C, "serial_number": "FAKEPICO", "manufacturer": "Raspberry Pi",
                                  "product": "Debugprobe on Pico", "description": "fake", **kw})

    def close(self) -> None:
        self.stop = True
        self.t.join(2)
        os.close(self.fd)
        os.close(self.slave)
