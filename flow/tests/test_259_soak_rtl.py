"""Brief 259: the soak wrapper and the p3 core in Icarus. The RTL signature equals both references for several seeds; a planted fault
(BUSY_CYCLES saturates instead of wrapping) is caught by the signature, and only where the wrap is reached."""
import sys
from pathlib import Path

from flow import soak

P3 = Path(__file__).resolve().parents[2] / "pilots" / "209" / "p3_crc_engine"
sys.path.insert(0, str(P3 / "soak"))
sys.path.insert(0, str(P3 / "run3" / "design"))
import p3_soak  # noqa: E402

SEEDS = [1, 2, 3, 0xDEADBEEFCAFE, 0]          # 0 is replaced by the wrapper's own constant
RARE = 0x7FF                                  # INIT fires one draw in 2048 of those that pick it: the counters run long


def _check(res, cnt_w, n_ops, rare):
    refs = p3_soak.refs(cnt_w)
    for s, v in res.items():
        assert v["ops"] == n_ops
        at = soak.run_ref_at(p3_soak.ZlibRef(cnt_w), p3_soak.table(), s, [v["snap"][0]], rare)
        assert 0 < v["snap"][0] < n_ops and v["snap"][1] == at[v["snap"][0]], f"seed {s}: the checkpoint {v['snap']} is not the reference's"
        for name, f in refs.items():
            sig, trace = f(s, n_ops, rare)
            assert v["sig"] == sig, f"seed {s}: RTL {v['sig']:#x} vs {name} {sig:#x}"
            assert [tuple(t[1:]) for t in v["trace"]] == [tuple(t[1:]) for t in trace], f"seed {s}: the folded reads differ from {name}"


def test_rtl_signature_equals_references_at_reduced_width():
    res = p3_soak.rtl_sim(SEEDS, 3000, RARE, cnt_w=8, name="p3_soak_w8")
    _check(res, 8, 3000, RARE)
    assert len({v["sig"] for v in res.values()}) == len(SEEDS)           # different seeds give different signatures


def test_rtl_signature_with_frequent_init():
    res = p3_soak.rtl_sim([11, 12], 2000, 0x3, cnt_w=8, name="p3_soak_init")
    _check(res, 8, 2000, 0x3)


def test_rtl_signature_with_init_never():
    res = p3_soak.rtl_sim([21, 22], 4000, 0x80000000, cnt_w=8, name="p3_soak_never")
    _check(res, 8, 4000, 0x80000000)


def test_rtl_signature_at_full_width():
    res = p3_soak.rtl_sim([5, 6], 2000, RARE, cnt_w=32, name="p3_soak_w32")
    _check(res, 32, 2000, RARE)


def test_planted_saturation_fault_is_caught_only_where_the_wrap_is_reached():
    good = (P3 / "soak" / "rtl" / "crc32_core.sv").read_text()
    bad = good.replace("busy <= busy + CNT_W'(1);", "busy <= (busy == {CNT_W{1'b1}}) ? busy : busy + CNT_W'(1);")
    assert bad.count("{CNT_W{1'b1}}") == 2                                   # both push paths
    ref = p3_soak.refs(8)["zlib"]
    long = p3_soak.rtl_sim([2, 3], 3000, RARE, cnt_w=8, core_text=bad, name="p3_soak_fault")
    for s, v in long.items():
        assert v["sig"] != ref(s, 3000, RARE)[0], f"seed {s}: the saturating counter was not caught"
    short = p3_soak.rtl_sim([2, 3], 100, RARE, cnt_w=8, core_text=bad, name="p3_soak_fault_short")     # fewer than 256 pushes: no wrap yet
    for s, v in short.items():
        assert v["sig"] == ref(s, 100, RARE)[0]
    # the first folded read that differs is a BUSY_CYCLES read
    sig, trace = ref(2, 3000, RARE)[0], ref(2, 3000, RARE)[1]
    k = soak.first_divergence([tuple(t[1:]) for t in long[2]["trace"]], [tuple(t[1:]) for t in trace])
    assert k is not None and long[2]["trace"][k][1] == p3_soak.BUSY
