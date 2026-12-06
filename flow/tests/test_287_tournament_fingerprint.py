"""Brief 287: the strategy tournament counts distinct placements, not names. A mocked runner stands in for Vivado (no Vivado is run)."""
import json
from pathlib import Path

from flow import placement_id as PID
from flow import tournament as t


def pid(tag, wns=0.1):
    f = {"placement_sha256": tag * 64, "routing_sha256": ("r" + tag) * 32, "cells": 10, "nets": 5, "wns_ns": wns}
    return {"schema": "placement_id/1", "place": dict(f, routing_sha256=None, nets=None), "route": f}


def cand(i, order, tag, w=0.1, lut=100, status="ok"):
    c = {"id": i, "order": order, "wns_ns": w, "lut": lut, "ff": 100, "levels": 5, "status": status}
    if tag:
        c["placement_id"] = pid(tag, w)
    return c


def test_duplicate_in_first_round_is_not_a_separate_entrant():
    cs = [cand("default", 0, "a", 0.0), cand("x", 1, "b", 0.4), cand("y", 2, "b", 0.4), cand("z", 3, "c", 0.2)]
    r = t.rank(cs, 3)
    by = {c["id"]: c for c in r}
    assert by["y"]["duplicate_of"] == "x" and by["y"]["rank"] is None and not by["y"]["kept"]
    assert "duplicate_of x" in by["y"]["dropped_because"]
    assert [c["id"] for c in r if c["rank"]] == ["x", "z", "default"]       # three distinct placements fill the top 3
    assert all(c["kept"] for c in r if c["rank"])
    assert r[-1]["id"] == "y"                                                  # listed after the ranked ones
    s = t.distinct_summary(r)
    assert s["distinct_placements"] == 3 and s["runs"] == 4 and s["text"] == "3 distinct placements of 4 runs (1 duplicate)"


def test_top_k_never_holds_the_same_placement_twice_and_the_next_distinct_takes_its_place():
    cs = [cand("a", 0, "a", 0.9), cand("b", 1, "a", 0.9), cand("c", 2, "c", 0.5), cand("d", 3, "d", 0.1)]
    r = t.rank(cs, 2)
    assert [c["id"] for c in r if c["kept"]] == ["a", "c"]                    # without the check the top 2 would be a and b
    assert next(c for c in r if c["id"] == "b")["duplicate_of"] == "a"


def test_earlier_entrant_is_the_one_kept_even_if_a_later_one_sorts_first():
    cs = [cand("late", 5, "a", 0.5), cand("early", 1, "a", 0.5)]
    r = t.rank(cs, 1)
    assert next(c for c in r if c["id"] == "late")["duplicate_of"] == "early"
    assert r[0]["id"] == "early" and r[0]["kept"]


def test_all_identical_gives_one_distinct_placement():
    cs = [cand(f"s{i}", i, "a", 0.3) for i in range(5)]
    r = t.rank(cs, 3)
    assert [c["id"] for c in r if c["kept"]] == ["s0"] and sum(1 for c in r if c.get("duplicate_of") == "s0") == 4
    assert t.distinct_summary(r)["text"] == "1 distinct placements of 5 runs (4 duplicate)"


def test_without_a_fingerprint_nothing_is_a_duplicate_and_ranking_is_unchanged():
    cs = [cand("default", 0, None, 0.0), cand("a", 1, None, 0.5), cand("b", 2, None, 0.5, lut=50), cand("bad", 3, "z", status="error: x")]
    r = t.rank(cs, 1)
    assert not any(c.get("duplicate_of") for c in r) and r[0]["id"] == "b"
    assert t.distinct_summary(r)["duplicates"] == 0


def test_a_failed_run_is_not_a_duplicate_of_anything():
    cs = [cand("a", 0, "a"), cand("f", 1, "a", status="error: boom")]
    assert t.mark_duplicates(cs) == 0


def test_impl_tcl_dumps_the_fingerprint_after_place_and_after_route(tmp_path):
    s = t.impl_tcl(tmp_path / "x.dcp", next(m for m in t.IMPL_MENU if m["id"] == "extra_timing"), tmp_path)
    lines = s.splitlines()
    place = next(i for i, ln in enumerate(lines) if "placement_place.txt" in ln and ln.startswith("placement_fingerprint"))
    route = next(i for i, ln in enumerate(lines) if ln.startswith("route_design"))
    last = next(i for i, ln in enumerate(lines) if "placement_route.txt" in ln and ln.startswith("placement_fingerprint"))
    assert place < route < last and any(ln.startswith("source ") and ln.endswith("placement_id.tcl}") for ln in lines)
    assert max(i for i, ln in enumerate(lines) if ln.startswith("phys_opt_design")) < last
    assert "placement_fingerprint" not in t.impl_tcl(tmp_path / "x.dcp", t.IMPL_MENU[0], tmp_path, fingerprint=False)


EXTRA = [{"id": "netdelay_only", "opt": "Default", "place": "ExtraNetDelay_high"},
         {"id": "remap_netdelay", "opt": "ExploreWithRemap", "place": "ExtraNetDelay_high"}]


def test_spec_impl_extra_adds_candidates_and_leaves_the_shared_menu_alone():
    ids = [c["id"] for c in t.impl_candidates(["netdelay_only", "remap_netdelay"], EXTRA)]
    assert ids == ["default", "netdelay_only", "remap_netdelay"] and not any(m["id"] == "netdelay_only" for m in t.IMPL_MENU)


def test_run_records_fingerprints_and_marks_duplicates(tmp_path, monkeypatch):
    """The whole impl path with a fake Vivado: each run directory gets reports and a placement dump; two candidates dump the same placement."""
    monkeypatch.setattr(t, "WORK", tmp_path / "work")
    monkeypatch.setattr(t, "HANDOFF", tmp_path / "h")
    dumps = {"default": "1", "netdelay_only": "2", "remap_netdelay": "2"}

    def fake_children(jobs, peak, n, **kw):
        for j in jobs:
            wd = j["tcl"].parent
            cid = next(k for k in dumps if wd.name.endswith(k) and (k != "default" or wd.name.endswith("_default")))
            (wd / "utilization.rpt").write_text("| Slice LUTs* | 10 | 0 | 1 | 1 |\n| Slice Registers | 10 | 0 | 1 | 1 |\n")
            (wd / "timing_summary.rpt").write_text(
                "    WNS(ns)      TNS(ns)  TNS Failing Endpoints  TNS Total Endpoints      WHS(ns)      THS(ns)  THS Failing Endpoints  THS Total Endpoints\n"
                "    -------      -------  ---------------------  -------------------      -------      -------  ---------------------  -------------------\n"
                "      -1.000        0.000                      0                  100        0.227        0.000                      0                  100\n")
            (wd / "done.txt").write_text("7\n")
            rows = "".join(f"C c{i} SLICE_X{i}Y0 A6LUT\n" for i in range(3)) + f"C extra{dumps[cid]} SLICE_X9Y9 FF\n"
            (wd / "placement_place.txt").write_text("M wns_ns -1.0\nM routed 0\n" + rows + "M dump_ms 5\n")
            (wd / "placement_route.txt").write_text("M wns_ns -1.0\nM routed 1\n" + rows + f"N n1 route{dumps[cid]}\nM dump_ms 5\n")

    monkeypatch.setattr(t, "run_children", fake_children)
    spec = {"name": "toy", "part": "xc7a100t", "top": "top", "sources": [], "clock_ns": 4.0, "impl_extra": EXTRA}
    (t.WORK / "toy" / "synth" / "default").mkdir(parents=True)
    rec = t.run(spec, "impl", ["netdelay_only", "remap_netdelay"], 2, 1, src="default", take=False)
    by = {c["id"]: c for c in rec["candidates"]}
    assert set(by) == {"default/default", "default/netdelay_only", "default/remap_netdelay"}
    assert by["default/remap_netdelay"]["duplicate_of"] == "default/netdelay_only" and by["default/remap_netdelay"]["rank"] is None
    assert by["default/netdelay_only"]["fingerprint"] and by["default/default"]["placement_id"]["route"]["cells"] == 4
    assert rec["distinct"]["text"] == "2 distinct placements of 3 runs (1 duplicate)"
    assert [c["id"] for c in rec["candidates"] if c["kept"]] and "default/remap_netdelay" not in [c["id"] for c in rec["candidates"] if c["kept"]]
    on_disk = json.loads((t.WORK / "toy" / "impl" / "tournament.json").read_text())
    assert on_disk["distinct"]["duplicates"] == 1
    assert PID.load(Path(by["default/netdelay_only"]["wd"]))["route"]["routing_sha256"]
