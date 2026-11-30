"""ip_lib/ts_cross: the arithmetic of the block, in Python (brief 252). The block is asynchronous, so there is no clock-by-clock model; this gives the quantities the datasheet states
and the bench checks: the increment for a clock, the transit window the request takes, the load step and the accuracy bound."""
from __future__ import annotations


def inc_for(period_units: float, f: int = 16) -> int:
    """INC for a nominal destination clock period of ``period_units`` time units (for example picoseconds): the period times 2^f, rounded."""
    return round(period_units * (1 << f))


def transit_window(stages: int, dst_period: float) -> tuple[float, float]:
    """(low, high) of the time from the source edge that samples the time to the destination edge that loads it, in the same unit as dst_period:
    nominal (stages, stages + 1] destination periods, one more at the top when the first synchroniser stage resolves a clock late."""
    return stages * dst_period, (stages + 2) * dst_period


def load_offset(stages: int, dst_period: float) -> float:
    """The transit time the block adds at a load: (stages + 2) destination periods, the middle of ``transit_window``."""
    return (stages + 2) * dst_period


def accuracy_bound(stages: int, dst_period: float, ppm: float, update_period: float, src_period: float, ack_stages: int = 2, unit: float = 1.0) -> dict[str, float]:
    """The bound on |time_o - true time| for the destination, in the same unit as dst_period (read DATASHEET.md for each term):
    transit      one destination period (the transit window is two wide, the load offset sits in the middle),
    quantise     one time unit (time_o truncates the fraction),
    drift        ``ppm`` x the longest time since a load: the update period plus the transit window and the acknowledge's way back,
    total        their sum. ``ppm`` is the destination clock's error against the nominal period INC was made from, including INC's own rounding;
    ``update_period`` is the time between two src_update requests (not less than the handshake round trip)."""
    transit = dst_period
    longest = update_period + (stages + 3) * dst_period + (ack_stages + 2) * src_period
    drift = abs(ppm) * 1e-6 * longest
    return {"transit": transit, "quantise": unit, "drift": drift, "longest_since_load": longest, "total": transit + unit + drift}


def round_trip(stages: int, ack_stages: int, dst_period: float, src_period: float) -> float:
    """The most src_busy stays high after src_update (the earliest next request): the request crosses and is acknowledged, the source drops the request, and the drop crosses and is acknowledged again,
    so two passes of (transit high end + the acknowledge through ``ack_stages`` source stages + a margin of three source clocks)."""
    return 2 * ((stages + 3) * dst_period + (ack_stages + 3) * src_period)
