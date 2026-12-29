"""Brief 407: switches of the simulated customer (``--customer NAME``, ``Config.customer``; docs/simulated_customer.md). Since brief 472 ``quote_mend``
and a second asking after a refused quote are on by default; ``as_before`` takes both out, for repeating a run from before."""

from __future__ import annotations

from typing import Any

SWITCHES = {
    "as_before": "one asking and the quote check from before brief 472, a refused answer recorded as not specified (name quote_mend too to repeat a run that did)",
    "quote_mend": "on by default: the quote check also takes a quote given as a list, places joined by a slash, and a short part that is a whole line of the file",
    "partial": "the customer may answer the part its file settles and name the part it does not (needs the prompt graph/interview/oracle_partial)",
}


def on(cfg: Any, name: str) -> bool:
    if name not in SWITCHES:
        raise KeyError(name)
    return name in tuple(getattr(cfg, "customer", ()) or ())


def parse(value: Any) -> tuple[str, ...]:
    """The names from the command line's list, or from a run's config.json (a printed tuple)."""
    if not value or value in ("None", "()"):
        return ()
    if isinstance(value, str):
        value = value.strip("()[] ").split(",")
    names = tuple(sorted({str(x).strip().strip("'\"") for x in value} - {""}))
    bad = [n for n in names if n not in SWITCHES]
    if bad:
        raise ValueError(f"unknown customer switch {', '.join(bad)}; switches are {', '.join(SWITCHES)}")
    return names
