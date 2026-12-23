"""Listen to the test shell's UART with an ADALM2000 (brief 365). The M2K drives nothing.

    hil/m2k_env.sh python -m hil.m2k_listen check
    hil/m2k_env.sh python -m hil.m2k_listen capture --out <dir>

Digital 0 listens to the board's RX line (Arduino IO0), digital 1 to its TX line (IO1), scope channel 1 (1+, with 1- on ground)
looks at IO1. ``capture`` arms on the falling edge of IO0, records the request and the reply, then arms the scope on IO1 and
records the next reply: the host therefore sends the same register read twice. It decodes both lines, measures each bit time and
the reply's high and low levels, judges them against LIMITS (written before any hardware run) and saves the raw samples, a JSON
record and, with matplotlib, a plot.

Every library object is reached through ``ListenOnly``, which allows only the calls listed there: no digital output, no
generator, no power supply. After opening, the generator channels are powered down with ``stop()``; libm2k 0.9.1's
``M2kAnalogOut.enableChannel(ch, False)`` powers a channel UP despite its argument, so it is not allowed here. W1, W2, V+ and
V- stay unconnected in any case. Wiring and limits: docs/m2k_listen.md.
"""
from __future__ import annotations

import argparse
import array
import datetime as dt
import gzip
import json
import sys
from pathlib import Path

from shell.host import protocol as p

BAUD = 115200
FPGA_BIT_S = 434 / 50e6                       # the DE10-Lite proof designs: CLKS_PER_BIT 434 from the 50 MHz oscillator
CLKS_PER_BIT = 434
FS_LOGIC, N_LOGIC, PRE_LOGIC = 100e6, 200_000, 2_000      # 2 ms: request 0.69 ms + reply 0.61 ms; 10 ns per edge
FS_SCOPE, N_SCOPE, PRE_SCOPE = 10e6, 10_000, 200          # 1 ms: the reply, 87 samples a bit
TRIGGER_V = 1.65
CLOCK_UNCERTAINTY_PPM = 50                    # M2K time base (FOX924B TCXO) and 10 ns edges over 0.5 ms; not calibrated here
LIMITS = {
    "fpga_bit_s": (FPGA_BIT_S * 0.999, FPGA_BIT_S * 1.001),
    "host_bit_s": (0.99 / BAUD, 1.01 / BAUD),
    "high_v": (2.4, 3.6),
    "low_v": (-0.20, 0.45),
}
NO_DEVICE = ("no M2K found. Is its USB cable in (wait a minute after plugging in), does `lsusb` show 0456:b672, "
             "and is the udev rule installed (docs/m2k_listen.md)?")


class M2kError(RuntimeError):
    """A plain message for the person at the bench."""


class OutputRefused(M2kError):
    """A call that could drive a pin."""


# ------------------------------------------------------------------------------------------------ the listen-only guard
ALLOWED = {
    "context": {"getDigital", "getAnalogIn", "getAnalogOut", "calibrateADC", "getFirmwareVersion", "setTimeout"},
    "digital": {"setDirection", "getDirection", "enableAllOut", "setSampleRateIn", "getSamples", "getTrigger", "stopAcquisition"},
    "analog_in": {"enableChannel", "setRange", "setSampleRate", "getSamples", "getTrigger", "stopAcquisition"},
    "analog_out": {"stop"},                               # powers both generator channels down
    "trigger": {"reset", "setDigitalCondition", "setDigitalMode", "setDigitalDelay", "setAnalogSource", "setAnalogCondition",
                "setAnalogLevel", "setAnalogMode", "setAnalogDelay"},
}
CHILD = {"getDigital": "digital", "getAnalogIn": "analog_in", "getAnalogOut": "analog_out", "getTrigger": "trigger"}


class ListenOnly:
    def __init__(self, lib, obj, kind: str = "context"):
        self._lib, self._obj, self._kind = lib, obj, kind

    def __getattr__(self, name: str):
        kind = self._kind
        if name not in ALLOWED[kind]:
            raise OutputRefused(f"listen-only: {kind}.{name} is not allowed")
        fn = getattr(self._obj, name)

        def call(*args):
            if kind == "digital" and name == "setDirection" and args not in ((0,),):
                raise OutputRefused(f"listen-only: setDirection{args} would make a pin an output")
            if kind == "digital" and name == "enableAllOut" and args != (False,):
                raise OutputRefused("listen-only: digital outputs stay disabled")
            r = fn(*args)
            return ListenOnly(self._lib, r, CHILD[name]) if name in CHILD else r
        return call


def make_safe(ctx) -> int:
    """All 16 digital pins inputs (checked by reading back), no digital or generator output. Returns the pin count."""
    d = ctx.getDigital()
    d.setDirection(0)
    d.enableAllOut(False)
    ctx.getAnalogOut().stop()
    bad = [i for i in range(16) if int(d.getDirection(i)) != 0]
    if bad:
        raise M2kError(f"digital pin(s) {bad} still an output after setting inputs: unplug the signal wires and stop")
    return 16


class _Session:
    def __init__(self, lib):
        self.lib, self.raw = lib, None

    def __enter__(self):
        self.raw = self.lib.m2kOpen()
        if self.raw is None:
            raise M2kError(NO_DEVICE)
        ctx = ListenOnly(self.lib, self.raw)
        try:
            make_safe(ctx)
        except BaseException:
            self.lib.contextClose(self.raw)
            raise
        return ctx

    def __exit__(self, *exc):
        self.lib.contextClose(self.raw)          # libm2k powers its front ends and supplies down on close
        return False


def check(lib, say=print) -> dict:
    with _Session(lib) as ctx:
        info = {"firmware": str(ctx.getFirmwareVersion()), "digital_inputs": 16}
    say(f"M2K found, firmware {info['firmware']}; all 16 digital pins are inputs; no output enabled.")
    return info


# ------------------------------------------------------------------------------------------------ acquisition
def _wait(what: str, fn):
    try:
        return fn()
    except Exception as e:
        raise M2kError(f"no trigger on {what} (or the capture failed): {e}. Check the wire and that a read was sent; "
                       "--no-trigger records at once") from e


def capture_logic(lib, ctx, fs, n, trigger: bool, say) -> tuple[list[int], float]:
    d = ctx.getDigital()
    fs = float(d.setSampleRateIn(fs))
    t = d.getTrigger()
    t.reset()
    for ch in range(16):
        t.setDigitalCondition(ch, lib.FALLING_EDGE_DIGITAL if (trigger and ch == 0) else lib.NO_TRIGGER_DIGITAL)
    t.setDigitalMode(lib.DIO_OR)
    t.setDigitalDelay(-PRE_LOGIC if trigger else 0)
    say("ARMED logic: send the register read now" if trigger else "recording logic now")
    try:
        words = _wait("digital 0", lambda: d.getSamples(n))
    finally:
        d.stopAcquisition()
    return list(words), fs


def capture_scope(lib, ctx, fs, n, trigger: bool, say) -> tuple[list[float], float]:
    a = ctx.getAnalogIn()
    ctx.calibrateADC()
    a.enableChannel(0, True)
    a.enableChannel(1, True)
    a.setRange(0, lib.PLUS_MINUS_25V)
    a.setRange(1, lib.PLUS_MINUS_25V)
    fs = float(a.setSampleRate(fs))
    t = a.getTrigger()
    t.setAnalogSource(lib.CHANNEL_1)
    t.setAnalogCondition(0, lib.FALLING_EDGE_ANALOG)
    t.setAnalogLevel(0, TRIGGER_V)
    t.setAnalogMode(0, lib.ANALOG if trigger else lib.ALWAYS)
    t.setAnalogDelay(-PRE_SCOPE if trigger else 0)
    say("ARMED scope: send the same read again" if trigger else "recording scope now")
    try:
        volts = _wait("scope channel 1", lambda: a.getSamples(n))
    finally:
        a.stopAcquisition()
    return list(volts[0]), fs


# ------------------------------------------------------------------------------------------------ analysis
def deglitch(x: list[int], n: int) -> list[int]:
    """Drop level changes that last fewer than n samples."""
    out, level, i, size = [], x[0] if x else 0, 0, len(x)
    while i < size:
        j = i
        while j < size and x[j] == x[i]:
            j += 1
        if j - i >= n or i == 0:
            level = x[i]
        out += [level] * (j - i)
        i = j
    return out


def uart_frames(x: list[int], fs: float, baud: float) -> dict:
    """8N1 frames of an idle-high line: the bytes, each frame's start sample, stop-bit errors and a cut-off last frame.
    Each bit is the majority of five samples around its middle; glitches shorter than a sixteenth of a bit are removed first."""
    bit = fs / baud
    x = deglitch(x, max(2, int(bit / 16)))
    half = max(1, int(bit / 10))

    def at(t: float) -> int:
        c = int(t)
        s = [x[min(len(x) - 1, max(0, c + k * half // 2))] for k in (-2, -1, 0, 1, 2)]
        return int(sum(s) >= 3)

    data, frames, errors, truncated, i = bytearray(), [], 0, False, 1
    while i < len(x):
        if not (x[i] == 0 and x[i - 1] == 1):
            i += 1
            continue
        if i + bit * 0.5 < len(x) and at(i + bit * 0.5) != 0:
            i += 1
            continue
        if i + bit * 9.5 + 2 * half >= len(x):
            truncated = True
            break
        v = sum(at(i + bit * (k + 1.5)) << k for k in range(8))
        if at(i + bit * 9.5) == 1:
            data.append(v)
            frames.append(i)
        else:
            errors += 1
        i = int(i + bit * 9.5)
    return {"bytes": bytes(data), "frames": frames, "framing_errors": errors, "truncated": truncated}


def bit_time(x: list[int], fs: float, frames: list[int], baud: float) -> float | None:
    """Seconds per bit: least squares of edge time = frame start + n*T + d*(rising), one start per frame, one T and one d
    (d takes up the difference between rising and falling delay through the series resistor)."""
    bit = fs / baud
    snn = snr = srr = sne = sre = 0.0
    for s in frames:
        pts, prev, first = [], 1, None
        for i in range(s, min(len(x), int(s + bit * 9.7))):
            if x[i] != prev:
                first = i if first is None else first
                n = round((i - first) / bit)
                pts.append((n, 1.0 if x[i] else 0.0, i - first))
                prev = x[i]
        if len(pts) < 2:
            continue
        mn, mr, me = (sum(c) / len(pts) for c in zip(*pts))
        for n, r, e in pts:
            snn += (n - mn) ** 2
            snr += (n - mn) * (r - mr)
            srr += (r - mr) ** 2
            sne += (n - mn) * (e - me)
            sre += (r - mr) * (e - me)
    det = snn * srr - snr * snr
    if det <= 0:
        return None
    return (sne * srr - sre * snr) / det / fs


def levels(v: list[float], fs: float, threshold: float = TRIGGER_V) -> dict | None:
    """Median high and low of the samples more than 1 us from any crossing; extremes of everything. None without both levels."""
    guard = max(1, int(1e-6 * fs))
    bits = [s > threshold for s in v]
    hi, lo, start = [], [], 0
    for i in range(1, len(v) + 1):
        if i == len(v) or bits[i] != bits[start]:
            seg = v[start + (guard if start else 0): i - (guard if i < len(v) else 0)]
            (hi if bits[start] else lo).extend(seg)
            start = i
    if not hi or not lo:
        return None
    return {"high_v": sorted(hi)[len(hi) // 2], "low_v": sorted(lo)[len(lo) // 2], "max_v": max(v), "min_v": min(v)}


def expected_bytes(addr: int, value: int) -> tuple[bytes, bytes]:
    return p.encode_request(p.CMD_READ, addr), p.encode_response(p.ST_OK, value)


def _within(v, lim) -> bool:
    return v is not None and lim[0] <= v <= lim[1]


def analyse(words: list[int], fs_logic: float, volts: list[float] | None, fs_scope: float, addr: int, host_value: int) -> dict:
    want_rx, want_tx = expected_bytes(addr, host_value)
    rec: dict = {"checks": {}, "address": addr, "host_value": f"0x{host_value:08X}", "limits": LIMITS}
    for name, ch, want, key in (("io0", 0, want_rx, "host_bit_s"), ("io1", 1, want_tx, "fpga_bit_s")):
        x = [(w >> ch) & 1 for w in words]
        r = uart_frames(x, fs_logic, BAUD)
        t = bit_time(deglitch(x, 6), fs_logic, r["frames"], BAUD)
        rec[f"{name}_hex"] = r["bytes"].hex(" ")
        rec[f"{name}_expected_hex"] = want.hex(" ")
        rec[f"{name}_framing_errors"] = r["framing_errors"]
        rec[f"{name}_truncated"] = r["truncated"]
        rec[f"{name}_bit_s"] = t
        rec["checks"][f"{name}_bytes"] = r["bytes"] == want and not r["framing_errors"] and not r["truncated"]
        rec["checks"]["fpga_bit_time" if ch else "host_bit_time"] = _within(t, LIMITS[key])
    t = rec["io1_bit_s"]
    rec["board_clock_hz"] = CLKS_PER_BIT / t if t else None
    rec["board_clock_uncertainty_ppm"] = CLOCK_UNCERTAINTY_PPM
    if volts is not None:
        lv = levels(volts, fs_scope)
        rec["levels"] = lv
        rec["checks"]["high_level"] = _within(lv and lv["high_v"], LIMITS["high_v"])
        rec["checks"]["low_level"] = _within(lv and lv["low_v"], LIMITS["low_v"])
    else:
        rec["levels"] = None
        rec["checks"]["high_level"] = rec["checks"]["low_level"] = False
    rec["pass"] = all(rec["checks"].values())
    return rec


def plot(path: Path, words: list[int], fs_logic: float, volts: list[float] | None, fs_scope: float) -> bool:
    try:
        import matplotlib
    except ImportError:
        return False
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(3, 1, figsize=(11, 7))
    for k, label in ((0, "IO0 (to FPGA), digital 0"), (1, "IO1 (from FPGA), digital 1")):
        ax[k].step([i / fs_logic * 1e3 for i in range(len(words))], [(w >> k) & 1 for w in words], where="post", color="black", lw=0.6)
        ax[k].set_title(label)
        ax[k].set_xlabel("ms")
    if volts is not None:
        ax[2].plot([i / fs_scope * 1e6 for i in range(len(volts))], volts, color="black", lw=0.6)
        for v in (LIMITS["high_v"][0], LIMITS["low_v"][1]):
            ax[2].axhline(v, color="grey", lw=0.6, ls=":")
    ax[2].set_title("IO1, scope channel 1 (next reply), V")
    ax[2].set_xlabel("us")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return True


def capture(lib, out: Path, addr: int = 0x00, host_value: int = 0x454C4556, timeout_s: float = 120.0, trigger: bool = True,
            say=print) -> dict:
    """The one command: wait, capture, decode, measure, save. Raw samples are written before anything is judged."""
    out = Path(out)
    if (out / "record.json").exists():
        raise M2kError(f"{out} already holds a record; every attempt is kept, so give a new directory")
    out.mkdir(parents=True, exist_ok=True)
    started = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    with _Session(lib) as ctx:
        firmware = str(ctx.getFirmwareVersion())
        ctx.setTimeout(int(timeout_s * 1000))
        words, fs_l = capture_logic(lib, ctx, FS_LOGIC, N_LOGIC, trigger, say)
        raw = array.array("H", words)
        if sys.byteorder == "big":
            raw.byteswap()
        (out / "logic.bin.gz").write_bytes(gzip.compress(raw.tobytes(), 6))       # little-endian uint16, bit n = digital n
        volts, fs_s = capture_scope(lib, ctx, FS_SCOPE, N_SCOPE, trigger, say)
        with gzip.open(out / "scope.csv.gz", "wt", encoding="ascii") as f:
            f.write("t_s,ch1_v\n")
            f.writelines(f"{i / fs_s:.9f},{v:.5f}\n" for i, v in enumerate(volts))
    rec = analyse(words, fs_l, volts, fs_s, addr, host_value)
    rec.update(started=started, firmware=firmware, triggered=trigger, logic_fs_hz=fs_l, scope_fs_hz=fs_s,
               logic_samples=len(words), scope_samples=len(volts))
    rec["plot"] = plot(out / "plot.png", words, fs_l, volts, fs_s)
    (out / "record.json").write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    return rec


def main(argv: list[str] | None = None, lib=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("cmd", choices=["check", "capture"])
    ap.add_argument("--out", help="capture: a new directory for record.json and the raw samples")
    ap.add_argument("--addr", type=lambda s: int(s, 0), default=0x00, help="register the host reads")
    ap.add_argument("--host-value", type=lambda s: int(s, 0), default=0x454C4556, help="the value the host printed")
    ap.add_argument("--timeout", type=float, default=120.0, help="seconds to wait for each trigger")
    ap.add_argument("--no-trigger", action="store_true", help="record at once (send reads in a loop first)")
    a = ap.parse_args(argv)
    if a.cmd == "capture" and not a.out:
        ap.error("capture needs --out")
    try:
        if lib is None:
            try:
                import libm2k as lib                                    # type: ignore[import-not-found,no-redef]
            except ImportError as e:
                raise M2kError(f"libm2k cannot be imported ({e}); run through hil/m2k_env.sh (docs/m2k_listen.md)") from e
        if a.cmd == "check":
            check(lib)
            return 0
        rec = capture(lib, Path(a.out), a.addr, a.host_value, a.timeout, not a.no_trigger)
    except M2kError as e:
        print(f"error: {e}", file=sys.stderr)
        return 3
    for k, ok in rec["checks"].items():
        print(f"{'ok  ' if ok else 'FAIL'} {k}")
    print(f"IO0 {rec['io0_hex']}\nIO1 {rec['io1_hex']}")
    if rec["io1_bit_s"]:
        print(f"FPGA bit {rec['io1_bit_s'] * 1e6:.5f} us; board clock {rec['board_clock_hz'] / 1e6:.4f} MHz +-{CLOCK_UNCERTAINTY_PPM} ppm")
    if rec["levels"]:
        print(f"high {rec['levels']['high_v']:.2f} V, low {rec['levels']['low_v']:.2f} V, max {rec['levels']['max_v']:.2f} V")
    print("PASS" if rec["pass"] else "FAIL", "-", a.out)
    return 0 if rec["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
