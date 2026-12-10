#!/usr/bin/env python3
"""The clock source property of an out-of-context run (brief 271).

An out-of-context run has no clock buffer: the clock port is an unbuffered net. In a real design the free-running clock goes through a global buffer
(BUFG), and a clock gated by a BUFGCE sits behind it, so the gated clock arrives about 2 ns later than the clock that reaches the parent's own registers.
Without the buffer, a block-alone run cannot see that: a path from a register on the gated clock into logic on the free-running clock looks as if both clocks
arrive together. Brief 271 measured it on a LayerNorm block (the block alone passed; the whole engine with the buffer modelled missed 50 MHz). AMD's method for
a block that will sit inside a larger design is the ``HD.CLK_SRC`` property on the clock port (UG905), which tells the out-of-context run which global buffer
drives it, so the tool times the insertion delay.

    python3 flow/ooc_clock_src.py <part>     # print the site for a part, or "none"

``site(part)`` gives the property value (BUFGCTRL_X0Y16 for a 7-series or Zynq-7000 part: the site AMD's method and the brief 271 runs used; every 7-series device
has BUFGCTRL_X0Y0 to X0Y31; BUFGCE_X0Y24 for the Kria K26, brief 289: before it the K26 had no entry, so no buffer was modelled and its insertion read 0.04 ns against
1.8 ns on the 7-series; the K26 has BUFGCE_X0Y0 to X0Y95 and the four sites tried gave 2.2 to 3.0 ns), and ``None`` for a part it was not measured on (the run then keeps no buffer, as before). The environment variable
``FDA_OOC_CLK_SRC`` overrides it: a site name, or ``none`` to turn the property off (the old behaviour, for a before and after comparison).

Brief 274 adds the boundary delays. A block-alone run leaves its ports unconstrained, so a path from a register on a gated clock to an output port was never timed
against ``clk`` and the skew stayed invisible. ``io_fraction()`` gives the default budget (0.25 of the clock period, both ways); the flows (``flow/ipchar.tcl``, ``flow/arith_pareto.py``) set
``set_input_delay`` and ``set_output_delay`` relative to ``clk`` on every port but the clock. ``FDA_OOC_IO_DELAY_FRAC`` sets the fraction; ``0`` or ``none`` turns the
constraints off. Brief 276 changes what they are measured from: ``io_reference()`` (``FDA_OOC_IO_REF``) is ``insertion`` by default, a virtual clock whose source latency is the
block's own clock insertion (``flow/ooc_boundary.tcl``), because a parent's flip-flop sees the same clock arrival; ``clk`` is brief 274's behaviour. Brief 306 adds an opt-in per-port override: ``pad_ports()`` lists the ports that face a real pad (``FDA_OOC_PAD_PORTS``, or ``characterisation.pad_ports`` in a block's ``ip.yaml``), and
``flow/pad_charge.py`` gives each an absolute slow-corner delay in place of the period fraction. With no pad port nothing changes. Board tops (``flow/build.tcl``) never use them: their ports are real pins with the board's own constraints.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

try:
    from flow import fmax_cap
except ImportError:                                   # run as a script
    import fmax_cap                                   # type: ignore[no-redef]

#: families (flow/fmax_cap.py keys) the site was measured on
SITES = {"a7": "BUFGCTRL_X0Y16", "z7": "BUFGCTRL_X0Y16", "k26": "BUFGCE_X0Y24"}
ENV = "FDA_OOC_CLK_SRC"
ENV_IO = "FDA_OOC_IO_DELAY_FRAC"
ENV_REF = "FDA_OOC_IO_REF"
ENV_PAD = "FDA_OOC_PAD_PORTS"
#: brief 276: what the boundary delays are measured from. "insertion": a virtual clock with the block's own clock insertion as source latency (default);
#: "clk": the port clock itself, no insertion (brief 274's behaviour); a number: that many ns of source latency.
DEFAULT_IO_REF = "insertion"
#: share of the clock period given to the parent design on each side of a block-alone run: the input delay is the time the parent logic takes before the port, the
#: output delay the time it needs after it (routing, a little logic, setup). A quarter leaves the block three quarters of the period.
DEFAULT_IO_FRACTION = 0.25


def site(part: str) -> str | None:
    """The ``HD.CLK_SRC`` value for an out-of-context run of ``part``, or None (no property)."""
    v = os.environ.get(ENV)
    if v is not None and v.strip():
        return None if v.strip().lower() == "none" else v.strip()
    return SITES.get(fmax_cap.family(part) or "")


def tcl_set(port_expr: str, site_var: str = "clk_src") -> str:
    """Tcl lines that set the property on the clock port after synthesis, when the site variable is not empty. A refused value is logged, not fatal."""
    return (f'if {{${site_var} ne ""}} {{\n'
            f'    if {{[catch {{set_property HD.CLK_SRC ${site_var} {port_expr}}} cs_err]}} {{ puts "ooc clock source: $cs_err" }}\n'
            f'}}')


def io_fraction() -> float:
    """The boundary budget of a block-alone out-of-context run as a fraction of the clock period; 0.0 means no boundary constraints."""
    v = os.environ.get(ENV_IO)
    if v is None or not v.strip():
        return DEFAULT_IO_FRACTION
    if v.strip().lower() == "none":
        return 0.0
    f = float(v)
    if not 0.0 <= f < 1.0:
        raise ValueError(f"{ENV_IO} must be from 0 up to (not including) 1, got {v}")
    return f


def io_reference() -> str:
    """Brief 276: the reference of the boundary delays: "insertion" (default), "clk" (brief 274's behaviour) or a latency in ns as text."""
    v = os.environ.get(ENV_REF)
    if v is None or not v.strip():
        return DEFAULT_IO_REF
    v = v.strip().lower()
    if v in ("insertion", "clk"):
        return v
    f = float(v)                                    # ValueError for anything else
    if f < 0:
        raise ValueError(f"{ENV_REF} must be insertion, clk or a latency of 0 ns or more, got {v}")
    return repr(f)


def pad_ports(listed: list[str] | None = None) -> list[str]:
    """Brief 306: the pad-facing ports of a block-alone run, as ``<port>=<in|out>:<iostandard>:<drive|->:<slew|->:<packed|unpacked>`` settings (flow/pad_charge.py ``pad_spec``).

    ``FDA_OOC_PAD_PORTS`` (comma separated; ``none`` for no pad port) overrides ``listed``, the block's ``characterisation.pad_ports``. Empty by default: the period fraction applies to every port.
    """
    v = os.environ.get(ENV_PAD)
    if v is not None and v.strip():
        return [] if v.strip().lower() == "none" else [x.strip() for x in v.split(",") if x.strip()]
    return list(listed or [])


def tcl_boundary_file() -> str:
    """The shared Tcl proc (``ooc_boundary``) the flows source after synthesis."""
    return str(Path(__file__).resolve().with_name("ooc_boundary.tcl"))


if __name__ == "__main__":
    print(site(sys.argv[1]) or "none")
