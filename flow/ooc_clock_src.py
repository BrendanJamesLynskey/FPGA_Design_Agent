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
has BUFGCTRL_X0Y0 to X0Y31), and ``None`` for a part it was not measured on (the run then keeps no buffer, as before). The environment variable
``FDA_OOC_CLK_SRC`` overrides it: a site name, or ``none`` to turn the property off (the old behaviour, for a before and after comparison).
"""
from __future__ import annotations

import os
import sys

try:
    from flow import fmax_cap
except ImportError:                                   # run as a script
    import fmax_cap                                   # type: ignore[no-redef]

#: families (flow/fmax_cap.py keys) the site was measured on
SITES = {"a7": "BUFGCTRL_X0Y16", "z7": "BUFGCTRL_X0Y16"}
ENV = "FDA_OOC_CLK_SRC"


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


if __name__ == "__main__":
    print(site(sys.argv[1]) or "none")
