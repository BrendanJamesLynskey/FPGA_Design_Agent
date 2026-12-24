"""What the agent needs around the supplied processor (brief 337B2): the interface sheet before any C is written, a compile step that
sees only the design, a record that says whether the compiled program is still the one of the design's files and parameters, and the
files of the behavioural model that the agent's own simulation builds with. Standard library and PyYAML only; no Vivado run.

A design uses it when its build.yaml has ``soc:``. Everything is written under ``<design>/build/soc/`` (read-only to the agent):

    interface.md, fda_soc.h     the sheet and the header, from the same values as the hardware
    stub.sv                     the black box, for lint
    compile.json, fw/           the last compile: result, size, image checks, and the key it belongs to
    sim/                        fda_mbv_soc.sv (generated), fda_mbv_model.sv, fw.words: added to every cocotb build of the design
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import yaml

from flow import version_pin
from flow.softcpu import config as C, firmware as FW

HERE = Path(__file__).resolve().parent
MODEL = HERE / "model" / "fda_mbv_model.sv"
IMAGE = os.environ.get("FDA_FW_IMAGE", "fda-sim:2")
#: the directory of a design that holds its program
FW_DIR = "fw"


class Refused(ValueError):
    """A firmware file or setting the agent may not have compiled."""


# ---- files outside the design (brief 337B3) ------------------------------------------------------------------------------------

#: written by the run in a ``--soc on`` design directory (a hidden top-level file: no role can write or remove it)
SOC_RUN_MARKER = ".soc_run"
_HDL_COMMENT = re.compile(r'("(?:\\.|[^"\\\n])*")|//[^\n]*|/\*.*?\*/', re.S)
_HDL_INCLUDE = re.compile(r'`include\b(?![ \t]*"[A-Za-z0-9_][A-Za-z0-9_\-]*(?:\.[A-Za-z0-9_\-]+)*\.s?vh?"[ \t\r]*$)', re.M)
_HDL_READMEM = re.compile(r'\$readmem[bh]\b(?![ \t]*\([ \t]*"[A-Za-z0-9_][A-Za-z0-9_\-]*(?:\.[A-Za-z0-9_\-]+)*\.(?:hex|mem)"[ \t]*[,)])')
_HDL_NAMED = re.compile(r'(?P<kind>`include\b|\$readmem[bh]\s*\()\s*"(?P<name>[^"\n]+)"')
HDL_SUFFIXES = (".sv", ".v", ".svh", ".vh", ".vhd", ".vhdl")
_VHD_FILE = re.compile(r"(?im)^(?:(?!--).)*?(?:\bfile_open\b|^[ \t]*file[ \t]+\w+[ \t]*:)")


def is_guarded(design: Path) -> bool:
    return (design / SOC_RUN_MARKER).is_file()


def outside_reads(name: str, text: str, root: Path | None = None, design: Path | None = None) -> list[str]:
    """What in this HDL file could make a tool that runs on the host read a file outside the design. The Vivado build runs from the
    repository root, so an include reaches anything under it and the tool's messages print the file's lines. In a ``--soc on`` run: an
    include names a plain HDL file and ``$readmem`` a plain ``.hex``/``.mem`` file, each written as a literal; no VHDL file I/O. With
    ``root``, neither may name a file that exists at the repository root; with ``design`` too (the check before a tool runs), an included
    file must exist in the design (not its build/) or in shell/."""
    suffix = Path(name).suffix.lower()
    if suffix in (".sv", ".v", ".svh", ".vh"):
        code = _HDL_COMMENT.sub(lambda m: m.group(1) or " " + "\n" * m.group(0).count("\n"), text)
        bad = [*_HDL_INCLUDE.finditer(code), *_HDL_READMEM.finditer(code)]
        if root is not None:
            bad += [m for m in _HDL_NAMED.finditer(code) if (root / m.group("name")).exists()]
        if root is not None and design is not None:
            have = {f.name for f in design.rglob("*") if f.is_file() and f.relative_to(design).parts[0] != "build"}
            have |= {f.name for f in (root / "shell").rglob("*") if f.is_file()}
            bad += [m for m in _HDL_NAMED.finditer(code) if m.group("kind") == "`include" and m.group("name") not in have]
    elif suffix in (".vhd", ".vhdl"):
        code, bad = text, list(_VHD_FILE.finditer(text))
    else:
        return []
    lines = code.splitlines()
    return [f"{name}:{n}: {lines[n - 1].strip()[:100]}" for n in sorted({code.count("\n", 0, m.start()) + 1 for m in bad})]


def source_refusals(cfg: dict, root: Path, design: Path) -> list[str]:
    """``--soc on`` runs: every build.yaml ``sources`` entry, and every file it matches, is an HDL file outside the design's build/,
    and there are no ``netlists``. A tool that reads another kind of file as a source prints what is in it."""
    bad: list[str] = []
    pats = cfg.get("sources")
    build = (design / "build").resolve()
    for pat in pats if isinstance(pats, list) else []:
        if not isinstance(pat, str) or Path(pat).suffix.lower() not in HDL_SUFFIXES:
            bad.append(f"sources entry {pat!r} must end in one of {', '.join(HDL_SUFFIXES)}")
            continue
        if pat.startswith("/") or ".." in Path(pat).parts:
            continue                                   # refused by load_build_cfg
        for h in glob.glob(str(root / pat)):
            real = Path(os.path.realpath(h))
            if real.suffix.lower() not in HDL_SUFFIXES or build == real or build in real.parents:
                bad.append(f"sources entry {pat!r} matches a file that is not an HDL source of the design")
                break
    if cfg.get("netlists"):
        bad.append("netlists are not available in a run with the supplied processor")
    return bad


def link_refusals(design: Path) -> list[str]:
    """``--soc on`` runs: no symbolic link in the design (a bench can make one), except in build/ to a file of the design."""
    real, bad = design.resolve(), []
    for p in design.rglob("*"):
        if p.is_symlink():
            rel = p.relative_to(design)
            if rel.parts[0] != "build" or real not in Path(os.path.realpath(p)).parents:
                bad.append(f"{rel}: a symbolic link")
    return bad


def sandbox_available(image: str | None = None) -> bool:
    from agent.core import runner as rn
    return rn.container_available(image=image or rn.SIM_IMAGE)


def host_tool(design: Path, root: Path, kind: str, argv: list[str], timeout: float, inner: Any = None, image: str | None = None) -> Any:
    """A tool that reads the design's HDL, run where only the design, flow/ and shell/ exist (the simulation container). ``--soc on`` runs
    only. Raises ``Refused`` when the container is not there: there is no host fallback."""
    from agent.core import runner as rn
    image = image or rn.SIM_IMAGE
    if not sandbox_available(image):
        raise Refused(f"this tool runs only inside the sandbox (docker image {image}) in a run with the supplied processor, and it is not available")
    if isinstance(inner, rn.ContainerRunner):
        inner = inner.inner
    return rn.ContainerRunner(design, root, inner=inner, kinds=(kind,), image=image).run(kind, argv, Path(root), None, timeout)


def build_cfg(design: Path) -> dict | None:
    try:
        cfg = yaml.safe_load((Path(design) / "build.yaml").read_text())
    except (OSError, yaml.YAMLError):
        return None
    return cfg if isinstance(cfg, dict) else None


def is_soc(design: Path) -> bool:
    return "soc" in (build_cfg(design) or {})


def check_keys(cfg: dict, root: Path, design: Path, part: str | None = None, pending: bool = False) -> tuple[dict | None, Any]:
    """``soc:`` and ``firmware:`` of a build.yaml, checked by the flow's own checks (``config.check``) and held inside the design
    directory. ``pending``: the program may not be written yet (the sources of a pattern that matches nothing are not required)."""
    p = C.soc_params(cfg, part)
    if "firmware" not in cfg:
        return p, None
    fw = cfg["firmware"]
    if pending and isinstance(fw, dict) and isinstance(fw.get("sources"), list):
        pats = [*fw["sources"], *([fw["linker_script"]] if fw.get("linker_script") is not None else [])]
        plain = all(isinstance(x, str) and x and not x.startswith("/") and ".." not in Path(x).parts for x in pats)
        if plain and any(not list(root.glob(x)) for x in pats):
            unknown = sorted(str(k) for k in fw if k not in C.FIRMWARE_KEYS)
            if unknown or p is None:
                C.check(cfg, root, part)                  # raises with the flow's own words
            for x in pats:
                if design.resolve() not in (root / x).resolve().parents:
                    raise C.ConfigError(f"firmware: {x} must be inside the design directory")
            return p, None
    p, files = C.check(cfg, root, part)
    if files:
        for f in [*files[0], *([files[1]] if files[1] else [])]:
            if design.resolve() not in f.resolve().parents:
                raise C.ConfigError(f"firmware: {f.name} must be inside the design directory")
    return p, files


def write_sheet(design: Path, p: dict) -> Path:
    """build/soc/interface.md, fda_soc.h and the lint stub, from the parameters alone."""
    out = Path(design) / "build" / "soc"
    out.mkdir(parents=True, exist_ok=True)
    (out / "interface.md").write_text(C.sheet_md(p))
    (out / "fda_soc.h").write_text(C.header_h(p))
    (out / "stub.sv").write_text("/* verilator lint_off DECLFILENAME */\n/* verilator lint_off UNDRIVEN */\n/* verilator lint_off UNUSEDSIGNAL */\n" + C.stub_sv(p)
                                 + "/* verilator lint_on UNDRIVEN */\n/* verilator lint_on UNUSEDSIGNAL */\n")
    return out


# ---- what a program may not contain -------------------------------------------------------------------------------------------

_C_COMMENT = re.compile(r'("(?:\\.|[^"\\\n])*")|//[^\n]*|/\*.*?\*/', re.S)
_INCLUDE = re.compile(r"^[ \t]*(?:#|%:)[ \t]*(include|include_next|import|embed)\b[ \t]*(.*)$", re.M)
_PLAIN_HEADER = re.compile(r'^(?:"[A-Za-z0-9_][A-Za-z0-9_.\-]*"|<[A-Za-z0-9_][A-Za-z0-9_.\-]*>)\s*$')
_LD_WORDS = re.compile(r"\b(INCLUDE|INPUT|GROUP|STARTUP|SEARCH_DIR|OUTPUT|OUTPUT_FORMAT|TARGET|AS_NEEDED|NOCROSSREFS)\b")


def _plain(text: str) -> str:
    """Comments removed and continued lines joined, as the compiler reads them."""
    text = re.sub(r"\\[ \t]*\r?\n", "", text)
    return _C_COMMENT.sub(lambda m: m.group(1) or " ", text)


def refusals_source(name: str, text: str) -> list[str]:
    """``#include`` of a path, ``.incbin`` and ``.include``: each would put a file from outside the design into the program."""
    t, bad = _plain(text), []
    for m in _INCLUDE.finditer(t):
        if not _PLAIN_HEADER.match(m.group(2).strip()) or ".." in m.group(2):
            bad.append(f"{name}: #{m.group(1)} {m.group(2).strip()[:60]!r}: only a plain header name (a file beside the source, fda_soc.h, or the compiler's own)")
    if re.search(r"incbin", t, re.I):
        bad.append(f"{name}: .incbin is not allowed: the program is made of its C and assembly files only")
    if re.search(r"\.include\b", t):
        bad.append(f"{name}: the assembler's .include is not allowed (use #include with a plain header name)")
    return bad


def refusals_linker(name: str, text: str) -> list[str]:
    """A linker script may not read a file: no INCLUDE, INPUT, GROUP, STARTUP or SEARCH_DIR, and no path (GNU ld opens a file
    named in a section description)."""
    t = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    t = re.sub(r'(\bASSERT\s*\([^"\n]*),\s*"[^"\n]*"\s*\)', r"\1)", t)      # the message of an ASSERT is text, not a file
    bad = [f"{name}: the linker command {m} is not allowed" for m in sorted(set(_LD_WORDS.findall(t)))]
    rest = t.replace("/DISCARD/", " ")
    if re.search(r'"|[A-Za-z0-9_.*]/|/[A-Za-z_.*]', rest):
        bad.append(f"{name}: no file name or path may appear in the linker script (only sections of the program's own objects)")
    return bad


def program_files(design: Path, files: Any) -> list[Path]:
    """Every file the compiler could be given: those build.yaml names and everything under <design>/fw."""
    got = {f.resolve() for f in (Path(design) / FW_DIR).rglob("*") if f.is_file()}
    if files:
        got |= {f.resolve() for f in files[0]} | ({files[1].resolve()} if files[1] else set())
    return sorted(got)


def check_program(design: Path, files: Any) -> None:
    design = Path(design).resolve()
    bad: list[str] = []
    linker = files[1].resolve() if files and files[1] else None
    for f in program_files(design, files):
        if design not in f.parents:
            bad.append(f"{f.name}: resolves outside the design directory")
            continue
        text = f.read_text(errors="replace")
        if f == linker or f.suffix in (".ld", ".lds"):
            bad += refusals_linker(f.name, text)
        else:
            bad += refusals_source(f.name, text)
    if bad:
        raise Refused("; ".join(bad))


def program_key(design: Path, p: dict, files: Any) -> str:
    """What a compiled program belongs to: the parameters, the header made from them, and every program file."""
    design = Path(design).resolve()
    h = hashlib.sha256()
    h.update(json.dumps(p, sort_keys=True).encode() + C.header_h(p).encode() + C.linker_script(p).encode())
    for f in program_files(design, files):
        h.update(str(f.relative_to(design)).encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


# ---- the compile ---------------------------------------------------------------------------------------------------------------

def compiler_prefix() -> str:
    return FW.gcc_prefix(version_pin.vivado_path())        # the one place that says which Vivado


def have_compiler() -> bool:
    try:
        return Path(compiler_prefix() + "gcc").is_file()
    except (FW.FirmwareError, IndexError):
        return False


def _container(design: Path, out: Path, prefix: str) -> Any:
    """A wrapper that runs a compiler command where the file system holds only the design (read-only), the output directory and the
    compiler; None when docker or the image is not there (the textual refusals and the dependency check still apply)."""
    from agent.core.runner import container_available
    if os.environ.get("FDA_FW_HOST") == "1" or not container_available(image=IMAGE):
        return None
    tools = Path(prefix).resolve().parent.parent          # .../gnu/riscv/lin
    base = ["docker", "run", "--rm", "--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
            "--user", f"{os.getuid()}:{os.getgid()}", "--memory", "2g", "--tmpfs", "/tmp:rw,exec,size=256m",
            "-v", f"{design}:{design}:ro", "-v", f"{out}:{out}:rw", "-v", f"{tools}:{tools}:ro", "-w", str(out)]
    return lambda cmd: [*base, IMAGE, *cmd]


def _outside(dep_text: str, allowed: list[Path]) -> list[str]:
    words = dep_text.replace("\\\n", " ").split()
    bad = []
    for w in words:
        if w.endswith(":"):
            continue
        f = Path(os.path.realpath(w if os.path.isabs(w) else allowed[0] / w))
        if not any(a == f or a in f.parents for a in allowed):
            bad.append(w)
    return bad


def compile_design(design: Path, root: Path, part: str | None = None) -> dict:
    """Compile the program of the design's build.yaml and write build/soc/compile.json. Never raises for the design's own mistakes:
    the result says what is wrong (``kind``: config, refused, compile, image, no_compiler) in ``errors``."""
    design, root = Path(design).resolve(), Path(root).resolve()
    out = design / "build" / "soc"
    out.mkdir(parents=True, exist_ok=True)
    (out / "compile.json").unlink(missing_ok=True)

    def done(ok: bool, kind: str, errors: str = "", **more: Any) -> dict:
        r = {"ok": ok, "kind": kind, "errors": errors, **more}
        (out / "compile.json").write_text(json.dumps(r, indent=1) + "\n")
        return r

    try:
        cfg = build_cfg(design) or {}
        p, files = check_keys(cfg, root, design, part or cfg.get("part"))
        if p is None or files is None:
            return done(False, "config", "build.yaml needs soc: and firmware: (with at least one source file under fw/)")
        write_sheet(design, p)
        check_program(design, files)
        if not have_compiler():
            return done(False, "no_compiler", "the RISC-V compiler shipped with Vivado is not on this machine")
        prefix, work = compiler_prefix(), out / "fw"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        wrap = _container(design, work, prefix)
        if wrap is None:
            if os.environ.get("FDA_FW_HOST") != "1":            # fail closed: the text checks alone do not stop a file being pulled in by assembly
                return done(False, "no_sandbox", f"the compiler runs only inside the sandbox (docker image {IMAGE}), which is not available")
            wrap = lambda c: c                                  # noqa: E731
        tools = Path(prefix).resolve().parent.parent
        (work / "fda_soc.h").write_text(C.header_h(p))
        for src in files[0]:
            d = subprocess.run(wrap([f"{prefix}gcc", f"-march={C.ISA_MARCH}", f"-mabi={C.ISA_MABI}", "-ffreestanding", "-M",
                                     "-I", str(work), str(src)]), cwd=work, capture_output=True, text=True, timeout=120)
            if d.returncode:
                return done(False, "compile", d.stderr[-3000:])
            bad = _outside(d.stdout, [work, design, tools])
            if bad:
                return done(False, "refused", f"{src.name} includes files from outside the design: {bad[:3]}")
        rec = FW.compile_firmware(p, files[0], files[1], work, prefix, wrap=wrap)
    except (C.ConfigError, yaml.YAMLError) as e:
        return done(False, "config", str(e))
    except Refused as e:
        return done(False, "refused", str(e))
    except FW.FirmwareError as e:
        text = str(e)
        return done(False, "image" if text.startswith("the image") else "compile", text.replace(str(design) + "/", ""))
    except subprocess.TimeoutExpired:
        return done(False, "compile", "the compiler did not finish in 120 s")
    log = (work / "compile.log").read_text().split("\n", 1)[1].replace(str(design) + "/", "")
    return done(True, "ok", used_bytes=rec["used_bytes"], memory_bytes=rec["memory_bytes"], warnings="\n".join(x for x in log.splitlines() if "RWX permissions" not in x)[-2000:],
                checks=["entry point at the reset vector", "code and no note section at the reset vector", "whole image inside the memory"],
                image_sha256=rec["image_sha256"], key=program_key(design, p, files))


def status(design: Path, root: Path) -> tuple[bool, str]:
    """Is the last compile a good one of the design's files and parameters as they are now?"""
    design, root = Path(design).resolve(), Path(root).resolve()
    try:
        rec = json.loads((design / "build" / "soc" / "compile.json").read_text())
    except (OSError, ValueError):
        return False, "the program has not been compiled"
    if not rec.get("ok"):
        return False, f"the program does not compile or is refused ({rec.get('kind')}): {str(rec.get('errors'))[-1500:]}"
    try:
        cfg = build_cfg(design) or {}
        p, files = check_keys(cfg, root, design, cfg.get("part"))
        now = program_key(design, p, files) if p is not None and files is not None else None
    except (C.ConfigError, OSError) as e:
        return False, str(e)
    if now != rec.get("key"):
        return False, "the compiled program is stale: the program or a soc: parameter changed since it was compiled"
    return True, ""


# ---- the simulation files ------------------------------------------------------------------------------------------------------

def wrapper_sv(p: dict, hex_path: str) -> str:
    """Module fda_mbv_soc with the ports of the black box, around the behavioural model."""
    decl, conn = [], []
    for d, n, w in C._ports(p):
        vec = f"[{w - 1}:0] " if n.startswith("gpio") else ""
        decl.append(f"  {d:<6} wire {vec}{n}")
    g1, g2, gi = p["gpio_out_bits"], p["gpio2_out_bits"], p["gpio_in_bits"]
    body = ["  wire [31:0] o1, o2, i1;", f"  assign gpio_o = o1[{g1 - 1}:0];"]
    if g2:
        body.append(f"  assign gpio2_o = o2[{g2 - 1}:0];")
    body.append(f"  assign i1 = 32'(gpio_i);" if gi else "  assign i1 = 32'd0;")
    conn = [".clk(clk)", ".ext_resetn(ext_resetn)", ".uart_rxd(uart_rxd)", ".uart_txd(uart_txd)", ".gpio_o(o1)", ".gpio2_o(o2)", ".gpio_i(i1)"]
    return ("// generated by flow/softcpu/agent.py: the behavioural model of the supplied system. Simulation only.\n`timescale 1ns/1ps\n/* verilator coverage_off */\n"
            f"module fda_mbv_soc (\n" + ",\n".join(decl) + "\n);\n" + "\n".join(body) + "\n"
            f"  fda_mbv_model #(.MEM_BYTES({p['memory_kb'] * 1024}), .BAUD({p['uart_baud']}), .CLOCK_HZ({C.CLOCK_HZ}), .GPIO_IN_BITS({gi}),\n"
            f"                  .HAS_TIMER({int(p['timer'])}), .HEX(\"{hex_path}\")) u_model (\n    " + ", ".join(conn) + ");\nendmodule\n/* verilator coverage_on */\n")


def prepare_sim(design: Path, root: Path) -> dict:
    """Compile, then write build/soc/sim/. Returns the compile result (ok False: nothing to simulate)."""
    design = Path(design).resolve()
    sim = design / "build" / "soc" / "sim"
    shutil.rmtree(sim, ignore_errors=True)
    r = compile_design(design, root)
    if not r["ok"]:
        return r
    cfg = build_cfg(design) or {}
    p = C.soc_params(cfg, cfg.get("part"))
    sim.mkdir(parents=True)
    shutil.copy(design / "build" / "soc" / "fw" / "fw.words", sim / "fw.words")
    shutil.copy(MODEL, sim / "fda_mbv_model.sv")
    (sim / "fda_mbv_soc.sv").write_text(wrapper_sv(p, str(sim / "fw.words")))      # an absolute path: mutant copies build elsewhere
    build_selftest(p, sim)
    return r


def build_selftest(p: dict, sim: Path) -> None:
    """The maintainers' known-good program (flow/softcpu/selftest), compiled for this design's parameters: sim/selftest.words. It is our own
    code, so it is compiled here and not in the container. A failure to build it only means there is no self-test verdict."""
    work = sim / "selftest_build"
    work.mkdir(parents=True, exist_ok=True)
    try:
        FW.compile_firmware(p, [HERE / "selftest" / "crt0.S", HERE / "selftest" / "main.c"], None, work, compiler_prefix())
    except (FW.FirmwareError, OSError):
        return
    shutil.copy(work / "fw.words", sim / "selftest.words")


def sim_sources(design: Path) -> list[Path]:
    """The model's files, for a cocotb build of a design that has them (flow/cocotb_run.py); empty for every other design."""
    sim = Path(design) / "build" / "soc" / "sim"
    files = [sim / "fda_mbv_model.sv", sim / "fda_mbv_soc.sv"]
    return files if all(f.is_file() for f in files) and is_soc(design) else []
