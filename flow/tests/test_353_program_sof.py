"""Brief 353, item 2: load a .sof into the DE10-Lite's SRAM, and refuse everything else. Written before the code. A fake programmer; no board, no Quartus."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from flow.quartus import program_sof as ps
from flow.quartus import serial_port as sp
from flow.tests import de10_fakes as f

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def env(tmp_path, monkeypatch):
    def make(data: bytes | None = None, name: str = "top.sof", **scenario):
        t = f.fake_tools(tmp_path, **scenario)
        monkeypatch.setenv("FDA_QUARTUS_PGM_BIN", str(t.bin))
        monkeypatch.setenv("BOARD_LOCK", str(tmp_path / "board.lock"))
        monkeypatch.delenv("HIL_LOCK_HELD", raising=False)
        t.sof = tmp_path / name
        t.sof.write_bytes(f.sof_bytes() if data is None else data)
        t.sha = hashlib.sha256(t.sof.read_bytes()).hexdigest()
        t.lock = tmp_path / "board.lock"
        t.audit = tmp_path / "log" / "hw_audit.jsonl"
        t.load = lambda sha=None, cable=f.CABLE: ps.load_sof(t.sof, sha or t.sha, "de10_lite", cable, tmp_path / "log", approval="test")
        return t
    return make


def refused(t, match, **kw):
    """The load is refused with this reason, nothing was sent to a cable's device, the lock is free again and the audit log says so."""
    with pytest.raises(ps.ProgramError, match=match) as e:
        t.load(**kw)
    assert not t.loaded.exists() and not [c for c in t.calls() if c[0] == "quartus_pgm"], "the programmer was started"
    assert not e.value.loaded and not t.lock.exists()
    assert json.loads(t.audit.read_text().splitlines()[-1])["refused"]


def test_a_good_file_is_loaded_with_one_fixed_command(env):
    t = env()
    r = t.load()
    assert r["pass"] and r["sha256"] == t.sha and r["cable"] == f.CABLE and r["idcode"] == "0x031050DD" and r["checksum"] == "0x00123ABC"
    pgm = [c for c in t.calls() if c[0] == "quartus_pgm"]
    assert len(pgm) == 1 and pgm[0][1:] == ["-c", f.CABLE, "-m", "jtag", "-o", "p;approved.sof@1"]
    assert t.loaded.read_bytes() == t.sof.read_bytes() and not t.lock.exists()
    assert [json.loads(l)["event"] for l in t.audit.read_text().splitlines()] == ["load_start", "loaded"]


# ---- the seeded faults --------------------------------------------------------------------------------------------------------------------

def test_wrong_hash(env):
    refused(env(), "not the approved file", sha="0" * 64)


def test_no_approved_hash(env):
    t = env()
    with pytest.raises(ps.ProgramError, match="approved SHA-256"):
        ps.load_sof(t.sof, "", "de10_lite", f.CABLE, t.lock.parent / "log", approval="test")
    assert not t.calls()


def test_a_pof_renamed_to_sof(env):
    refused(env(data=f.pof_bytes()), "not an SRAM image")


@pytest.mark.parametrize("name", ["top.pof", "top.jic", "top.rpd", "top.jam", "top.jbc", "top.svf", "top.bit", "top"])
def test_another_file_type_by_name(env, name):
    refused(env(name=name), "only a .sof")


@pytest.mark.parametrize("data,why", [(f.sof_bytes(extra=[f.CFM]), "flash"), (f.sof_bytes(device="10M08SAE144C8G"), "10M08SAE144C8G"), (f.sof_bytes()[:-9], "cut short"),
                                      (f.sof_bytes() + b"x", "cut short"), (b"", "not an SRAM image")])
def test_other_contents_under_the_right_name(env, data, why):
    refused(env(data=data), why)


def test_wrong_jtag_id(env):
    refused(env(cables=[{"cable": f.CABLE, "ids": ["020F30DD"]}]), "020F30DD")


def test_two_boards(env):
    refused(env(cables=[{"cable": f.CABLE, "ids": [f.IDCODE]}, {"cable": "USB-Blaster [1-6]", "ids": [f.IDCODE]}]), "2 cables")


def test_two_devices_on_the_cable(env):
    refused(env(cables=[{"cable": f.CABLE, "ids": [f.IDCODE, f.IDCODE]}]), "exactly one device")


def test_no_board(env):
    refused(env(cables=[]), "no USB-Blaster")


def test_the_one_cable_is_not_the_recorded_one(env):
    refused(env(cables=[{"cable": "USB-Blaster [3-2]", "ids": [f.IDCODE]}]), r"\[3-2\]")


@pytest.mark.parametrize("error,why", [("Unable to lock chain - Insufficient port permissions", "udev"), ("Unable to read device chain - JTAG chain broken", "chain broken")])
def test_a_chain_that_cannot_be_read(env, error, why):
    refused(env(cables=[{"cable": f.CABLE, "error": error}]), why)


@pytest.mark.parametrize("cable", ["", "1", "USB-Blaster", "USB-Blaster [1-5]; --flash", "Digilent [1-2]"])
def test_a_cable_must_be_named_in_full(env, cable):
    t = env()
    with pytest.raises(ps.ProgramError, match="cable"):
        t.load(cable=cable) if cable else ps.load_sof(t.sof, t.sha, "de10_lite", cable, t.lock.parent / "log", approval="test")
    assert not t.calls()


@pytest.mark.parametrize("omit", ["Configuration succeeded", "Successfully performed", "was successful", "JTAG ID code", "programming cable", "with checksum", "everything"])
def test_a_programmer_that_exits_0_without_its_line(env, omit):
    t = env(omit=omit)
    with pytest.raises(ps.ProgramError, match="did not report") as e:
        t.load()
    assert e.value.loaded is None and not t.lock.exists()          # unknown: the tool ran, and what it did is not known
    assert json.loads(t.audit.read_text().splitlines()[-1])["event"] == "load_failed"


@pytest.mark.parametrize("scn,why", [({"rc": 3}, "exit 3"), ({"error": "Error (209040): Can't access JTAG chain"}, "209040"), ({"pgm_id": "020F30DD"}, "020F30DD"), ({"checksum": 0x1111}, "checksum")])
def test_a_programmer_that_reports_something_else(env, scn, why):
    with pytest.raises(ps.ProgramError, match=why):
        env(**scn).load()


def test_a_held_board_lock_is_respected_and_left_alone(env):
    t = env()
    t.lock.write_text("FPGA other: another job\n")
    with pytest.raises(ps.ProgramError, match="another job"):
        t.load()
    assert t.lock.read_text() == "FPGA other: another job\n" and not t.calls()


def test_a_caller_that_holds_the_lock_keeps_it(env, monkeypatch):
    t = env()
    t.lock.write_text("FPGA mine: session\n")
    monkeypatch.setenv("HIL_LOCK_HELD", "FPGA mine:")
    assert t.load()["pass"] and t.lock.read_text() == "FPGA mine: session\n"


def test_the_file_that_is_loaded_is_the_one_that_was_hashed(env, monkeypatch):
    """The source is replaced after the check, while the cables are being listed: the copy that was hashed is loaded."""
    t = env()
    good, real = t.sof.read_bytes(), ps.list_cables
    monkeypatch.setattr(ps, "list_cables", lambda *a, **k: (t.sof.write_bytes(f.sof_bytes(fill=b"\x11")), real(*a, **k))[1])
    t.load()
    assert t.loaded.read_bytes() == good


@pytest.mark.parametrize("extra", [["--flash"], ["--pof", "x.pof"], ["--erase"], ["--cfm"]])
def test_the_command_line_has_no_flash_option(env, extra):
    t = env()
    with pytest.raises(SystemExit):
        ps.main([str(t.sof), "--approved-sha256", t.sha, "--cable", f.CABLE, *extra])
    assert not t.calls()


def test_no_code_path_names_another_operation():
    src = (ROOT / "flow" / "quartus" / "program_sof.py").read_text()
    assert src.count('"-o"') == 1 and '"p;' in src
    for bad in ('"pv', '"bp', '"r;', '"e;', '"--initcfg', '"i;', '"s;'):
        assert bad not in src


def test_the_never_rules_know_the_altera_flash_files():
    from agent.core import permissions as P
    for n in ("x.pof", "x.jic", "x.rpd", "x.jam", "x.jbc"):
        assert P.never_violation("write_file", {"path": n}), n
        assert P.never_violation("bringup", {"file": n}), n
        assert P.check_script(f"quartus_pgm -o p;{n}"), n
    assert P.check_script("program the CFM0 sector") and P.never_violation("program", {"target": "ufm"})
    assert P.check_script("quartus_pgm -m jtag -o p;approved.sof@1") is None


# ---- the serial port ----------------------------------------------------------------------------------------------------------------------

BOARDS = {"nexys_a7_100t": {"cable_serial": "210292ABCDEFA", "uart": "/dev/ttyUSB1"}, "kr260": {"cable_serial": "XFL1ABCDEFGA", "uart": "FT4232H interfaces"}, "de10_lite": {"uart": "/dev/ttyACM0"}}


def P(dev, vid=0x2E8A, pid=0x000C, sn="E66", **kw):
    return SimpleNamespace(**{"device": dev, "vid": vid, "pid": pid, "serial_number": sn, "manufacturer": "m", "product": "p", "description": "d", **kw})


def test_the_named_adapter_is_taken():
    assert sp.choose_port("/dev/ttyACM0", "de10_lite", [P("/dev/ttyACM0"), P("/dev/ttyUSB1", 0x0403, 0x6010, "210292ABCDEF")], BOARDS)["device"] == "/dev/ttyACM0"
    assert sp.choose_port("/dev/ttyUSB9", "de10_lite", [P("/dev/ttyUSB9", 0x0403, 0x6001, "A5")], BOARDS)["device"] == "/dev/ttyUSB9"


@pytest.mark.parametrize("name,port,why", [
    ("", P("/dev/ttyACM0"), "name the serial port"),
    ("auto", P("/dev/ttyACM0"), "name the serial port"),
    ("/dev/ttyACM7", P("/dev/ttyACM0"), "not present"),
    ("/dev/ttyUSB1", P("/dev/ttyUSB1", 0x0403, 0x6001, "Z"), "nexys_a7_100t"),                    # the recorded port of another board
    ("/dev/ttyUSB4", P("/dev/ttyUSB4", 0x0403, 0x6001, "210292ABCDEF"), "nexys_a7_100t"),         # another board's USB serial number
    ("/dev/ttyUSB5", P("/dev/ttyUSB5", 0x0403, 0x6011, "XFL1ABCDEFG"), "kr260"),
    ("/dev/ttyUSB6", P("/dev/ttyUSB6", 0x0403, 0x6010, "unknown"), "FT2232H"),                    # a board's own bridge, whoever's it is
    ("/dev/ttyUSB7", P("/dev/ttyUSB7", 0x0403, 0x6011, "unknown"), "FT4232H"),
    ("/dev/ttyS0", P("/dev/ttyS0", None, None, None), "USB"),
])
def test_other_ports_are_refused(name, port, why):
    with pytest.raises(sp.PortError, match=why):
        sp.choose_port(name, "de10_lite", [port], BOARDS)
    assert "ABCDEF" not in why


# ---- the board file -----------------------------------------------------------------------------------------------------------------------

def test_the_board_file_holds_the_supply_rule_and_the_jtag_id():
    import yaml
    b = yaml.safe_load((ROOT / "boards" / "de10_lite" / "board.yaml").read_text())
    assert b["jtag"]["idcode"] == "0x031050DD" and b["jtag"]["source"]
    s = b["supply"]
    assert all(s[k] for k in ("use", "voltage", "never", "connect", "disconnect", "header_io", "not_stated"))
    assert "UM" in s["source"] and "page" in json.dumps(s) and "5 V" in s["header_io"]
    c, d, e = s["connect"], s["disconnect"], s["emergency_stop"]           # the adapter's TX idles high: it has power only while the board has
    assert "both USB cables out" in c and c.index("the board's USB") < c.index("the adapter's USB")
    assert d.index("the adapter's USB") < d.index("the board's USB") and e.index("the board's USB") < e.index("the adapter's USB")
    assert "1 kOhm" in s["series_resistors"] and "IO1" in s["order_note"]
    assert "until brief 353" not in b["hardware_use"]["rule"]
