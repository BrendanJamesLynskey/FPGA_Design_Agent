"""Brief 337B1: the supplied processor system and its program, everything that needs no Vivado and no compiler: the build.yaml keys
and their ranges, that the header, the sheet and the Tcl carry the same values, the image checks (each made to fail), the
rebuild on a changed C file, linker script or parameter, that designs without the new keys are prepared as before, and the gate
that needs the program in the bitstream. CI does not run the synthesis, the compile with the RISC-V GCC or updatemem."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
import uuid
from pathlib import Path

import pytest

from flow import gates, prepare, version_pin
from flow.softcpu import config as C
from flow.softcpu import firmware as FW
from flow.softcpu import synth

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "pilots" / "337" / "mbv_console" / "ref"
PART = "xc7a100tcsg324-1"


# ---- build.yaml keys ------------------------------------------------------------------------------------------------
def test_defaults_and_the_reference_values():
    assert C.soc_params({"soc": {}}) == C.DEFAULTS
    assert C.soc_params({"soc": None}) == C.DEFAULTS
    assert C.soc_params({}) is None


@pytest.mark.parametrize("key,value", [
    ("memory_kb", 48), ("memory_kb", "32"), ("memory_kb", True), ("uart_baud", 460800), ("uart_baud", 115201),
    ("gpio_out_bits", 0), ("gpio_out_bits", 33), ("gpio2_out_bits", -1), ("gpio_in_bits", 33), ("gpio_in_bits", 1.5),
    ("timer", 1), ("timer", "yes"), ("clock_mhz", 50), ("tcl", "exit")])
def test_a_parameter_outside_its_range_or_unknown_is_refused(key, value):
    with pytest.raises(C.ConfigError):
        C.soc_params({"soc": {key: value}})


def test_the_offered_baud_rates_are_within_two_percent_and_the_next_one_up_is_not():
    assert all(C.baud_error(b) < 0.02 for b in C.UART_BAUDS)
    assert C.baud_error(460800) > 0.02 and C.baud_error(921600) > 0.02


def test_another_part_is_refused_and_firmware_needs_a_processor():
    with pytest.raises(C.ConfigError, match="only been built"):
        C.soc_params({"soc": {}, "part": "xc7a35tcpg236-1"})
    with pytest.raises(C.ConfigError, match="needs soc"):
        C.check({"firmware": {"sources": [str((REF / "fw" / "main.c").relative_to(ROOT))]}})


@pytest.mark.parametrize("fw", [
    "main.c", {"sources": []}, {"sources": ["/etc/passwd"]}, {"sources": ["../x.c"]}, {"sources": ["pilots/nothing_here/*.c"]},
    {"sources": ["pilots/337/mbv_console/spec.md"]}, {"sources": ["pilots/337/mbv_console/ref/fw/main.c"], "cflags": "-O0"}])
def test_bad_firmware_keys_are_refused(fw):
    with pytest.raises(C.ConfigError):
        C.check({"soc": {}, "firmware": fw})


# ---- one set of values --------------------------------------------------------------------------------------------
def _tcl_bases(text):
    return {ln.split()[1][len("soc_base_"):]: int(ln.split()[2], 16) for ln in text.splitlines() if ln.startswith("set soc_base_")}


@pytest.mark.parametrize("soc", [{}, {"timer": False}, {"gpio2_out_bits": 3, "gpio_in_bits": 8, "memory_kb": 64}])
def test_header_sheet_and_tcl_carry_the_same_addresses_and_interrupts(soc):
    p = C.soc_params({"soc": soc})
    h, sheet, tcl = C.header_h(p), C.sheet_md(p), C.params_tcl(p)
    for name, base in C.blocks(p):
        assert _tcl_bases(tcl)[name] == base
        assert f"FDA_{name.upper()}_BASE" in h and f"0x{base:08X}u" in h
        assert f"| 0x{base:08X} |" in sheet
    assert ("FDA_TIMER_BASE" in h) == p["timer"] == ("FDA_IRQ_TIMER" in h)
    assert C.irqs(p)["uart"] == (1 if p["timer"] else 0)
    assert f"set soc_memory_kb {p['memory_kb']}" in tcl and f"LENGTH = {p['memory_kb']}K" in C.linker_script(p)
    assert f"FDA_SOC_MEMORY_BYTES {p['memory_kb'] * 1024}u" in h
    assert ("gpio_i" in C.stub_sv(p)) == bool(p["gpio_in_bits"]) and ("gpio2_o" in C.stub_sv(p)) == bool(p["gpio2_out_bits"])


def test_a_built_map_that_differs_from_the_sheet_is_reported():
    p = C.soc_params({"soc": {}})
    log = "".join(f"SOC-SEG /mb/Data/SEG_{n}_Reg 0x{b:08X} 64K\n" for n, b in C.blocks(p))
    cpu = "SOC-CPU USE_INTERRUPT=2 MULDIV=2 COMPRESSION=0 BASE_VECTORS=0x0000000000000000\n"
    assert synth.check_log(log + cpu, p) == []
    assert synth.check_log(log.replace("0x40600000", "0x40610000") + cpu, p)
    assert synth.check_log(log + cpu.replace("BASE_VECTORS=0x0000000000000000", "BASE_VECTORS=0x80000000"), p)
    assert synth.check_log(log + cpu.replace("COMPRESSION=0", "COMPRESSION=1"), p)
    assert synth.check_log(log, p)


def test_the_checkpoint_key_follows_the_parameters_part_and_tool():
    p = C.soc_params({"soc": {}})
    k = C.soc_key(p, PART, "v1")
    assert k != C.soc_key({**p, "memory_kb": 64}, PART, "v1") and k != C.soc_key(p, PART, "v2") and k == C.soc_key(dict(p), PART, "v1")


# ---- the image ----------------------------------------------------------------------------------------------------
def elf(entry=0, loads=((0, 0, b"\x13\x00\x00\x00" * 4, 16),), sections=((1, 6, 0, 16),)):
    """A minimal 32-bit RISC-V executable: loads (vaddr, paddr, bytes, memsz), sections (type, flags, addr, size)."""
    phoff = 52
    data_at = phoff + 32 * len(loads)
    blob, ph = b"", b""
    for vaddr, paddr, raw, memsz in loads:
        ph += struct.pack("<8I", 1, data_at + len(blob), vaddr, paddr, len(raw), memsz, 7, 4)
        blob += raw
    shoff = data_at + len(blob)
    sh = b"".join(struct.pack("<10I", 0, t, f, a, 0, s, 0, 0, 4, 0) for t, f, a, s in sections)
    head = b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack("<HHIIIIIHHHHHH", 2, 243, 1, entry, phoff, shoff, 0, 52, 32, len(loads), 40,
                                                            len(sections), 0)
    return head + ph + blob + sh


def problems(data, mem=8192):
    return FW.check_image(FW.read_elf(data), mem)


def test_a_good_image_passes():
    assert problems(elf()) == []


def test_the_337a_trap_a_note_at_the_reset_vector_fails():
    data = elf(entry=0x24, loads=((0, 0, bytes(0x40), 0x40),), sections=((7, 2, 0, 0x24), (1, 6, 0x24, 0x1C)))
    got = problems(data)
    assert any("reset vector" in g and "entry" in g for g in got) and any("note section" in g for g in got)
    # the note alone, with an entry point that claims to be right, still fails
    assert any("note section" in g for g in problems(elf(sections=((7, 2, 0, 0x24),))))


def test_an_entry_point_elsewhere_fails():
    assert any("entry point" in g for g in problems(elf(entry=4)))


def test_no_code_at_the_reset_vector_fails():
    assert any("no executable code" in g for g in problems(elf(sections=((1, 3, 0, 16),))))


@pytest.mark.parametrize("loads", [
    ((0, 0, bytes(16), 16), (8192 - 4, 8192 - 4, bytes(8), 8)),        # loaded past the end
    ((0, 0, bytes(16), 16), (0x1000, 0x1000, b"", 8192)),              # .bss past the end
])
def test_an_image_that_does_not_fit_the_memory_fails(loads):
    assert any("does not fit" in g for g in problems(elf(loads=loads)))


@pytest.mark.parametrize("data", [b"", b"MZ" + bytes(80), elf()[:40]])
def test_not_an_elf_is_refused(data):
    with pytest.raises(FW.FirmwareError):
        FW.read_elf(data)


def test_the_two_memory_forms_hold_the_same_bytes():
    img = FW.image(FW.read_elf(elf(loads=((0, 0, bytes(range(1, 17)), 16),))), 64)
    assert FW.words_text(img).split()[0] == "04030201"
    mem = FW.mem_text(img).split()
    assert mem[0] == "@00000000" and bytes(int(x, 16) for x in mem[1:]) == img


GCC = Path(FW.gcc_prefix(version_pin.vivado_path()) + "gcc") if not os.environ.get("RISCV_PREFIX") else Path(os.environ["RISCV_PREFIX"] + "gcc")


@pytest.mark.skipif(not GCC.is_file(), reason="needs the RISC-V GCC shipped with Vivado (not in CI)")
def test_real_compile_the_trap_is_refused_and_data_has_a_load_copy(tmp_path):
    p = C.soc_params({"soc": {"memory_kb": 8}})
    src = tmp_path / "t.c"
    src.write_text("""#include <stdint.h>
#include "fda_soc.h"
__attribute__((section(".note.mine"), used)) static const uint32_t note[4] = {1, 2, 3, 4};
volatile uint32_t d = 0x12345678u;
__attribute__((section(".text.start"))) void _start(void) { *(volatile uint32_t *)FDA_GPIO_OUT_BASE = d; for (;;) { } }
""")
    out = tmp_path / "good"
    FW.compile_firmware(p, [src], None, out, str(GCC)[:-3])
    e = FW.read_elf((out / "fw.elf").read_bytes())
    img = FW.image(e, 8192)
    # .data is loaded at one address and runs at another: the start-up code copies it on every reset
    copies = [s for s in e["loads"] if s["vaddr"] != s["paddr"] and b"\x78\x56\x34\x12" in s["data"]]
    assert copies and b"\x78\x56\x34\x12" in img and (out / "fw.mem").is_file()
    bad = tmp_path / "bad.ld"
    bad.write_text("ENTRY(_start) SECTIONS { . = 0; .note : { KEEP(*(.note.mine)) } .text : { *(.text*) } .data : { *(.data*) *(.sdata*) } }")
    with pytest.raises(FW.FirmwareError, match="reset vector"):
        FW.compile_firmware(p, [src], bad, tmp_path / "trap", str(GCC)[:-3])
    big = tmp_path / "big.c"
    big.write_text('volatile char huge[16384];\n__attribute__((section(".text.start"))) void _start(void) { for (;;) { huge[99] = 1; } }\n')
    with pytest.raises(FW.FirmwareError):
        FW.compile_firmware(p, [big], None, tmp_path / "big", str(GCC)[:-3])


# ---- prepare: rebuild on change, unchanged without the keys ----------------------------------------------------------
@pytest.fixture
def design():
    """A copy of the reference design inside the repository (paths are repo-relative), removed afterwards."""
    d = ROOT / "pilots" / "337" / "mbv_console" / "faults" / "build" / f"t337b1_{uuid.uuid4().hex[:8]}"
    shutil.copytree(REF, d, ignore=shutil.ignore_patterns("build"))
    y = d / "build.yaml"
    y.write_text(y.read_text().replace("pilots/337/mbv_console/ref/", d.relative_to(ROOT).as_posix() + "/"))
    yield d
    shutil.rmtree(d, ignore_errors=True)


def prep(design, out):
    assert prepare.main([str(design), "--out", str(out)]) == 0
    return (out / "inputs.tcl").read_text(), json.loads((out / "soc.json").read_text())


def stamp(text):
    return [ln for ln in text.splitlines() if ln.startswith("set generics")][0]


def test_prepare_writes_the_processor_and_program_lines(design, tmp_path):
    text, soc = prep(design, tmp_path / "a")
    assert "set soc_dcp {" in text and "set firmware_mem {" in text and soc["firmware"]["linker_script"] is None
    assert str(tmp_path / "a" / "soc" / "fda_mbv_soc.sv") in text
    assert (tmp_path / "a" / "soc" / "fda_soc.h").read_text() == C.header_h(soc["params"])


@pytest.mark.parametrize("change", ["c", "linker", "parameter"])
def test_a_change_of_c_linker_or_parameter_changes_what_is_rebuilt(design, tmp_path, change):
    if change == "linker":
        (design / "fw" / "my.ld").write_text(C.linker_script(C.soc_params({"soc": {}})))
        y = design / "build.yaml"
        y.write_text(y.read_text() + f"  linker_script: {(design / 'fw' / 'my.ld').relative_to(ROOT).as_posix()}\n")
    before, soc0 = prep(design, tmp_path / "a")
    if change == "c":
        f = design / "fw" / "main.c"
        f.write_text(f.read_text() + "/* changed */\n")
    elif change == "linker":
        (design / "fw" / "my.ld").write_text((design / "fw" / "my.ld").read_text() + "/* changed */\n")
    else:
        y = design / "build.yaml"
        y.write_text(y.read_text().replace("memory_kb: 32", "memory_kb: 64"))
    after, soc1 = prep(design, tmp_path / "a")
    assert stamp(before) != stamp(after)                              # so the build cache cannot take the earlier build
    assert (soc0["dcp"] != soc1["dcp"]) == (change == "parameter")    # the processor is synthesised again only when it changed


@pytest.mark.parametrize("name", ["t1_dimmer_counter", "b65a_axil_soc", "b96_kr260_10g"])
def test_a_design_without_the_keys_gets_no_new_lines(name, tmp_path):
    d = ROOT / "designs" / name
    assert prepare.main([str(d), "--out", str(tmp_path)]) == 0
    text = (tmp_path / "inputs.tcl").read_text()
    assert "soc_dcp" not in text and "firmware_mem" not in text and "fda_mbv_soc" not in text
    assert not (tmp_path / "soc.json").exists() and not (tmp_path / "soc").exists()


# ---- the gate -----------------------------------------------------------------------------------------------------
def gate(tmp_path, embed=True, **change):
    (tmp_path / "fw").mkdir(exist_ok=True)
    (tmp_path / "fw" / "fw.mem").write_text("@00000000\n13\n")
    bit = tmp_path / "top.bit"
    bit.write_bytes(b"with program")
    sha = lambda b: hashlib.sha256(b).hexdigest()
    mem = sha((tmp_path / "fw" / "fw.mem").read_bytes())
    (tmp_path / "fw" / "firmware.json").write_text(json.dumps(
        {"elf_sha256": "e" * 64, "image_sha256": "i" * 64, "mem_sha256": mem, "used_bytes": 4, "memory_bytes": 8192}))
    rec = {"proc": "u_soc/mb", "mem_sha256": mem, "bit_without_sha256": sha(b"empty"), "bit_sha256": sha(bit.read_bytes()), **change}
    if embed:
        (tmp_path / "firmware_embed.txt").write_text("".join(f"{k} {v}\n" for k, v in rec.items()))
    g: dict[str, bool] = {}
    return gates._firmware(tmp_path, {"firmware": True}, bit, g), g


def test_the_gate_passes_with_the_program_in_the_bitstream(tmp_path):
    rec, g = gate(tmp_path)
    assert g == {"bitstream_holds_firmware": True} and rec["elf_sha256"] == "e" * 64


@pytest.mark.parametrize("why", ["no_record", "other_image", "other_bitstream", "nothing_changed"])
def test_the_gate_fails_without_the_program(tmp_path, why):
    change = {"other_image": {"mem_sha256": "0" * 64}, "other_bitstream": {"bit_sha256": "0" * 64},
              "nothing_changed": {"bit_without_sha256": hashlib.sha256(b"with program").hexdigest()}}.get(why, {})
    _rec, g = gate(tmp_path, embed=why != "no_record", **change)
    assert g == {"bitstream_holds_firmware": False}


def test_a_build_without_firmware_has_no_such_gate(tmp_path):
    g: dict[str, bool] = {}
    assert gates._firmware(tmp_path, {}, tmp_path / "x.bit", g) is None and g == {}


def test_the_build_script_embeds_after_the_bitstream_and_before_the_stage_is_logged():
    t = (ROOT / "flow" / "build.tcl").read_text()
    assert t.index("write_bitstream -force $out/$top.bit") < t.index("exec updatemem") < t.index("\nstage bitstream\n")
