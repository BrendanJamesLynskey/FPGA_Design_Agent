"""build.yaml ``soc:`` and ``firmware:`` (brief 337B1): check them, and generate from one set of values everything that has to agree
with the hardware: the Tcl variables of the block design (mbv_soc.tcl), the black-box module the design instantiates, the C header,
the default linker script and the interface sheet. Standard library only, no Vivado.

    soc:                       # the supplied component; every key is optional
      memory_kb: 32            # local block RAM for code and data: 8, 16, 32, 64 or 128
      uart_baud: 115200        # a UART Lite rate whose divisor at 100 MHz is within 2 % (UART_BAUDS)
      gpio_out_bits: 16        # output GPIO, channel 1: 1 to 32
      gpio2_out_bits: 0        # output GPIO, channel 2: 0 (absent) to 32
      gpio_in_bits: 0          # input GPIO: 0 (absent) to 32
      timer: true              # an AXI timer with its interrupt
    firmware:
      sources: [designs/x/fw/*.S, designs/x/fw/*.c]
      linker_script: designs/x/fw/link.ld        # optional: the supplied default (flow.softcpu.config.linker_script) otherwise
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

MODULE = "fda_mbv_soc"                 # the module a design instantiates, once
CLOCK_HZ = 100_000_000                 # the clock the component is built for (the design must give it this clock)
RESET_VECTOR = 0x00000000
MODEL_CPI = 3                          # clocks per instruction of the behavioural model (model/fda_mbv_model.sv), not of the core
ISA_MARCH, ISA_MABI = "rv32im_zicsr", "ilp32"      # must match the core: multiply/divide on, no compressed (mbv_soc.tcl)
PARTS = ("xc7a100tcsg324-1",)          # the parts the component has been built for; others are refused, not guessed
MEMORY_KB = (8, 16, 32, 64, 128)
# axi_uartlite C_BAUDRATE choices whose 16x divisor at 100 MHz is within 2 % of the asked rate (see baud_error)
UART_BAUDS = (9600, 19200, 38400, 57600, 115200, 128000, 230400)
DEFAULTS: dict[str, Any] = {"memory_kb": 32, "uart_baud": 115200, "gpio_out_bits": 16, "gpio2_out_bits": 0, "gpio_in_bits": 0,
                            "timer": True}
BASES = {"gpio_out": 0x40000000, "gpio_in": 0x40010000, "uart": 0x40600000, "intc": 0x41200000, "timer": 0x41C00000}
WINDOW = 0x10000
FIRMWARE_KEYS = ("sources", "linker_script")
FIRMWARE_SUFFIXES = (".c", ".S", ".s")
HDL_SUFFIXES = (".sv", ".v", ".vhd", ".vhdl")
#: what the block design and its synthesis are made of: hashed into the SoC cache key and the build stamp
COMPONENT_FILES = ("mbv_soc.tcl", "synth.tcl", "config.py")


class ConfigError(ValueError):
    pass


def baud_error(baud: int, clock_hz: int = CLOCK_HZ) -> float:
    """Relative error of the UART Lite's rate: it counts round(clock / (16 * baud)) clocks for each of 16 samples a bit."""
    return abs(clock_hz / bit_clocks(baud, clock_hz) - baud) / baud


def bit_clocks(baud: int, clock_hz: int = CLOCK_HZ) -> int:
    """Clocks of one serial bit as the UART Lite makes it: 16 samples of a whole number of clocks each."""
    return 16 * max(1, (clock_hz + 8 * baud) // (16 * baud))


def _int(key: str, value: Any, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise ConfigError(f"soc.{key} must be a whole number from {lo} to {hi}, not {value!r}")
    return value


def soc_params(cfg: dict[str, Any], part: str | None = None) -> dict[str, Any] | None:
    """The checked parameters of build.yaml ``soc:`` (defaults filled in), or None when the key is absent."""
    if "soc" not in cfg:
        return None
    soc = cfg["soc"] if cfg["soc"] is not None else {}
    if not isinstance(soc, dict):
        raise ConfigError("soc must be a mapping (an empty one takes every default)")
    unknown = sorted(str(k) for k in soc if k not in DEFAULTS)
    if unknown:
        raise ConfigError(f"soc has unknown key(s) {unknown}; allowed: {sorted(DEFAULTS)}")
    p = {**DEFAULTS, **soc}
    if isinstance(p["memory_kb"], bool) or p["memory_kb"] not in MEMORY_KB:
        raise ConfigError(f"soc.memory_kb must be one of {list(MEMORY_KB)}, not {p['memory_kb']!r}")
    if isinstance(p["uart_baud"], bool) or p["uart_baud"] not in UART_BAUDS:
        raise ConfigError(f"soc.uart_baud must be one of {list(UART_BAUDS)} (within 2 % at {CLOCK_HZ // 10**6} MHz), "
                          f"not {p['uart_baud']!r}")
    _int("gpio_out_bits", p["gpio_out_bits"], 1, 32)
    _int("gpio2_out_bits", p["gpio2_out_bits"], 0, 32)
    _int("gpio_in_bits", p["gpio_in_bits"], 0, 32)
    if not isinstance(p["timer"], bool):
        raise ConfigError(f"soc.timer must be true or false, not {p['timer']!r}")
    part = part if part is not None else cfg.get("part")
    if part is not None and part not in PARTS:
        raise ConfigError(f"soc: the component has only been built for {list(PARTS)}, not {part!r}")
    return p


def irqs(p: dict[str, Any]) -> dict[str, int]:
    """Interrupt controller inputs, in the order mbv_soc.tcl wires them: the bit number in ISR, IER and IAR."""
    names = (["timer"] if p["timer"] else []) + ["uart"]
    return {n: i for i, n in enumerate(names)}


def blocks(p: dict[str, Any]) -> list[tuple[str, int]]:
    """(block, base address) of every AXI peripheral present."""
    present = {"gpio_out": True, "gpio_in": p["gpio_in_bits"] > 0, "uart": True, "intc": True, "timer": p["timer"]}
    return [(n, b) for n, b in BASES.items() if present[n]]


def _ports(p: dict[str, Any]) -> list[tuple[str, str, int]]:
    ports = [("input", "clk", 1), ("input", "ext_resetn", 1), ("input", "uart_rxd", 1), ("output", "uart_txd", 1),
             ("output", "gpio_o", p["gpio_out_bits"])]
    if p["gpio2_out_bits"]:
        ports.append(("output", "gpio2_o", p["gpio2_out_bits"]))
    if p["gpio_in_bits"]:
        ports.append(("input", "gpio_i", p["gpio_in_bits"]))
    return ports


def stub_sv(p: dict[str, Any]) -> str:
    """The black box a design instantiates. The netlist (synth.tcl) fills it after synthesis."""
    decl = []
    for d, n, w in _ports(p):
        vec = f"[{w - 1}:0] " if n.startswith("gpio") else ""
        decl.append(f"  {d:<6} wire {vec}{n}")
    return (f"// generated by flow/softcpu from build.yaml soc: the supplied MicroBlaze V system (docs/softcpu.md). Do not edit.\n"
            "/* verilator lint_off UNUSEDSIGNAL */\n/* verilator lint_off UNDRIVEN */\n"
            f"(* black_box *)\nmodule {MODULE} (\n" + ",\n".join(decl) + "\n);\nendmodule\n"
            "/* verilator lint_on UNDRIVEN */\n/* verilator lint_on UNUSEDSIGNAL */\n")


def params_tcl(p: dict[str, Any]) -> str:
    """Variables for mbv_soc.tcl. Only numbers from checked parameters reach Tcl."""
    lines = ["# generated by flow/softcpu from build.yaml soc", f"set soc_clock_hz {CLOCK_HZ}",
             f"set soc_memory_kb {p['memory_kb']}", f"set soc_uart_baud {p['uart_baud']}",
             f"set soc_gpio_out_bits {p['gpio_out_bits']}", f"set soc_gpio2_out_bits {p['gpio2_out_bits']}",
             f"set soc_gpio_in_bits {p['gpio_in_bits']}", f"set soc_timer {int(p['timer'])}"]
    lines += [f"set soc_base_{n} 0x{b:08X}" for n, b in BASES.items()]
    return "\n".join(lines) + "\n"


def header_h(p: dict[str, Any]) -> str:
    out = ["/* generated by flow/softcpu from build.yaml soc, the same values as the hardware. Do not edit. */",
           "#ifndef FDA_SOC_H", "#define FDA_SOC_H", "",
           f"#define FDA_SOC_CLOCK_HZ     {CLOCK_HZ}u", f"#define FDA_SOC_MEMORY_BYTES {p['memory_kb'] * 1024}u",
           f"#define FDA_SOC_RESET_VECTOR 0x{RESET_VECTOR:08X}u", f"#define FDA_SOC_UART_BAUD    {p['uart_baud']}u",
           f"#define FDA_GPIO_OUT_BITS    {p['gpio_out_bits']}", f"#define FDA_GPIO2_OUT_BITS   {p['gpio2_out_bits']}",
           f"#define FDA_GPIO_IN_BITS     {p['gpio_in_bits']}", f"#define FDA_HAS_TIMER        {int(p['timer'])}", ""]
    out += [f"#define FDA_{n.upper()}_BASE".ljust(29) + f"0x{b:08X}u" for n, b in blocks(p)]
    out += [""] + [f"#define FDA_IRQ_{n.upper()}".ljust(29) + f"{i}u" for n, i in irqs(p).items()]
    return "\n".join(out + ["", "#endif", ""])


def linker_script(p: dict[str, Any]) -> str:
    """The supplied default linker script: everything in the block RAM, .text.start at the reset vector, no note sections, and a
    pristine load copy of .data (the block RAM keeps what the program wrote, so a reset must not find the old values)."""
    return (f"""/* generated by flow/softcpu: {p['memory_kb']} KB of block RAM at 0 (instruction and data). The start-up code must copy
   _data_load to _data.._edata and zero _bss.._ebss on every reset, and put _start in .text.start. */
ENTRY(_start)
MEMORY {{ ram (rwx) : ORIGIN = 0x{RESET_VECTOR:08X}, LENGTH = {p['memory_kb']}K }}
SECTIONS {{
  /DISCARD/ : {{ *(.note*) }}     /* a build-ID note would be placed at the reset vector */
  .text   : {{ KEEP(*(.text.start)) *(.text*) }} > ram
  .rodata : ALIGN(4) {{ *(.rodata*) *(.srodata*) . = ALIGN(4); _data_load = .; }} > ram
  .data   _data_load + SIZEOF(.data) : AT(_data_load) {{ _data = .; *(.data*) *(.sdata*) . = ALIGN(4); _edata = .; }} > ram
  .bss    : ALIGN(4) {{ _bss = .; *(.bss*) *(.sbss*) *(COMMON) . = ALIGN(4); _ebss = .; }} > ram
  _stack_top = ORIGIN(ram) + LENGTH(ram);
  ASSERT(_start == ORIGIN(ram), "_start is not at the reset vector")
  ASSERT(_ebss + 2048 <= _stack_top, "less than 2 KB left for the stack")
}}
""")


def sheet_md(p: dict[str, Any]) -> str:
    """The interface sheet a firmware writer needs, from the same values as the hardware."""
    q = irqs(p)
    rows = [f"| 0x{RESET_VECTOR:08X} | {p['memory_kb']} KB block RAM (instructions and data) |  |"]
    what = {"gpio_out": f"AXI GPIO, outputs: channel 1 data at +0x0 ({p['gpio_out_bits']} bits)"
            + (f", channel 2 data at +0x8 ({p['gpio2_out_bits']} bits)" if p["gpio2_out_bits"] else ""),
            "gpio_in": f"AXI GPIO, inputs: data at +0x0 ({p['gpio_in_bits']} bits)",
            "uart": f"AXI UART Lite, {p['uart_baud']} baud 8N1, 16-byte FIFOs: RX +0x0, TX +0x4, STAT +0x8, CTRL +0xC",
            "intc": "AXI interrupt controller: ISR +0x0, IER +0x8, IAR +0xC, MER +0x1C",
            "timer": "AXI timer: TCSR0 +0x0, TLR0 +0x4, TCR0 +0x8, TCSR1 +0x10, TLR1 +0x14, TCR1 +0x18"}
    irq = {"uart": "UART Lite (edge: receive FIFO no longer empty, or transmit FIFO empty)", "timer": "AXI timer (level)"}
    rows += [f"| 0x{b:08X} | {what[n]} | {q[n] if n in q else ''} |" for n, b in blocks(p)]
    baud, bit = p["uart_baud"], bit_clocks(p["uart_baud"])
    rate = CLOCK_HZ / bit
    ports = "\n".join(f"| `{n}` | {d} | {w} |" for d, n, w in _ports(p))
    return f"""# Interface sheet of the supplied processor system

Generated from build.yaml `soc:` with the values the hardware is built from. The Designer chose them: where the requirements ask for another value (the baud rate, a
width), the requirements hold and the design is wrong.

* Processor: MicroBlaze V, `-march={ISA_MARCH} -mabi={ISA_MABI}` (multiply and divide; no compressed instructions, no floating point).
* Clock: {CLOCK_HZ} Hz on `clk`. Reset: `ext_resetn`, active low, synchronised inside. Reset vector: 0x{RESET_VECTOR:08X}.
* Interrupts: one machine external interrupt (mie bit 11) from the interrupt controller; the input number is the bit in ISR, IER and IAR.
* Memory: {p['memory_kb'] * 1024} bytes. It keeps its contents over a reset.
* Serial bit: {bit} clocks a bit ({bit * 1e9 / CLOCK_HZ:.0f} ns), so {rate:.1f} baud, {100 * (rate / baud - 1):+.2f} % from {baud}. The exact bit at {baud} baud would be {CLOCK_HZ / baud:.2f} clocks: edges
  move away from that grid by {abs(bit - CLOCK_HZ / baud):.2f} clocks a bit, {10 * abs(bit - CLOCK_HZ / baud):.1f} over a 10-bit character. The receiver takes 16 samples a bit, one every {bit // 16} clocks.
* Program time: in the agent's own simulation (the behavioural model) every instruction takes {MODEL_CPI} clocks, a fixed figure that is not the core's. The exact
  clock at which the program changes an output is therefore not the hardware's.
* Not there: caches, a debug module. What an access to an unmapped address does has not been tested.

| Base address | Block | Interrupt input |
|---|---|---|
""" + "\n".join(rows) + f"""

## Module `{MODULE}`

| Port | Direction | Width |
|---|---|---|
{ports}
"""


def soc_key(p: dict[str, Any], part: str, vivado: str) -> str:
    """What a synthesised checkpoint depends on: parameters, part, the Vivado binary and the component's files."""
    h = hashlib.sha256()
    h.update(json.dumps({"params": p, "part": part, "vivado": vivado}, sort_keys=True).encode())
    for name in COMPONENT_FILES:
        h.update(name.encode() + b"\0" + (HERE / name).read_bytes() + b"\0")
    return h.hexdigest()[:16]


def firmware_files(cfg: dict[str, Any], root: Path = ROOT) -> tuple[list[Path], Path | None] | None:
    """(sources, linker script or None) of build.yaml ``firmware:``, checked: inside the repository, known suffixes. None
    when the key is absent. Raises ConfigError."""
    if "firmware" not in cfg:
        return None
    fw = cfg["firmware"]
    if not isinstance(fw, dict):
        raise ConfigError("firmware must be a mapping with 'sources' and optionally 'linker_script'")
    unknown = sorted(str(k) for k in fw if k not in FIRMWARE_KEYS)
    if unknown:
        raise ConfigError(f"firmware has unknown key(s) {unknown}; allowed: {list(FIRMWARE_KEYS)}")
    pats = fw.get("sources")
    if not isinstance(pats, list) or not pats:
        raise ConfigError("firmware.sources must be a non-empty list")
    srcs: list[Path] = []
    for pat in pats:
        srcs += expand_inside(pat, root, "firmware.sources")
    bad = [f.name for f in srcs if f.suffix not in FIRMWARE_SUFFIXES]
    if bad:
        raise ConfigError(f"firmware.sources: only {list(FIRMWARE_SUFFIXES)} files are compiled, not {bad}")
    ld = None
    if fw.get("linker_script") is not None:
        hits = expand_inside(fw["linker_script"], root, "firmware.linker_script")
        if len(hits) != 1:
            raise ConfigError("firmware.linker_script must name one file")
        ld = hits[0]
    return srcs, ld


def expand_inside(pat: Any, root: Path, key: str) -> list[Path]:
    """The files of one repo-relative pattern; every one must resolve inside ``root`` and have a plain name."""
    if not isinstance(pat, str) or not pat or pat.startswith("/") or ".." in Path(pat).parts or "\x00" in pat:
        raise ConfigError(f"{key}: {pat!r} must be a repo-relative path without '..'")
    hits = sorted(root.glob(pat))
    if not hits:
        raise ConfigError(f"{key}: no file matches {pat}")
    for f in hits:
        if root.resolve() not in f.resolve().parents:
            raise ConfigError(f"{key}: {pat} resolves outside the repository")
        if any(c in str(f) for c in '{}[]$"\\;\n'):
            raise ConfigError(f"{key}: {f.name!r} has a character that may not be in a file name here")
    return hits


def check(cfg: dict[str, Any], root: Path = ROOT, part: str | None = None) -> tuple[dict[str, Any] | None, Any]:
    """Both keys together: (soc parameters, firmware files). firmware without soc is refused: it has no processor to run on."""
    p = soc_params(cfg, part)
    fw = firmware_files(cfg, root)
    if fw is not None and p is None:
        raise ConfigError("firmware: needs soc: (the program runs on the supplied processor)")
    return p, fw
