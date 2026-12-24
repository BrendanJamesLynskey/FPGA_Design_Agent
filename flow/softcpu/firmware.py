"""The program of a soft-processor design (brief 337B1): compile build.yaml ``firmware:`` with the RISC-V GCC shipped with
Vivado, check the image, and write what goes into the block RAM. Standard library only.

    python3 -m flow.softcpu.firmware <build dir> [--vivado <path>]        (flow/run_vivado.sh, before Vivado)

reads <build dir>/soc.json (flow/prepare.py) and writes <build dir>/fw/: fda_soc.h, fw.elf, fw.dis, fw.words (one 32-bit word per
line, for the netlist simulation), fw.mem (address and bytes, for updatemem) and firmware.json (the hashes the build record names).

Checks, each of which fails the build (the first is the brief 337A trap: a build-ID note placed at address 0 left a clean bitstream
and a dead processor): the entry point is the reset vector; executable code, and no note section, is at the reset vector; the
whole image, .bss included, lies inside the memory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

from flow.softcpu import config as C

EM_RISCV, ET_EXEC, PT_LOAD, SHT_PROGBITS, SHT_NOTE, SHF_ALLOC, SHF_EXEC = 243, 2, 1, 1, 7, 0x2, 0x4
CFLAGS = ["-O2", "-ffreestanding", "-fno-builtin", "-fno-tree-loop-distribute-patterns", "-mno-relax", "-msmall-data-limit=0",
          "-Wall", "-Wextra", "-nostartfiles", "-Wl,--build-id=none",
          "-Wl,-x"]      # no local symbols: the assembler's temporary file name would make the ELF differ from run to run


class FirmwareError(ValueError):
    pass


def read_elf(data: bytes) -> dict:
    """Entry, load segments and sections of a 32-bit little-endian RISC-V executable."""
    if len(data) < 52 or data[:6] != b"\x7fELF\x01\x01":
        raise FirmwareError("the image is not a 32-bit little-endian ELF file")
    etype, machine = struct.unpack_from("<HH", data, 16)
    if etype != ET_EXEC or machine != EM_RISCV:
        raise FirmwareError("the image is not a linked RISC-V executable")
    entry, phoff, shoff = struct.unpack_from("<III", data, 24)
    phentsize, phnum, shentsize, shnum = struct.unpack_from("<HHHH", data, 42)
    loads = []
    for i in range(phnum):
        ptype, off, vaddr, paddr, filesz, memsz = struct.unpack_from("<IIIIII", data, phoff + i * phentsize)
        if ptype == PT_LOAD and memsz:
            if off + filesz > len(data):
                raise FirmwareError("the image is truncated")
            loads.append({"vaddr": vaddr, "paddr": paddr, "memsz": memsz, "data": data[off:off + filesz]})
    sections = []
    for i in range(shnum):
        _name, stype, flags, addr, _off, size = struct.unpack_from("<IIIIII", data, shoff + i * shentsize)
        sections.append({"type": stype, "flags": flags, "addr": addr, "size": size})
    return {"entry": entry, "loads": loads, "sections": sections}


def check_image(elf: dict, memory_bytes: int, reset_vector: int = C.RESET_VECTOR) -> list[str]:
    problems = []
    if elf["entry"] != reset_vector:
        problems.append(f"the entry point is 0x{elf['entry']:08X}, not the reset vector 0x{reset_vector:08X}: the processor "
                        "would start somewhere else in the program")
    at = [s for s in elf["sections"] if s["flags"] & SHF_ALLOC and s["addr"] <= reset_vector < s["addr"] + s["size"]]
    if any(s["type"] == SHT_NOTE for s in at):
        problems.append("a note section is placed at the reset vector (link with --build-id=none and discard .note*)")
    elif not any(s["type"] == SHT_PROGBITS and s["flags"] & SHF_EXEC for s in at):
        problems.append("there is no executable code at the reset vector")
    for seg in elf["loads"]:
        for base, size in ((seg["paddr"], len(seg["data"])), (seg["vaddr"], seg["memsz"])):
            if size and base + size > memory_bytes:
                problems.append(f"the image does not fit: a segment ends at 0x{base + size:X}, the memory has {memory_bytes} bytes")
                return problems
    return problems


def image(elf: dict, memory_bytes: int) -> bytes:
    """The block RAM's contents: every load segment at its load address, zero elsewhere."""
    buf = bytearray(memory_bytes)
    for seg in elf["loads"]:
        buf[seg["paddr"]:seg["paddr"] + len(seg["data"])] = seg["data"]
    return bytes(buf)


def words_text(img: bytes) -> str:
    return "".join(f"{int.from_bytes(img[i:i + 4], 'little'):08x}\n" for i in range(0, len(img), 4))


def mem_text(img: bytes) -> str:
    """updatemem's MEM form: an address, then bytes in ascending address order."""
    return "@00000000\n" + "".join(" ".join(f"{b:02X}" for b in img[i:i + 16]) + "\n" for i in range(0, len(img), 16))


def gcc_prefix(vivado: str | None) -> str:
    """RISCV_PREFIX, or the GCC beside the Vivado that builds the design (<release>/gnu/riscv/lin/bin)."""
    if os.environ.get("RISCV_PREFIX"):
        return os.environ["RISCV_PREFIX"]
    if not vivado:
        raise FirmwareError("no compiler: give --vivado or set RISCV_PREFIX")
    return str(Path(vivado).resolve().parents[2] / "gnu" / "riscv" / "lin" / "bin" / "riscv64-unknown-elf-")


def compile_firmware(p: dict, sources: list[Path], linker: Path | None, out: Path, prefix: str, wrap=None) -> dict:
    """Compile, check and write <out>/. Returns the firmware.json record; raises FirmwareError. ``wrap`` turns a command into the
    one that runs it (flow/softcpu/agent.py: inside a container that sees only the design, the output and the compiler)."""
    wrap = wrap or (lambda c: c)
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "fda_soc.h").write_text(C.header_h(p))
    ld = out / "link.ld"
    ld.write_text(Path(linker).read_text() if linker else C.linker_script(p))
    elf_file = out / "fw.elf"
    elf_file.unlink(missing_ok=True)
    cmd = [f"{prefix}gcc", f"-march={C.ISA_MARCH}", f"-mabi={C.ISA_MABI}", *CFLAGS, "-I", str(out),
           "-T", str(ld), "-o", str(elf_file), *[str(s) for s in sources]]
    r = subprocess.run(wrap(cmd), cwd=out, capture_output=True, text=True)
    (out / "compile.log").write_text(" ".join(cmd) + "\n" + r.stdout + r.stderr)
    if r.returncode:
        raise FirmwareError("the program does not compile:\n" + (r.stderr or r.stdout)[-3000:])
    data = elf_file.read_bytes()
    elf = read_elf(data)
    mem = p["memory_kb"] * 1024
    problems = check_image(elf, mem)
    if problems:
        raise FirmwareError("the image is refused: " + "; ".join(problems))
    img = image(elf, mem)
    (out / "fw.words").write_text(words_text(img))
    (out / "fw.mem").write_text(mem_text(img))
    with open(out / "fw.dis", "w") as f:
        subprocess.run(wrap([f"{prefix}objdump", "-d", str(elf_file)]), stdout=f, check=True)
    rec = {"elf_sha256": hashlib.sha256(data).hexdigest(), "image_sha256": hashlib.sha256(img).hexdigest(),
           "mem_sha256": hashlib.sha256((out / "fw.mem").read_bytes()).hexdigest(),
           "memory_bytes": mem, "used_bytes": max(s["vaddr"] + s["memsz"] for s in elf["loads"])}
    (out / "firmware.json").write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path, help="a build directory with soc.json (flow/prepare.py)")
    ap.add_argument("--vivado")
    a = ap.parse_args(argv)
    soc = json.loads((a.out / "soc.json").read_text())
    if not soc.get("firmware"):
        return 0
    try:
        rec = compile_firmware(soc["params"], [Path(s) for s in soc["firmware"]["sources"]],
                               Path(soc["firmware"]["linker_script"]) if soc["firmware"]["linker_script"] else None,
                               a.out / "fw", gcc_prefix(a.vivado))
    except (FirmwareError, OSError) as e:
        print(f"firmware: {e}", file=sys.stderr)
        return 1
    print(f"firmware: {rec['used_bytes']} of {rec['memory_bytes']} bytes, ELF {rec['elf_sha256'][:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
