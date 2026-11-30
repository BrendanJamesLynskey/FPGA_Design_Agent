"""Brief 248: the three designs of the pblock experiment, their out-of-context sources, and the fast-path cell patterns (from each design's own
latency-path definition, never from a timing report). Paths are relative to the repo root."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PART = "xck26-sfvc784-2LV-c"
CLOCK_NS = 6.2061          # the 10G core's user clock, 161.1328125 MHz: the committed clock of results/b110/ooc and results/b119/ooc
HERE = Path(__file__).resolve().parent

B110 = ROOT / "designs" / "b110_itch_ouch" / "rtl"
B96 = ROOT / "designs" / "b96_kr260_10g" / "rtl"


def b110_sources(wd: Path) -> list[str]:
    import importlib
    m = importlib.import_module("designs.b110_itch_ouch.ooc.ooc")
    (wd / "ooc_wrap.sv").write_text(m.wrap_text(4, 0, 0, 0))                      # the committed wrapper at the committed generics (N_INST 4)
    return [str(B110 / f) for f in m.FILES] + [str(wd / "ooc_wrap.sv")]


def b119_sources(wd: Path) -> list[str]:
    import importlib
    m = importlib.import_module("designs.b119_tcp_fast.ooc.ooc")
    (wd / "ooc_wrap.sv").write_text(m.wrap_text())
    return [str(f) for f in m.FILES] + [str(wd / "ooc_wrap.sv")]


def b96_sources(wd: Path) -> list[str]:
    return [str(B96 / f) for f in ("b96_pkg.sv", "pcs_rx.sv", "pcs_tx.sv", "mac64_rx.sv", "mac64_tx.sv", "trade64.sv", "frame_src.sv", "tx_path.sv",
                                   "rx_path_legacy.sv")] + [str(HERE / "b96_fast_wrap.sv")]


DESIGNS = {
    "b96_kr260_10g": {
        "top": "b96_fast_wrap", "sources": b96_sources, "clocks": [("rx_clk", CLOCK_NS), ("tx_clk", CLOCK_NS)],
        # the RX-to-TX chain of latency_stages.yaml (tick_to_trade): receive PCS, MAC, decision (u_rx), the go pulse and event crossings, the order bus, the transmit path
        "cells": ["u_rx/*", "u_p_go/*", "u_p_so/*", "u_p_fe/*", "u_p_or/*", "u_p_pr/*", "u_bus/*", "u_tx/*"],
        "start": "the register that captures the GT word holding the price (wrapper register rx_data)",
        "end": "the transmit word register inside tx_path that drives gt_tx_d (start block of the order frame)",
    },
    "b110_itch_ouch": {
        "top": "ooc_wrap", "sources": b110_sources, "clocks": [("clk", CLOCK_NS)],
        # M2's path: last byte of the triggering message -> first word of the order frame: MoldUDP64 receive, ITCH decode, book, risk, OUCH Enter builder
        "cells": ["u_dut/u_mold/*", "u_dut/u_dec/*", "u_dut/u_book/*", "u_dut/u_risk/*", "u_dut/u_ouch/*"],
        "start": "the wrapper's registered payload stream (s_d, s_v) entering mold_rx",
        "end": "the OUCH order frame's first word register in ouch_enter (o_d)",
    },
    "b119_tcp_fast": {
        "top": "ooc_wrap", "sources": b119_sources, "clocks": [("clk", CLOCK_NS)],
        # M1-M3's path: go presented -> first byte -> last byte of the segment (OUCH frame builder behind the TCP template)
        "cells": ["u_dut/*"],
        "start": "the go register (and the registered order fields) entering tcp_fast",
        "end": "the segment byte register at tcp_fast's output",
    },
}
