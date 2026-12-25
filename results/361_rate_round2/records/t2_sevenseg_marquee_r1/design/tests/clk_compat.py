from cocotb.clock import Clock


def make_clock(sig, period_ns):
    try:
        return Clock(sig, period_ns, unit="ns")
    except TypeError:
        return Clock(sig, period_ns, units="ns")
