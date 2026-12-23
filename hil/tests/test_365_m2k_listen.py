"""Brief 365: the listen-only M2K capture (hil/m2k_listen.py) on synthetic waveforms and a fake libm2k. No instrument, no board,
no numpy (the CI job that runs this has neither). What only hardware can show is in docs/m2k_listen.md."""
from __future__ import annotations

import json
import random

import pytest

from hil import m2k_listen as L
from hil.tests import m2k_fake as F

FS = 100e6
REQ = bytes.fromhex("a501000000000001")
RSP = bytes.fromhex("5a0056454c45 1a".replace(" ", ""))
T_FPGA = 434 / 50e6


def decode(x, **kw):
    return L.uart_frames(x, FS, 115200, **kw)


def test_expected_bytes_are_the_protocols_and_the_prereg_limits_are_pinned():
    assert L.expected_bytes(0x00, 0x454C4556) == (REQ, RSP)
    assert L.LIMITS["fpga_bit_s"] == pytest.approx((8.67132e-6, 8.68868e-6))
    assert L.LIMITS["host_bit_s"] == pytest.approx((8.5938e-6, 8.7674e-6), rel=1e-4)
    assert L.LIMITS["high_v"] == (2.4, 3.6) and L.LIMITS["low_v"] == (-0.20, 0.45)


@pytest.mark.parametrize("err", [-0.02, -0.0064, 0.0, 0.02])
def test_decodes_with_clock_error_and_measures_the_bit_time(err):
    bit = (1 / 115200) * (1 + err)
    x = F.wave(RSP, bit, FS)
    r = decode(x)
    assert r["bytes"] == RSP and not r["framing_errors"] and not r["truncated"]
    assert L.bit_time(x, FS, r["frames"], 115200) == pytest.approx(bit, abs=5e-10)     # 60 ppm: 10 ns samples, one offset a frame


def test_bit_time_is_not_biased_by_unequal_rise_and_fall_delay():
    x = F.wave(RSP, T_FPGA, FS, rise_delay=300e-9)          # a slow series-resistor tap: rising edges late
    assert L.bit_time(x, FS, decode(x)["frames"], 115200) == pytest.approx(T_FPGA, abs=5e-10)


def test_noise_spikes_do_not_change_bytes_or_bit_time():
    rng = random.Random(365)
    x = F.wave(RSP, T_FPGA, FS)
    for _ in range(200):                                    # 30 ns spikes anywhere, idle included
        i = rng.randrange(len(x) - 3)
        x[i:i + 3] = [1 - b for b in x[i:i + 3]]
    r = decode(x)
    assert r["bytes"] == RSP and not r["truncated"]
    assert L.bit_time(L.deglitch(x, 6), FS, r["frames"], 115200) == pytest.approx(T_FPGA, abs=2e-9)


def test_truncated_frame_and_bad_stop_bit_are_reported_not_dropped():
    x = F.wave(RSP, T_FPGA, FS)
    cut = x[: int(len(x) - 14 * T_FPGA * FS)]
    r = decode(cut)
    assert r["truncated"] and r["bytes"] == RSP[: len(r["bytes"])] and len(r["bytes"]) < len(RSP)
    y = F.wave(b"\x55", T_FPGA, FS)
    s = y.index(0)
    a, b = int(s + 9 * T_FPGA * FS), int(s + 10 * T_FPGA * FS)
    y[a:b] = [0] * (b - a)                                   # stop bit held low
    r = decode(y)
    assert r["framing_errors"] == 1 and r["bytes"] == b""


def test_flat_lines_give_nothing():
    assert decode([1] * 1000)["bytes"] == b"" and decode([0] * 1000)["bytes"] == b""


def test_levels_use_settled_samples_only():
    v = F.analog(RSP, T_FPGA, 10e6, high=3.28, low=0.04, overshoot=0.5)
    lv = L.levels(v, 10e6)
    assert lv["high_v"] == pytest.approx(3.28, abs=0.01) and lv["low_v"] == pytest.approx(0.04, abs=0.01)
    assert lv["max_v"] == pytest.approx(3.78, abs=0.01)
    assert L.levels([3.3] * 1000, 10e6) is None


# ------------------------------------------------------------------------------------- the whole command, fake library
def run(tmp_path, lib, **kw):
    return L.capture(lib, out=tmp_path / "run", say=lambda _m: None, **kw)


def test_capture_passes_and_writes_record_raw_and_never_enables_an_output(tmp_path):
    lib = F.FakeLibm2k()
    rec = run(tmp_path, lib)
    assert rec["pass"] is True, rec["checks"]
    assert rec["io0_hex"] == REQ.hex(" ") and rec["io1_hex"] == RSP.hex(" ")
    assert rec["board_clock_hz"] == pytest.approx(50e6, rel=1e-4)
    assert rec["levels"]["high_v"] == pytest.approx(3.3, abs=0.01)
    d = tmp_path / "run"
    assert {"record.json", "logic.bin.gz", "scope.csv.gz"} <= {p.name for p in d.iterdir()}
    assert json.loads((d / "record.json").read_text())["pass"] is True
    assert lib.outputs_enabled() == [] and lib.closed
    assert "serial" not in json.dumps(rec).lower()


@pytest.mark.parametrize("fault, failed", [
    (dict(response=bytes.fromhex("5a0057454c451b")), "io1_bytes"),       # another design answers
    (dict(fpga_bit=433 / 50e6), "fpga_bit_time"),                        # a divider off by one
    (dict(high=2.1), "high_level"),
    (dict(low=0.7), "low_level"),
    (dict(cut=0.6), "io1_bytes"),                                        # truncated capture
])
def test_capture_fails_on_each_seeded_fault(tmp_path, fault, failed):
    rec = run(tmp_path, F.FakeLibm2k(**fault))
    assert rec["pass"] is False and rec["checks"][failed] is False


def test_host_value_must_match_the_wire(tmp_path):
    rec = run(tmp_path, F.FakeLibm2k(), host_value=0x47524159)
    assert rec["pass"] is False and rec["checks"]["io1_bytes"] is False


def test_no_device_and_no_trigger_are_plain_errors(tmp_path):
    with pytest.raises(L.M2kError, match="no M2K found"):
        run(tmp_path, F.FakeLibm2k(present=False))
    lib = F.FakeLibm2k(timeout=True)
    with pytest.raises(L.M2kError, match="no trigger"):
        run(tmp_path, lib)
    assert lib.closed and lib.outputs_enabled() == []


def test_check_sets_all_pins_to_input_and_refuses_if_one_stays_an_output():
    lib = F.FakeLibm2k(outputs_left_on=True)                             # as after somebody else's session
    info = L.check(lib, say=lambda _m: None)
    assert info["digital_inputs"] == 16 and lib.directions() == [0] * 16
    with pytest.raises(L.M2kError, match="still an output"):
        L.check(F.FakeLibm2k(stuck_output=5), say=lambda _m: None)


def test_the_guard_refuses_every_way_of_driving_a_pin():
    lib = F.FakeLibm2k()
    ctx = L.ListenOnly(lib, lib.m2kOpen())
    L.make_safe(ctx)
    d, a, o = ctx.getDigital(), ctx.getAnalogIn(), ctx.getAnalogOut()
    for call in (lambda: ctx.getPowerSupply, lambda: ctx.calibrate, lambda: ctx.calibrateDAC, lambda: ctx.reset,
                 lambda: d.push, lambda: d.setValueRaw, lambda: d.enableChannel, lambda: d.setOutputMode, lambda: o.push,
                 lambda: d.enableAllOut(True), lambda: d.setDirection(0xFFFF), lambda: d.setDirection(0, 1),
                 lambda: o.enableChannel(0, True), lambda: o.enableChannel(0, False), lambda: a.setVerticalOffset):
        with pytest.raises(L.OutputRefused):
            call()
    assert lib.outputs_enabled() == []


def test_the_module_names_no_output_call():
    src = open(L.__file__, encoding="utf-8").read()
    for name in (".push(", "setValueRaw(", "pushBytes(", "enableAll(", "pushChannel(", "calibrateDAC("):
        assert name not in src
