#!/usr/bin/env python3
"""Write the fixtures of this folder as designs the flow can build: ``make_designs.py <repository> [--told] [name ...]`` makes ``designs/x515_<name>_f`` (the planted fault) and
``designs/x515_<name>_t`` (its clean twin) there. ``--told``: spec.yaml also says what only the customer or a data sheet knows (``INTERFACES``). flow/tests/test_515_pin_checks.py uses it."""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
JB = {1: "D14", 2: "F16", 3: "G16", 4: "H14", 7: "E16", 8: "F13", 9: "G13", 10: "H16"}      # Pmod JB of the Nexys A7
#: per fixture: the connector pins, (port, direction, what the specification says of it). An asynchronous or slow port is marked so, as the kept designs do
PORTS = {
    "rd_async": [("adc_cs_n", "out", "chip select of the converter"), ("adc_sclk", "out", "serial clock of the converter"), ("adc_sdata", "in", "serial data from the converter")],
    "rd_deep_sync": [("dev_cs_n", "out", "chip select"), ("dev_clk", "out", "serial clock"), ("dev_di", "out", "serial data to the device"), ("dev_do", "in", "serial data from the device")],
    "rd_undeclared": [("conv", "out", "frame signal of the converter"), ("bit_clk", "out", "bit clock of the converter"), ("bit_in", "in", "serial data from the converter")],
    "rd_edge": [("ss_n", "out", "chip select of the converter"), ("sck", "out", "serial clock, SPI mode 1"), ("so", "in", "serial data from the converter")],
    "od_sda": [("bus_scl", "inout", "I2C clock, open drain, pulled up on the board"), ("bus_sda", "inout", "I2C data, open drain, pulled up on the board")],
    "od_buffer": [("busy_line", "inout", "shared busy line, open drain, pulled up on the board")],
    "clk_decode": [("sr_sclk", "out", "serial clock of the shift register"), ("sr_data", "out", "serial data"), ("sr_latch", "out", "latch of the shift register")],
    "cs_decode": [("dac_cs_n", "out", "chip select of the converter"), ("dac_sclk", "out", "serial clock"), ("dac_mosi", "out", "serial data")],
    "bus_mixed": [("par_d[0]", "out", "data"), ("par_d[1]", "out", "data"), ("par_d[2]", "out", "data"), ("par_d[3]", "out", "data"), ("par_wr", "out", "write strobe")],
    "io_std": [("beat", "out", "a slow beat")],
}
#: what the device's data sheet says, asked for by name when it is missing
INTERFACES = {
    "rd_async": ("adc_sdata", "adc_sclk", "adc_cs_n", "falling", 40.0), "rd_deep_sync": ("dev_do", "dev_clk", "dev_cs_n", "falling", 15.0),
    "rd_undeclared": ("bit_in", "bit_clk", "conv", "falling", 12.0), "rd_edge": ("so", "sck", "ss_n", "rising", 30.0),
}


def expand(text: str, fault: bool) -> str:
    """The text with ``ifdef FAULT`` resolved."""
    return re.sub(r"`ifdef FAULT\n(.*?)`else\n(.*?)`endif\n", lambda m: m.group(1 if fault else 2), re.sub(r"(`ifdef FAULT\n(?:(?!`else|`endif).)*?)`endif\n", r"\1`else\n`endif\n", text, flags=re.S), flags=re.S)


def interface(name: str) -> str:
    port, clock, select, edge, tco = INTERFACES[name]
    return (f"io_interfaces:\n  - name: {name}\n    kind: sampled_read\n    direction: in\n    ports: [{port}]\n    clock_port: {clock}\n    select_port: {select}\n    launch_edge: {edge}\n"
            f"    first_bit: {'clock' if name == 'rd_edge' else 'select'}\n    data_sheet: {{tco_max_ns: {tco}, trace_ns: 1.0}}\n")


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--told"]
    told, repo, names = "--told" in sys.argv, Path(args[0]), args[1:]
    for f in sorted((HERE / "rtl").glob("*.sv")):
        name = f.stem
        if names and name not in names:
            continue
        pins = dict(zip([p for p, _, _ in PORTS[name]], JB))
        for kind in "ft":
            d = repo / "designs" / f"x515_{name}_{kind}"
            (d / "rtl").mkdir(parents=True, exist_ok=True)
            (d / "rtl" / "pins_top.sv").write_text(expand(f.read_text(), kind == "f"))
            x = ["set_property -dict { PACKAGE_PIN E3 IOSTANDARD LVCMOS33 } [get_ports { CLK100MHZ }]", "set_property -dict { PACKAGE_PIN C12 IOSTANDARD LVCMOS33 } [get_ports { CPU_RESETN }]"]
            x += [f"set_property -dict {{ PACKAGE_PIN {p} IOSTANDARD LVCMOS33 }} [get_ports {{ LED[{i}] }}]" for i, p in enumerate(("H17", "K15", "J13", "N14"))]
            std = "LVCMOS18" if name == "io_std" and kind == "f" else "LVCMOS33"
            x += [f"set_property -dict {{ PACKAGE_PIN {JB[n]} IOSTANDARD {std} }} [get_ports {{ {p} }}]" for p, n in pins.items()]
            x += ["create_clock -name sys_clk -period 10.000 [get_ports { CLK100MHZ }]"]
            timed = name == "rd_undeclared"
            if timed:
                x += ["# the converter's data as if the board clock timed it: data valid 4 to 5 ns after the clock", "set_input_delay -clock sys_clk -max 5.000 [get_ports { bit_in }]",
                      "# the same, at the least", "set_input_delay -clock sys_clk -min 4.000 [get_ports { bit_in }]"]
            (d / "design.xdc").write_text("\n".join(x) + "\n")
            (d / "build.yaml").write_text(f"top: pins_top\npart: xc7a100tcsg324-1\nboard: nexys_a7_100t\nsources:\n  - shell/rtl/reset_sync.sv\n  - shell/rtl/sync2.sv\n"
                                          f"  - designs/{d.name}/rtl/*.sv\nconstraints:\n  - designs/{d.name}/design.xdc\ngenerics: {{}}\n")
            (d / "architecture.yaml").write_text(
                "schema: fpga-design-agent/architecture/v1\nblocks:\n  - {name: pins_top, function: fixture}\ninterfaces: []\npredicted_resources: {lut: [0, 200], ff: [0, 200], bram_tile: [0, 0], "
                "dsp: [0, 0]}\nclock_domains:\n  - {name: sys, clock: CLK100MHZ, freq_mhz: 100}\nreset:\n  synchronisers: [reset_sync]\ncrossings:\n"
                "  - {from: async, to: sys, signal: CPU_RESETN, primitive: reset_sync}\n")
            bus = name == "bus_mixed"
            ports = [("par_d", "out", "data", 4, "[JB1, JB2, JB3, JB4]"), ("par_wr", "out", "write strobe", 1, "[JB7]")] if bus else [(p, dr, t, 1, f"[JB{pins[p]}]") for p, dr, t in PORTS[name]]
            (d / "spec.yaml").write_text(
                f"schema: fpga-design-agent/spec/v0\nname: {d.name}\nboard: nexys_a7_100t\npart: xc7a100tcsg324-1\ntop: pins_top\nclocks:\n  - {{name: sys_clk, port: CLK100MHZ, freq_mhz: 100}}\n"
                "reset: {port: CPU_RESETN, polarity: active_low, asynchronous_input: true}\nports:\n  - {name: CPU_RESETN, dir: in, width: 1, async: true, reason: reset button}\n"
                + "".join(f"  - {{name: {p}, dir: {dr}, width: {w}, pins: {q}, note: \"{t}\"" + ("" if timed and dr == "in" else f", async: true, reason: slow serial part") + "}\n" for p, dr, t, w, q in ports)
                + (interface(name) if told and name in INTERFACES else ""))
            print(d.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
