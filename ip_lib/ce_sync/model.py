"""Cycle-accurate golden model of ip_lib/ce_sync, written from the stated behaviour, not from the RTL.

A free-running counter counts 0 .. M-1 and raises the enable in the clock where it is M-1. On a clock edge where the enable is high every stage
loads the value in front of it (stage 0 loads d); otherwise nothing moves. So q changes only on enable edges, and a value is seen at q
(STAGES - 1) enable edges after the edge that sampled it into stage 0.
`step(d)` takes the value of d just before a clock edge and advances the state by that edge; it returns nothing. `q` is the output after the last edge.
Declared figures the tests measure: `latency_range`, `min_stable_clocks`, `min_seen_pulse`.
"""
from __future__ import annotations


class CeSync:
    def __init__(self, stages: int = 2, m: int = 2, init: int = 0):
        assert stages >= 2 and m >= 1
        self.stages, self.m = stages, m
        self.cnt = 0
        self.st = [init] * stages

    @property
    def en(self) -> bool:
        return self.cnt == self.m - 1

    @property
    def q(self) -> int:
        return self.st[-1]

    def step(self, d: int) -> None:
        if self.en:
            self.st = [d, *self.st[:-1]]
        self.cnt = 0 if self.en else self.cnt + 1


def latency_range(stages: int, m: int) -> tuple[int, int]:
    """Clocks from the edge before which d changed to the edge after which q shows it: (STAGES - 1) x M + 1 at best (the very next edge is an enable edge),
    STAGES x M at worst (the next enable edge is M - 1 clocks later)."""
    return (stages - 1) * m + 1, stages * m


def min_stable_clocks(stages: int, m: int) -> int:
    """The input contract: a level must stay stable at least this many destination clocks (M x (STAGES + 1)) to be sure it is seen at q."""
    return m * (stages + 1)


def min_seen_pulse(m: int) -> int:
    """Shortest level that is always sampled into stage 0 whatever the enable phase: M clocks (one enable edge falls inside any M consecutive clocks)."""
    return m
