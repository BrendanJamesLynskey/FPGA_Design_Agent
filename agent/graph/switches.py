"""Brief 396: the behaviours of the independent check. Each is **on** unless named in ``--switch-off NAME`` (``Config.checks_off``), so that any
one can be taken out alone (docs/independent_check.md)."""

from __future__ import annotations

from typing import Any

SWITCHES = {
    "set_aside": "a judge test that is still the only failure after one repair leaves the gate as an open finding (--judge on only)",
    "bench_first": "a failing check that the bench read calls invented goes to the Verifier alone first (--judge on only)",
    "answers_free": "a clarify visit that only waits on answers just given, or that stops to wait for them, is not charged as a failed visit",
    "omission": "what a must-have statement names (port, register) exists in the specification and the elaborated design",
    "record": "the requirements record: nice-to-have, exclusions, invented defaults and tolerances, readings a role chose",
    "vacuous_bench": "a bench in which no test can fail stops stage 2",
    "bench_change": "brief 467: a bench changed after it had run is compared with the one that ran, and a requirement it checks less reads \"partly checked\"",
    "answers_kept": "brief 440: the customer's answers are kept by the harness, put back into spec.yaml after every write and not asked twice",
}


def on(cfg: Any, name: str) -> bool:
    if name not in SWITCHES:
        raise KeyError(name)
    return name not in tuple(getattr(cfg, "checks_off", ()) or ())


def parse(value: Any) -> tuple[str, ...]:
    """The switched-off names from the command line's list, or from a run's config.json (a printed tuple)."""
    if not value or value in ("None", "()"):
        return ()
    if isinstance(value, str):
        value = value.strip("()[] ").split(",")
    names = tuple(sorted({str(x).strip().strip("'\"") for x in value} - {""}))
    bad = [n for n in names if n not in SWITCHES]
    if bad:
        raise ValueError(f"unknown switch {', '.join(bad)}; switches are {', '.join(SWITCHES)}")
    return names
