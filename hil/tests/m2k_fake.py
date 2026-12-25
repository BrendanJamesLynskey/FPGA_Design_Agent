"""A fake of the parts of libm2k that hil/m2k_listen.py touches, and synthetic waveforms (brief 365). It records what was set,
so a test can ask whether any output was ever enabled. It is not a model of the instrument: what the real library does is
checked only by importing it (docs/m2k_listen.md)."""
from __future__ import annotations


def wave(data: bytes, bit_s: float, fs: float, idle_bits: float = 3, gap_bits: float = 0.0, rise_delay: float = 0.0) -> list[int]:
    """0/1 samples of an 8N1 line carrying ``data``. Edges fall on real-valued times, so a clock error is kept exactly."""
    t, edges, level = idle_bits * bit_s, [], 1
    for b in data:
        for k, v in enumerate([0] + [(b >> i) & 1 for i in range(8)] + [1]):
            if v != level:
                edges.append((t + k * bit_s + (rise_delay if v else 0.0), v))
                level = v
        t += (10 + gap_bits) * bit_s
    out, level, j = [], 1, 0
    for n in range(int((t + idle_bits * bit_s) * fs)):
        while j < len(edges) and edges[j][0] <= n / fs:
            level = edges[j][1]
            j += 1
        out.append(level)
    return out


def analog(data: bytes, bit_s: float, fs: float, high: float = 3.3, low: float = 0.02, overshoot: float = 0.0) -> list[float]:
    bits = wave(data, bit_s, fs)
    out = [high if b else low for b in bits]
    for i in range(1, len(bits)):
        if bits[i] and not bits[i - 1]:
            out[i] = high + overshoot
    return out


class _Trigger:
    def __init__(self):
        self.set = {}

    def reset(self):
        self.set = {}

    def __getattr__(self, name):
        if name.startswith("set"):
            return lambda *a: self.set.__setitem__(name, a)
        raise AttributeError(name)


class _Digital:
    def __init__(self, lib):
        self.lib, self.trig = lib, _Trigger()
        self.dirs = [1 if lib.outputs_left_on else 0] * 16
        self.tx = [lib.outputs_left_on] * 16
        self.fs = 0.0

    def setDirection(self, *a):
        if len(a) == 1:
            self.dirs = [(a[0] >> i) & 1 for i in range(16)]
        else:
            self.dirs[a[0]] = a[1]
        if self.lib.stuck_output is not None:
            self.dirs[self.lib.stuck_output] = 1

    def getDirection(self, i):
        return self.dirs[i]

    def enableAllOut(self, en):
        self.tx = [bool(en)] * 16

    def enableChannel(self, i, en):
        self.tx[i] = bool(en)

    def push(self, *_a):
        self.lib.pushed.append("digital")

    def setValueRaw(self, *_a):
        self.lib.pushed.append("digital value")

    def setOutputMode(self, *_a):
        pass

    def setSampleRateIn(self, fs):
        self.fs = fs
        return fs

    def getTrigger(self):
        return self.trig

    def stopAcquisition(self):
        pass

    def getSamples(self, n):
        if self.lib.timeout:
            raise RuntimeError("timed out")
        lib = self.lib
        a = wave(lib.request, lib.host_bit, self.fs, idle_bits=2)
        b = [1] * (len(a) - int(1.0 * lib.host_bit * self.fs)) + wave(lib.response, lib.fpga_bit, self.fs, idle_bits=0.5)
        if lib.cut < 1:
            b = b[: len(a) + int(lib.cut * 70 * lib.fpga_bit * self.fs)]
            n = len(b)
        a, b = (x + [1] * (n - len(x)) for x in (a, b))
        return [a[i] | (b[i] << 1) for i in range(n)]


class _AnalogIn:
    def __init__(self, lib):
        self.lib, self.trig, self.fs = lib, _Trigger(), 0.0

    def enableChannel(self, *_a):
        pass

    def setRange(self, *_a):
        pass

    def setSampleRate(self, fs):
        self.fs = fs
        return fs

    def setVerticalOffset(self, *_a):
        pass

    def getTrigger(self):
        return self.trig

    def stopAcquisition(self):
        pass

    def getSamples(self, n):
        v = analog(self.lib.response, self.lib.fpga_bit, self.fs, high=self.lib.high, low=self.lib.low)
        v += [self.lib.high] * (n - len(v))
        return [v[:n], [0.0] * n]


class _AnalogOut:
    def __init__(self):
        self.on = [False, False]

    def enableChannel(self, i, en):
        self.on[i] = True                        # as libm2k 0.9.1: powers the channel up whatever `en` says

    def stop(self):
        self.on = [False, False]

    def push(self, *_a):
        self.on = [True, True]


class _Ctx:
    def __init__(self, lib):
        self.lib, self.d, self.a, self.o = lib, _Digital(lib), _AnalogIn(lib), _AnalogOut()
        self.o.on = [True, True]                                  # worst case: somebody else's session left the generator on

    def getDigital(self):
        return self.d

    def getAnalogIn(self):
        return self.a

    def getAnalogOut(self):
        return self.o

    def getPowerSupply(self):
        self.lib.pushed.append("supply")

    def calibrate(self):
        self.lib.pushed.append("calibrate with DAC")

    calibrateDAC = reset = calibrate

    def calibrateADC(self):
        return True

    def getFirmwareVersion(self):
        return "v0.fake"

    def setTimeout(self, _ms):
        pass


class FakeLibm2k:
    DIO_INPUT, DIO_OUTPUT, DIO_OR = 0, 1, 0
    NO_TRIGGER_DIGITAL, FALLING_EDGE_DIGITAL, FALLING_EDGE_ANALOG = 5, 1, 1
    ALWAYS, ANALOG, CHANNEL_1, PLUS_MINUS_25V = 0, 1, 0, 0

    def __init__(self, present=True, timeout=False, outputs_left_on=False, stuck_output=None, request=bytes.fromhex("a501000000000001"),
                 response=bytes.fromhex("5a0056454c451a"), fpga_bit=434 / 50e6, host_bit=1 / 115207, high=3.3, low=0.02, cut=1.0):
        self.present, self.timeout, self.outputs_left_on, self.stuck_output = present, timeout, outputs_left_on, stuck_output
        self.request, self.response, self.fpga_bit, self.host_bit = request, response, fpga_bit, host_bit
        self.high, self.low, self.cut = high, low, cut
        self.ctx, self.closed, self.pushed = None, False, []

    def m2kOpen(self, *_a):
        if not self.present:
            return None
        self.ctx = _Ctx(self)
        return self.ctx

    def contextClose(self, _ctx, *_a):
        self.closed = True

    def directions(self):
        return list(self.ctx.d.dirs)

    def outputs_enabled(self):
        """Every way something is left driving or was asked to drive. A powered generator counts."""
        c = self.ctx
        if c is None:
            return []
        out = list(self.pushed)
        out += [f"DIO{i} output" for i, d in enumerate(c.d.dirs) if d]
        out += [f"DIO{i} tx" for i, on in enumerate(c.d.tx) if on]
        return out + [f"W{i + 1}" for i, on in enumerate(c.o.on) if on]
