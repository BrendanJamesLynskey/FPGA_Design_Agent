# structural: cocotb 1.x / 2.x keyword compatibility helpers for the bench
from cocotb.clock import Clock
from cocotb.triggers import Timer


def make_clock(sig, period_ns):
    try:
        return Clock(sig, period_ns, unit="ns")
    except TypeError:
        return Clock(sig, period_ns, units="ns")


def ns(n):
    try:
        return Timer(n, unit="ns")
    except TypeError:
        return Timer(n, units="ns")
