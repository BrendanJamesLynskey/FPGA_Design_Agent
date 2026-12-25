"""Brief 407: mends of the simulated customer. Each is **off** unless named in ``--customer NAME`` (``Config.customer``), so that a run without the
flag asks and accepts exactly as before and stays comparable with the recorded rounds (docs/simulated_customer.md)."""

from __future__ import annotations

from typing import Any

SWITCHES = {
    "quote_mend": "the quote check also takes a quote given as a list, places joined by a slash, and a short part that is a whole line of the file",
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
