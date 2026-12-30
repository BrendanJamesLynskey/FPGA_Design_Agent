#!/usr/bin/env python3
"""Write the edge fixtures of this folder as designs the flow can build: ``make_designs.py <repository> [name ...]`` makes ``designs/x500_<name>_f`` (the planted fault)
and ``designs/x500_<name>_t`` (its clean twin) there; ``--more`` first: the single designs of ``more/`` instead. Used to run the whole flow on them; flow/tests/test_500_edge_checks.py reads the RTL directly."""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {"CLK100MHZ": "E3", "CPU_RESETN": "C12", "JB1": "D14", "JB2": "F16", "JB3": "G16", "JB4": "H14",
        "LED[0]": "H17", "LED[1]": "K15", "LED[2]": "J13", "LED[3]": "N14"}
#: per fixture, the constraints of the connector pins it uses. in_*: nothing on the connector has a timing relation to the board clock. rst_*: CLK_B is the other
#: clock, JB1 and JB2 are timed by it, JB4 is asynchronous. An asynchronous pin is marked in spec.yaml: the flow writes its false path
CLK_B = ("create_clock -name clk_b -period 13.700 [get_ports {CLK_B}]\nset_property CLOCK_DEDICATED_ROUTE FALSE [get_nets -of_objects [get_ports {CLK_B}]]\n")
TIMED = ("# timed by the sender's clock: tCO max 5 ns, min 1 ns, trace 0.5 ns (data sheet)\nset_input_delay -clock clk_b -max 5.500 [get_ports {%s}]\n"
         "# tCO min 1 ns, trace 0.5 ns (data sheet)\nset_input_delay -clock clk_b -min 1.500 [get_ports {%s}]\n")
FIFO = "set_max_delay -datapath_only 10.000 -from [get_cells {wg_reg[*]}] -to [get_cells {wg1_reg[*]}]\nset_max_delay -datapath_only 10.000 -from [get_cells {rg_reg[*]}] -to [get_cells {rg1_reg[*]}]\n"


def expand(text: str, fault: bool) -> str:
    """The text with ``ifdef FAULT`` resolved."""
    return re.sub(r"`ifdef FAULT\n(.*?)`else\n(.*?)`endif\n", lambda m: m.group(1 if fault else 2), text, flags=re.S)


def used_pins(rtl: str) -> set[int]:
    return {int(i) for i in re.findall(r"\bJB(\d)\b", rtl)}


def xdc(name: str, rtl: str) -> str:
    pins = "".join(f"set_property -dict {{ PACKAGE_PIN {v} IOSTANDARD LVCMOS33 }} [get_ports {{{k}}}]\n" for k, v in PINS.items() if not k.startswith("JB") or int(k[2:]) in used_pins(rtl))
    if name.startswith("rst_"):
        pins = pins.replace("PACKAGE_PIN G16 IOSTANDARD LVCMOS33 } [get_ports {JB3}]", "PACKAGE_PIN G13 IOSTANDARD LVCMOS33 } [get_ports {JB3}]")
        pins += "set_property -dict { PACKAGE_PIN G16 IOSTANDARD LVCMOS33 } [get_ports {CLK_B}]\n"
    used = used_pins(rtl)
    pick = lambda bits: " ".join(f"JB{i}" for i in sorted(used & bits))  # noqa: E731
    extra = "" if name.startswith("in_") else CLK_B + (TIMED % (pick({1, 2}), pick({1, 2})) if used & {1, 2} else "") + (FIFO if name == "rst_fifo" else "")
    if name == "rst_handshake":
        extra += "set_max_delay -datapath_only 13.700 -from [get_cells {data_reg[*]}] -to [get_cells {seen_reg[*]}]\n"
    return pins + "create_clock -name sys_clk -period 10.000 [get_ports {CLK100MHZ}]\n" + extra


def main() -> int:
    more = sys.argv[1] == "--more"
    repo, *names = sys.argv[2 if more else 1:]
    repo = Path(repo)
    for f in sorted((HERE / ("more" if more else "rtl")).glob("*.sv")):
        if names and f.stem not in names:
            continue
        for kind in ("f", "t") if "`ifdef FAULT" in f.read_text() else ("t",):
            d = repo / "designs" / f"x500_{f.stem}_{kind}"
            (d / "rtl").mkdir(parents=True, exist_ok=True)
            (d / "rtl" / "edge_top.sv").write_text(expand(f.read_text(), kind == "f"))
            (d / "design.xdc").write_text(xdc(f.stem, expand(f.read_text(), kind == "f")))
            (d / "build.yaml").write_text(f"top: edge_top\npart: xc7a100tcsg324-1\nboard: nexys_a7_100t\nsources:\n  - shell/rtl/reset_sync.sv\n  - shell/rtl/sync2.sv\n"
                                          f"  - designs/{d.name}/rtl/*.sv\nconstraints:\n  - designs/{d.name}/design.xdc\ngenerics: {{}}\n")
            two = f.stem.startswith("rst_")
            prim = {"rst_xpm_pulse": "xpm_cdc_pulse", "rst_handshake": "handshake_cdc", "rst_fifo": "async_fifo"}.get(f.stem, "pulse_cdc")
            (d / "architecture.yaml").write_text(
                "schema: fpga-design-agent/architecture/v1\nblocks:\n  - {name: edge_top, function: fixture}\ninterfaces: []\npredicted_resources: {lut: [0, 200], ff: [0, 200], bram_tile: [0, 0], dsp: [0, 0]}\nclock_domains:\n  - {name: sys, clock: CLK100MHZ, freq_mhz: 100}\n"
                + ("  - {name: b, clock: CLK_B, freq_mhz: 73}\n" if two else "") + "reset:\n  synchronisers: [reset_sync]\ncrossings:\n"
                "  - {from: async, to: sys, signal: CPU_RESETN, primitive: reset_sync}\n"
                + (f"  - {{from: b, to: sys, signal: events, primitive: {prim}" + (", inline_in: edge_top" if prim != "xpm_cdc_pulse" else "") + ", min_spacing_ns: 200}\n" if two else ""))
            (d / "spec.yaml").write_text(
                f"schema: fpga-design-agent/spec/v0\nname: {d.name}\nboard: nexys_a7_100t\npart: xc7a100tcsg324-1\ntop: edge_top\nclocks:\n  - {{name: sys_clk, port: CLK100MHZ, freq_mhz: 100}}\n"
                + ("  - {name: clk_b, port: CLK_B, freq_mhz: 73}\n" if two else "") + "reset: {port: CPU_RESETN, polarity: active_low, asynchronous_input: true}\nports:\n  - {name: CPU_RESETN, dir: in, width: 1, async: true, reason: reset button}\n"
                + "".join(f"  - {{name: JB{i}, dir: in, width: 1, async: true, reason: from another board}}\n" for i in sorted(used_pins(f.read_text()) & ({4} if two else {1, 2, 3, 4}))))
            print(d.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
