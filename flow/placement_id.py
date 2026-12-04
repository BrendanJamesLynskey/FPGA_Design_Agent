#!/usr/bin/env python3
"""Placement fingerprints (brief 284): tell whether two "placements" are the same placement.

    python3 flow/placement_id.py record <run dir>            # hash placement_place.txt / placement_route.txt, write placement_id.json
    python3 flow/placement_id.py show   <run dir | json>
    python3 flow/placement_id.py same   <run-a> <run-b> [--stage place|route]     # exit 0: same placement, 1: different, 2: cannot tell
    python3 flow/placement_id.py distinct <run> <run> ...    # how many distinct placements among the runs

The Tcl side (flow/placement_id.tcl, called after place_design and after route_design) writes ``M`` header lines, ``C <cell> <LOC> <BEL>``
lines and, after routing, ``N <net> <ROUTE>`` lines. A stage's fingerprint is an order-independent hash of its cell lines (the placement)
and of its net lines (the routing), with the cell count and the setup WNS. The line hash is the one of flow/result_hash.py (sum of the
lines' SHA-256 modulo 2**256), so a ``result_dump.txt`` and a placement dump of the same design give the same hashes.

Two runs have **the same placement** when their cell hashes are equal (every primitive on the same site and BEL). They have **the same
result** when the placement is the same and the routing hash is equal (or, when no routing hash was recorded, the WNS is equal too).
A different directive that gives the same placement is not a second placement; a route directive on one placement is a second routing
of it, not a second placement. What a hash cannot show: that two different hashes are *meaningfully* different (one cell moved is a
different hash).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

SCHEMA = "placement_id/1"
STAGES = ("place", "route")
DUMPS = {"place": "placement_place.txt", "route": "placement_route.txt"}
RECORD = "placement_id.json"
_MOD = 1 << 256


def fingerprint(dump: Path) -> dict[str, Any]:
    """Hash one dump file, read line by line. Never raises on a malformed line: a line that is not M, C or N is ignored."""
    t0 = time.time()
    acc = {"C": 0, "N": 0}
    cnt = {"C": 0, "N": 0}
    head: dict[str, str] = {}
    with dump.open("rb") as f:
        for line in f:
            k = line[:2]
            if k == b"M ":
                p = line.decode(errors="replace").split()
                if len(p) >= 3:
                    head[p[1]] = p[2]
            elif k in (b"C ", b"N "):
                c = k[:1].decode()
                acc[c] = (acc[c] + int.from_bytes(hashlib.sha256(line.rstrip(b"\n")).digest(), "big")) % _MOD
                cnt[c] += 1
    routed = head.get("routed") == "1"
    try:
        wns = float(head["wns_ns"])
    except (KeyError, ValueError):
        wns = None
    return {"placement_sha256": f"{acc['C']:064x}", "routing_sha256": f"{acc['N']:064x}" if routed else None,
            "cells": cnt["C"], "nets": cnt["N"] if routed else None, "wns_ns": wns,
            "dump_s": round(int(head["dump_ms"]) / 1000, 3) if head.get("dump_ms", "").isdigit() else None,
            "hash_s": round(time.time() - t0, 3), "dump_bytes": dump.stat().st_size}


def record(run_dir: Path, remove_dumps: bool = True, prefix: str = "") -> dict[str, Any] | None:
    """Fingerprint every dump found in ``run_dir`` and write ``placement_id.json``. A directory without dumps is left alone (an earlier
    record, e.g. one copied by a resumed build, stays). The dumps are removed afterwards (they are the largest files of a small run).
    ``prefix`` (the managed-placement runs, whose files are ``<prefix>_*``) is put before every file name, as ``p1_placement_route.txt``."""
    found = {s: run_dir / (prefix + n) for s, n in DUMPS.items() if (run_dir / (prefix + n)).is_file()}
    if not found:
        return None
    rec: dict[str, Any] = {"schema": SCHEMA}
    for s in STAGES:
        rec[s] = fingerprint(found[s]) if s in found else None
    (run_dir / (prefix + RECORD)).write_text(json.dumps(rec, indent=1) + "\n")
    if remove_dumps:
        for p in found.values():
            p.unlink()
    return rec


def load(x: Path | str | dict) -> dict[str, Any]:
    """A record from a run directory, a placement_id.json, a run.json that carries one, or the dict itself."""
    if isinstance(x, dict):
        return x.get("placement_id", x)
    p = Path(x)
    if p.is_dir():
        p = p / RECORD
    d = json.loads(p.read_text())
    return d.get("placement_id", d)


def stage_of(rec: dict[str, Any], stage: str | None = None) -> tuple[str, dict[str, Any]] | None:
    """The requested stage, else the routed stage, else the placed one."""
    for s in ([stage] if stage else ["route", "place"]):
        if rec.get(s):
            return s, rec[s]
    return None


def compare(a: dict[str, Any], b: dict[str, Any], stage: str | None = None) -> dict[str, Any]:
    """Compare two records stage by stage (default: the routed stage of both when both have one, else the placed stage of both)."""
    if stage is None:
        stage = "route" if a.get("route") and b.get("route") else "place"
    fa, fb = a.get(stage), b.get(stage)
    if not fa or not fb:
        return {"stage": stage, "verdict": "cannot tell: no fingerprint at this stage", "placement_same": None, "routing_same": None,
                "wns_same": None, "result_same": None}
    pl = fa["placement_sha256"] == fb["placement_sha256"]
    ro = None
    if fa.get("routing_sha256") and fb.get("routing_sha256"):
        ro = fa["routing_sha256"] == fb["routing_sha256"]
    wn = None if fa.get("wns_ns") is None or fb.get("wns_ns") is None else fa["wns_ns"] == fb["wns_ns"]
    res = pl and (ro if ro is not None else bool(wn))
    if not pl:
        v = "different placement"
    elif ro is False:
        v = "same placement, different routing"
    elif ro is True:
        v = "same placement and routing"
    else:
        v = "same placement" + (", same WNS (routing not recorded)" if wn else ", different WNS (routing not recorded)")
    return {"stage": stage, "verdict": v, "placement_same": pl, "routing_same": ro, "wns_same": wn, "result_same": res,
            "cells": [fa["cells"], fb["cells"]], "wns_ns": [fa.get("wns_ns"), fb.get("wns_ns")]}


def identity(rec: dict[str, Any] | None) -> str | None:
    """A short key for 'the same result': the routed stage's placement hash and routing hash (or, without a routing hash, the WNS). None when
    the record has no fingerprint, so a run without one is never taken for a duplicate."""
    if not rec:
        return None
    st = stage_of(rec)
    if st is None:
        return None
    _, f = st
    tail = f["routing_sha256"][:16] if f.get("routing_sha256") else f"wns={f.get('wns_ns')}"
    return f"{f['placement_sha256'][:16]}:{tail}"


def placement_key(rec: dict[str, Any] | None, stage: str | None = None) -> str | None:
    st = stage_of(rec, stage) if rec else None
    return st[1]["placement_sha256"][:16] if st else None


def distinct(recs: list[dict[str, Any]], by: str = "placement") -> int:
    """Number of distinct placements (by="placement") or results (by="result") among the records; records without a fingerprint each count as one."""
    keys, unknown = set(), 0
    for r in recs:
        k = placement_key(r) if by == "placement" else identity(r)
        if k is None:
            unknown += 1
        else:
            keys.add(k)
    return len(keys) + unknown


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("record")
    r.add_argument("run_dir", type=Path)
    r.add_argument("--keep-dumps", action="store_true")
    s = sp.add_parser("show")
    s.add_argument("run", type=Path)
    c = sp.add_parser("same")
    c.add_argument("a", type=Path)
    c.add_argument("b", type=Path)
    c.add_argument("--stage", choices=STAGES)
    d = sp.add_parser("distinct")
    d.add_argument("runs", nargs="+", type=Path)
    d.add_argument("--by", choices=("placement", "result"), default="placement")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "record":
            rec = record(a.run_dir, remove_dumps=not a.keep_dumps)
            print(json.dumps(rec) if rec else "placement_id: no placement dump in " + str(a.run_dir))
            return 0 if rec else 1
        if a.cmd == "show":
            print(json.dumps(load(a.run), indent=1))
            return 0
        if a.cmd == "same":
            out = compare(load(a.a), load(a.b), a.stage)
            print(json.dumps(out))
            return 2 if out["placement_same"] is None else (0 if out["placement_same"] else 1)
        recs = [load(p) for p in a.runs]
        print(json.dumps({"runs": len(recs), "distinct": distinct(recs, a.by), "by": a.by}))
        return 0
    except (OSError, ValueError) as e:
        print(f"placement_id: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
