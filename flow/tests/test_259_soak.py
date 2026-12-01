"""Brief 259: soak mode, the parts that need no simulator: the generator, the signature, the host loop, the triage, the directed test."""
import json
import sys
from pathlib import Path

import pytest
import yaml

from flow import soak, soak_gen

ROOT = Path(__file__).resolve().parents[2]
P3 = ROOT / "pilots" / "209" / "p3_crc_engine"
SOAKDIR = P3 / "soak"
sys.path.insert(0, str(SOAKDIR))
sys.path.insert(0, str(P3 / "run3" / "design"))
import p3_soak  # noqa: E402
from make_soak import table  # noqa: E402


class FakeBoard:
    """A bus that behaves like the soak wrapper: START computes the signature of ``ref`` (what the RTL would give); ``flaky`` corrupts it."""

    def __init__(self, ref_fn, entries, flaky=False):
        self.f, self.entries, self.flaky = ref_fn, entries, flaky
        self.r = {}
        self.runs = 0

    def rd(self, a):
        o = a - soak.BASE
        if o == soak.R_ID:
            return soak.SOAK_ID
        if o == soak.R_TABLE:
            return soak.table_id(self.entries)
        if o == soak.R_STATUS:
            return 2
        if o == soak.R_SIG:
            return self.sig
        if o == soak.R_OPS_LO:
            return self.n
        return self.r.get(o, 0)

    def wr(self, a, v):
        o = a - soak.BASE
        self.r[o] = v
        if o == soak.R_CTRL and v & 1:
            seed = self.r[soak.R_SEED_LO] | (self.r.get(soak.R_SEED_HI, 0) << 32)
            self.n = self.r[soak.R_N_LO]
            self.sig = self.f(seed, self.n, self.r[soak.R_RARE])
            self.runs += 1
            if self.flaky and self.runs % 2:
                self.sig ^= 0x1


def _f(ref_cls, w):
    ents = table()
    return lambda s, n, m: soak.run_ref(ref_cls(w), ents, s, n, m)


def test_xorshift_and_misr_known_values():
    assert soak.xs_next(1) == 0x40822041            # xorshift64 (13, 7, 17) from 1; the RTL gives the same (test_259_soak_rtl)
    x = 0x9E3779B97F4A7C15
    seq = []
    for _ in range(3):
        x = soak.xs_next(x)
        seq.append(x)
    assert len(set(seq)) == 3 and all(0 < v < 2 ** 64 for v in seq)
    assert soak.misr(1, 0) == 2
    assert soak.misr(0x80000000, 0) == soak.MISR_POLY
    assert soak.misr(0, 0xFFFFFFFF) == 0xFFFFFFFF


def test_op_stream_is_deterministic_and_in_envelope():
    ents = table()
    a = list(soak.op_stream(ents, 5, 500))
    assert a == list(soak.op_stream(ents, 5, 500))
    assert a != list(soak.op_stream(ents, 6, 500))
    legal = {e.addr for e in ents}
    for _, fired, wr, addr, data in a:
        assert addr in legal
        if addr == 0x1C and wr:
            assert data <= 3                       # TAIL_LEN stays in 0..3
        if addr == 0x10 and wr:
            assert data == 1                       # INIT writes only bit 0
    assert soak.xs_next(0) == 0                    # why the wrapper replaces a zero seed
    assert list(soak.op_stream(ents, 0, 3)) == list(soak.op_stream(ents, soak.SEED0, 3))


def test_the_two_p3_references_agree_at_every_width():
    for w in (8, 12, 32):
        refs = p3_soak.refs(w)
        for s in (1, 2, 77):
            assert len({f(s, 2000, 0x3FF)[0] for f in refs.values()}) == 1, (w, s)


def test_wrap_is_reached_at_reduced_width_and_init_clears():
    ents = table()
    r = p3_soak.ZlibRef(8)
    r.reset()
    wraps, last = 0, 0
    for _, fired, wr, addr, data in soak.op_stream(ents, 3, 3000, 0x7FF):
        if fired and wr:
            r.write(addr, data)
            if r.busy < last:
                wraps += 1
            last = r.busy
    assert wraps >= 4


def test_pack_table_and_table_id_match_the_generated_top():
    ents = table()
    top = (SOAKDIR / "rtl" / "crc32_top.sv").read_text()
    assert f"1248'h{soak.pack_table(ents):x}" in top
    assert f"32'h{soak.table_id(ents):08x}" in top
    assert soak.table_id(ents) != soak.table_id(ents[:-1] + [soak.Entry(False, 0x28)])


def test_checked_in_p3_soak_rtl_is_what_the_generator_writes():
    import make_soak
    run3 = P3 / "run3" / "design" / "rtl"
    assert (SOAKDIR / "rtl" / "crc32_core.sv").read_text() == make_soak.core_variant((run3 / "crc32_core.sv").read_text())
    assert (SOAKDIR / "rtl" / "crc32_top.sv").read_text() == soak_gen.soak_top((run3 / "crc32_top.sv").read_text(), "crc32_top", table())
    assert (SOAKDIR / "rtl" / "soak_wrap.sv").read_text() == (ROOT / "flow" / "soak_rtl" / "soak_wrap.sv").read_text()


def test_soak_top_puts_the_wrapper_between_bus_and_core():
    t = soak_gen.soak_top((P3 / "run3" / "design" / "rtl" / "crc32_top.sv").read_text(), "crc32_top", table())
    assert "module crc32_top_soak (" in t and "module crc32_top (" not in t
    core = t[t.index("crc32_core u_core"):]
    for p in ("h_we(sk_we)", "h_re(sk_re)", "h_addr(sk_addr)", "h_wdata(sk_wdata)", "h_rdata(sk_rdata)", "rst(sk_rst)"):
        assert p in core.split(";")[0]
    assert ".h_we(jb_we)" in t.split("soak_wrap")[1].split(";")[0]          # the bus side keeps the original nets
    assert t.count("jtag_bus u_jtag") == 1 and "module reset_gen" in t


def test_soak_top_refuses_a_top_it_does_not_understand():
    with pytest.raises(soak_gen.SoakError):
        soak_gen.soak_top("module t(input clk); jtag_bus u (.h_we(a)); endmodule", "t", table())
    with pytest.raises(soak_gen.SoakError):
        soak_gen.soak_top("module t(input clk); jtag_bus u (.h_we(a)); core c (.h_we(a)); endmodule", "t", table())


def test_entries_from_spec_stay_in_the_register_map():
    spec = yaml.safe_load((P3 / "run3" / "design" / "spec.yaml").read_text())
    ents = soak_gen.entries_from_spec(spec)
    regs = {r["offset"]: r for r in spec["registers"]["map"]}
    for e in ents:
        r = regs[e.addr]
        assert e.addr not in (0, 4)
        if e.is_write:
            assert r["access"] in ("RW", "WO")
        else:
            assert r["access"] in ("RW", "RO")
    ctrl = [e for e in ents if e.addr == 0x10]
    assert ctrl and all(e.rare and e.and_mask == 0 and e.or_mask == 1 for e in ctrl)        # the self-clearing INIT bit: rare, only bit 0
    assert next(e for e in ents if e.addr == 0x1C and e.is_write).and_mask == 3             # 1:0 -> mask 0b11
    assert any(not e.is_write for e in ents) and any(e.is_write for e in ents)
    explicit = soak_gen.entries_from_spec({"soak": {"ops": [{"write": 16, "and": 0, "or": 1, "rare": True}, {"read": 32}]}})
    assert explicit == [soak.Entry(True, 16, 0, 1, True), soak.Entry(False, 32)]
    with pytest.raises(soak_gen.SoakError):
        soak_gen.entries_from_spec({"registers": {"map": [{"offset": 0, "name": "ID", "access": "RO"}]}})


def test_write_pieces_on_a_copy_of_the_p3_design(tmp_path):
    import shutil
    d = tmp_path / "design"
    shutil.copytree(P3 / "run3" / "design", d, ignore=shutil.ignore_patterns("build", "__pycache__"))
    spec = yaml.safe_load((d / "spec.yaml").read_text())
    from flow import hw_dry_check
    assert hw_dry_check.check_design(d, "jtag_bus")["problems"] == []
    r = soak_gen.write_pieces(d, spec, "crc32_top", n_ops=5000)
    assert hw_dry_check.check_design(d, "jtag_bus")["problems"] == []           # the bring-up gate accepts the extra SOAK section
    assert r["top"] == "crc32_top_soak"
    assert (d / "soak" / "soak_wrap.sv").is_file() and (d / "soak" / "host_soak.py").is_file() and (d / "soak" / "SOAK.md").is_file()
    ops = json.loads((d / "soak" / "ops.json").read_text())
    assert ops["top"] == "crc32_top_soak" and ops["n_ops"] == 5000 and ops["replaces"] == "rtl/crc32_top.sv"
    assert "## SOAK" in (d / "BRINGUP.md").read_text()
    soak_gen.write_pieces(d, spec, "crc32_top")                                    # a second call does not repeat the section
    assert (d / "BRINGUP.md").read_text().count("## SOAK") == 1
    assert "u_soak" in (d / "soak" / "crc32_top.sv").read_text()
    assert (d / "rtl" / "crc32_top.sv").read_text() == (P3 / "run3" / "design" / "rtl" / "crc32_top.sv").read_text()    # the design's own top is untouched


def test_host_pass_and_the_record():
    ents = table()
    ref = _f(p3_soak.ZlibRef, 8)
    bus = FakeBoard(ref, ents)
    refs = {n: f for n, f in p3_soak.refs(8, ents).items()}
    rec = soak.run_soak(bus, ents, refs, [1, 2, 3], 1500, 0x7FF)
    assert rec["ok"] and rec["mismatches"] == 0 and rec["n_seeds"] == 3
    assert all(r["verdict"]["verdict"] == "pass" and r["ops_done"] == 1500 for r in rec["seeds"])


def test_host_refuses_a_bitstream_with_another_table():
    ents = table()
    other = ents[:-1] + [soak.Entry(False, 0x28)]
    bus = FakeBoard(_f(p3_soak.ZlibRef, 8), other)
    rec = soak.run_soak(bus, ents, p3_soak.refs(8, ents), [1], 100, 0x7FF)
    assert not rec["ok"] and "TABLE_ID" in rec["problems"][0]


def test_triage_design_bug_board_fault_reference_fault():
    ents = table()
    ok = _f(p3_soak.ZlibRef, 8)
    refs = p3_soak.refs(8, ents)
    # design bug: the RTL (board and simulation) saturates its busy counter, the references agree
    class Sat(p3_soak.ZlibRef):
        def write(self, a, v):
            before = self.busy
            super().write(a, v)
            if a in (p3_soak.P4, p3_soak.PN) and before == self.w and self.busy == 0:
                self.busy = self.w                                           # saturates instead of wrapping
    bad = lambda s, n, m: soak.run_ref(Sat(8), ents, s, n, m)
    s = 2
    assert bad(s, 2000, 0x7FF) != ok(s, 2000, 0x7FF)
    rec = soak.run_soak(FakeBoard(bad, ents), ents, refs, [s], 2000, 0x7FF, rtl_sim=lambda s, n, m: (bad(s, n, m), []))
    v = rec["seeds"][0]["verdict"]
    assert v["verdict"] == "design_bug" and not rec["ok"]
    # board fault: the board does not repeat itself
    rec = soak.run_soak(FakeBoard(ok, ents, flaky=True), ents, refs, [s], 2000, 0x7FF, rtl_sim=lambda s, n, m: (ok(s, n, m), []))
    assert rec["seeds"][0]["verdict"]["verdict"] == "board_fault" and "not repeatable" in rec["seeds"][0]["verdict"]["why"]
    # board fault: repeatable, the RTL in simulation is right
    rec = soak.run_soak(FakeBoard(lambda s, n, m: ok(s, n, m) ^ 0x10, ents), ents, refs, [s], 2000, 0x7FF, rtl_sim=lambda s, n, m: (ok(s, n, m), []))
    assert rec["seeds"][0]["verdict"]["verdict"] == "board_fault"
    # reference fault: model.py is held to 32 bits here, so it disagrees with the RTL (8-bit counters) and with the independent reference
    refs2 = {"zlib": refs["zlib"], "model.py": lambda s, n, m: (soak.run_ref(p3_soak.ModelRef(32), ents, s, n, m), [])}
    rec = soak.run_soak(FakeBoard(ok, ents), ents, refs2, [s], 2000, 0x7FF, rtl_sim=lambda s, n, m: (ok(s, n, m), []))
    v = rec["seeds"][0]["verdict"]
    assert v["verdict"] == "reference_fault" and v["suspect"] == ["model.py"]


def test_triage_table():
    t = soak.triage
    assert t(5, None, None, {"a": 5, "b": 5})["verdict"] == "pass"
    assert t(None, None, None, {"a": 5})["verdict"] == "board_fault"
    assert t(6, 7, 5, {"a": 5, "b": 5})["verdict"] == "board_fault"
    assert t(6, 6, 5, {"a": 5, "b": 5})["verdict"] == "board_fault"
    assert t(6, 6, 6, {"a": 5, "b": 5})["verdict"] == "design_bug"
    assert t(6, 6, None, {"a": 5, "b": 5})["verdict"] == "unresolved"
    assert t(6, 6, 6, {"a": 5, "b": 6})["verdict"] == "reference_fault"
    assert t(9, 9, 7, {"a": 5, "b": 6})["verdict"] == "unresolved"


def test_directed_test_replays_and_catches_the_fault(tmp_path):
    ents = table()
    t = soak.directed_test(ents, p3_soak.ZlibRef(8), 2, 2000, 0x7FF, upto=1200)
    assert t["ops"] and all(o["i"] <= 1200 for o in t["ops"])
    assert soak.replay(_Bus(p3_soak.ZlibRef(8)), t) == []                      # a correct design replays clean
    class SatBus(_Bus):
        def wr(self, a, v):
            before = self.ref.busy
            super().wr(a, v)
            if a in (p3_soak.P4, p3_soak.PN) and before == self.ref.w and self.ref.busy == 0:
                self.ref.busy = self.ref.w
    bad = soak.replay(SatBus(p3_soak.ZlibRef(8)), t)
    assert bad and "0x28" in bad[0]                                            # the first wrong read is BUSY_CYCLES
    files = soak.write_directed(t, tmp_path, "soak_seed_2")
    assert [f.name for f in files] == ["soak_seed_2.json", "test_soak_seed_2.py"]
    assert json.loads(files[0].read_text())["seed"] == 2
    ns = {}
    exec(compile(files[1].read_text(), "t", "exec"), ns)
    ns["__file__"] = str(files[1])
    assert callable(ns["test_soak_seed_2"])


class _Bus:
    def __init__(self, ref):
        self.ref = ref
        ref.reset()

    def rd(self, a):
        return self.ref.read(a)

    def wr(self, a, v):
        self.ref.write(a, v)


def test_first_divergence():
    assert soak.first_divergence([(1, 2, 3), (4, 5, 6)], [(1, 2, 3), (4, 5, 7)]) == 1
    assert soak.first_divergence([(1, 2, 3)], [(1, 2, 3)]) is None
    assert soak.first_divergence([(1, 2, 3)], [(1, 2, 3), (4, 5, 6)]) == 1


def test_run_one_times_out_and_stops():
    class Stuck(FakeBoard):
        def rd(self, a):
            return 0 if a - soak.BASE == soak.R_STATUS else super().rd(a)
    t = [0.0]
    b = Stuck(lambda s, n, m: 0, table())
    r = soak.run_one(b, 1, 10, 0xFFFF, timeout_s=1.0, poll_s=0.5, sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0])
    assert r["status"] == "timeout" and b.r[soak.R_CTRL] == 2


def test_rare_never_bit():
    ents = table()
    fired = [f for _, f, wr, a, _ in soak.op_stream(ents, 9, 20000, 0x80000000) if a == 0x10 and wr]
    assert fired and not any(fired)                                # bit 31: INIT never fires
    assert any(f for _, f, wr, a, _ in soak.op_stream(ents, 9, 20000, 0x3) if a == 0x10 and wr)


class RunningBoard(FakeBoard):
    """A run that takes several polls: each poll advances the operation count by a quarter; SNAPSHOT latches (count, signature at that count)."""

    def __init__(self, sig_at, entries):
        super().__init__(lambda s, n, m: sig_at(s, [n], m)[n], entries)
        self.sig_at, self.cur, self.polls = sig_at, 0, 0

    def wr(self, a, v):
        o = a - soak.BASE
        if o == soak.R_CTRL and v & 4:
            self.snap = (self.cur, self.sig_at(self.seed_, [self.cur], self.r[soak.R_RARE])[self.cur])
            return
        super().wr(a, v)
        if o == soak.R_CTRL and v & 1:
            self.seed_, self.cur, self.polls = self.r[soak.R_SEED_LO], 0, 0

    def rd(self, a):
        o = a - soak.BASE
        if o == soak.R_STATUS:
            self.polls += 1
            self.cur = min(self.n, self.cur + self.n // 4)
            return 2 if self.cur >= self.n else 1
        if o == soak.R_SNAP_LO:
            return self.snap[0]
        if o == soak.R_SNAP_HI:
            return 0
        if o == soak.R_SNAP_SIG:
            return self.snap[1]
        return super().rd(a)


def _sig_at(ref_cls, w):
    ents = table()
    return lambda s, counts, m: soak.run_ref_at(ref_cls(w), ents, s, counts, m)


class _Sat(p3_soak.ZlibRef):
    def write(self, a, v):
        before = self.busy
        super().write(a, v)
        if a in (p3_soak.P4, p3_soak.PN) and before == self.w and self.busy == 0:
            self.busy = self.w


def test_run_ref_at_matches_run_ref():
    ents = table()
    at = soak.run_ref_at(p3_soak.ZlibRef(8), ents, 4, [0, 1, 500, 1500], 0x7FF)
    assert at[0] == soak.SIG0
    for n in (1, 500, 1500):
        assert at[n] == soak.run_ref(p3_soak.ZlibRef(8), ents, 4, n, 0x7FF)


def test_checkpoints_localise_the_first_bad_window():
    ents = table()
    good, bad = _sig_at(p3_soak.ZlibRef, 8), _sig_at(_Sat, 8)
    n = 2400
    ok_board = RunningBoard(good, ents)
    rec = soak.run_soak(ok_board, ents, p3_soak.refs(8, ents), [2], n, 0x7FF, ref_at=good, snap_every_s=0.0, sleep=lambda s: None)
    assert rec["ok"] and rec["seeds"][0]["snap_check"]["window"] is None and rec["seeds"][0]["snap_check"]["n_checked"] >= 2
    rec = soak.run_soak(RunningBoard(bad, ents), ents, p3_soak.refs(8, ents), [2], n, 0x7FF, ref_at=good, snap_every_s=0.0, sleep=lambda s: None,
                        rtl_sim=lambda s, n, m: (soak.run_ref(_Sat(8), ents, s, n, m), []))
    row = rec["seeds"][0]
    lo, hi = row["first_bad_window"]
    assert not rec["ok"] and row["verdict"]["verdict"] == "design_bug" and 0 <= lo < hi <= n
    first = soak.run_ref(_Sat(8), ents, 2, hi, 0x7FF) != soak.run_ref(p3_soak.ZlibRef(8), ents, 2, hi, 0x7FF)
    assert first and soak.run_ref(_Sat(8), ents, 2, lo, 0x7FF) == soak.run_ref(p3_soak.ZlibRef(8), ents, 2, lo, 0x7FF)
    assert soak.check_snaps([(10, 5)], {10: 5}, n)["window"] is None
    assert soak.check_snaps([(10, 5), (20, 6), (30, 7)], {10: 5, 20: 9, 30: 7}, n)["window"] == (10, 20)


def test_c_reference_equals_the_python_references():
    import shutil
    if not shutil.which("gcc") and not shutil.which("cc"):
        pytest.skip("no C compiler")
    run, at = p3_soak.c_ref(8)
    for seed, n, rare in ((2, 3000, 0x7FF), (5, 2500, 0x3), (7, 4000, 0x80000000), (0, 1000, 0xFFFF)):
        assert run(seed, n, rare)[0] == soak.run_ref(p3_soak.ZlibRef(8), table(), seed, n, rare)
    counts = [0, 1, 17, 800, 2999]
    assert at(2, counts, 0x7FF) == soak.run_ref_at(p3_soak.ZlibRef(8), table(), 2, counts, 0x7FF)
    run32, _ = p3_soak.c_ref(32)
    assert run32(9, 3000, 0x3)[0] == soak.run_ref(p3_soak.ZlibRef(32), table(), 9, 3000, 0x3)


def test_board_script_runs_end_to_end_on_a_fake_bus(monkeypatch, tmp_path):
    """board_soak.py (written for the owner's go-ahead, never run on a board) against a bus that behaves like the wrapper."""
    import shutil
    if not shutil.which("gcc") and not shutil.which("cc"):
        pytest.skip("no C compiler")
    import board_soak
    import flow.host_transport as ht
    _, at32 = p3_soak.c_ref(32)
    monkeypatch.setitem(board_soak.PLANS, "smoke", {"seeds": [1, 2], "n_ops": 20000, "rare": 0xFFFF, "repeat": 1})

    class Fake(RunningBoard):
        def __init__(self, serial):
            assert serial == "SERIAL-X"
            super().__init__(at32, table())

        def close(self):
            self.closed = True
    monkeypatch.setattr(ht, "VivadoBus", Fake)
    monkeypatch.setattr(soak.time, "sleep", lambda s: None)
    assert board_soak.main(["smoke", "--cable", "SERIAL-X", "--out", str(tmp_path)]) == 0
    rec = json.loads((tmp_path / "board_smoke.json").read_text())
    assert rec[0]["ok"] and rec[0]["n_seeds"] == 2 and rec[0]["plan"] == "smoke"
