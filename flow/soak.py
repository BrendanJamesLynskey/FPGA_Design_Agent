"""Soak mode (brief 259): random register operations on the board, a signature, a reference that computes the same signature.

The RTL half is ``flow/soak_rtl/soak_wrap.sv`` (see its header). This file is the other three parts:

* the **generator** that every side shares: ``xs_next`` (xorshift64), the operation table, ``misr`` (the signature step);
* ``run_ref``: the reference run. It draws the same operations as the wrapper and applies them to a reference model, folding every
  value read, so ``run_ref(...)`` is the signature a correct design gives for a seed and an operation count;
* the **host**: ``run_soak`` (N seeds on a bus, compared with the reference), ``triage`` (what a mismatch is: a design bug, a reference
  fault or a board fault) and ``directed_test`` (a replayable test written from a mismatching seed).

A reference is any object with ``reset()``, ``write(addr, value)`` and ``read(addr) -> value``. Prefer an independent one (the spec-test
reference, or plain Python such as ``zlib``) over the design's own ``model.py``, so the agent does not check itself.
"""
from __future__ import annotations

import json
import time
import zlib
from pathlib import Path
from typing import Any, Callable, NamedTuple

M32 = 0xFFFFFFFF
M64 = 0xFFFFFFFFFFFFFFFF
SEED0 = 0x9E3779B97F4A7C15          # the wrapper's replacement for a seed of 0
SIG0 = 1
MISR_POLY = 0x04C11DB7
ENT_W = 78
BASE = 0x800
SOAK_ID = 0x50AC0001
# window offsets (soak_wrap.sv)
R_ID, R_CTRL, R_SEED_LO, R_SEED_HI, R_N_LO, R_N_HI, R_RARE, R_STATUS, R_SIG, R_OPS_LO, R_OPS_HI, R_TABLE, R_SNAP_SIG, R_SNAP_LO, R_SNAP_HI = (
    0x00, 0x04, 0x08, 0x0C, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30, 0x34, 0x38)


class Entry(NamedTuple):
    """One line of the operation table. ``data = (random & and_mask) | or_mask``; a ``rare`` operation fires only when the
    random bits 31:16 AND the host's ``rare_mask`` are all zero (a mask of k low bits: one in 2**k); with ``rare_mask`` bit 31 set a
    rare operation never fires. It is how INIT is kept rare (or absent), so a counter can run a long way before it is cleared."""
    is_write: bool
    addr: int
    and_mask: int = M32
    or_mask: int = 0
    rare: bool = False


def xs_next(x: int) -> int:
    """xorshift64 (13, 7, 17), the generator of the wrapper."""
    x ^= (x << 13) & M64
    x ^= x >> 7
    x ^= (x << 17) & M64
    return x & M64


def misr(sig: int, d: int) -> int:
    """One step of the 32-bit signature register: shift left, feed back the CRC-32 polynomial, XOR in the data."""
    return (((sig << 1) & M32) ^ (MISR_POLY if sig >> 31 else 0) ^ (d & M32)) & M32


def pack_table(entries: list[Entry], idx_w: int = 4) -> int:
    """The table as the wrapper's OPTAB parameter: entry i at bits [i*78 +: 78] = {rare, is_write, addr[11:0], and[31:0], or[31:0]}.
    The table is padded to 2**idx_w by repeating its last entry's cycle from the start (index i holds entries[i % len])."""
    n = 1 << idx_w
    if not entries or len(entries) > n:
        raise ValueError(f"the table needs 1 to {n} entries (got {len(entries)})")
    v = 0
    for i in range(n):
        e = entries[i % len(entries)]
        w = (int(e.rare) << 77) | (int(e.is_write) << 76) | ((e.addr & 0xFFF) << 64) | ((e.and_mask & M32) << 32) | (e.or_mask & M32)
        v |= w << (i * ENT_W)
    return v


def table_id(entries: list[Entry], idx_w: int = 4) -> int:
    """A 32-bit identity of the table (the wrapper's TABLE_ID register): the host checks it against its own table before a run."""
    return zlib.crc32(pack_table(entries, idx_w).to_bytes((((1 << idx_w) * ENT_W) + 7) // 8, "little")) & M32


def op_stream(entries: list[Entry], seed: int, n_ops: int, rare_mask: int = 0xFFFF, idx_w: int = 4):
    """The operations of a run: yields ``(index, fired, is_write, addr, data)``. Exactly what the wrapper does."""
    state = (seed & M64) or SEED0
    for i in range(n_ops):
        e = entries[(state & ((1 << idx_w) - 1)) % len(entries)]       # pack_table repeats the table to fill 2**idx_w
        fired = (not e.rare) or (((rare_mask >> 31) & 1) == 0 and ((state >> 16) & 0xFFFF & rare_mask) == 0)
        data = (((state >> 32) & M32) & e.and_mask) | e.or_mask
        yield i, fired, e.is_write, e.addr, data & M32
        state = xs_next(state)


def run_ref(ref: Any, entries: list[Entry], seed: int, n_ops: int, rare_mask: int = 0xFFFF, idx_w: int = 4,
            trace: list | None = None) -> int:
    """The signature a correct design gives. ``ref`` is reset first (the wrapper resets the core at the start of a run).
    ``trace``, when a list, receives ``(op_index, addr, value_read)`` for every folded read."""
    ref.reset()
    sig = SIG0
    for i, fired, wr, addr, data in op_stream(entries, seed, n_ops, rare_mask, idx_w):
        if not fired:
            continue
        if wr:
            ref.write(addr, data)
        else:
            v = ref.read(addr) & M32
            sig = misr(sig, v)
            if trace is not None:
                trace.append((i, addr, v))
    return sig


def run_ref_at(ref: Any, entries: list[Entry], seed: int, counts: list[int], rare_mask: int = 0xFFFF, idx_w: int = 4) -> dict[int, int]:
    """The signature after each operation count in ``counts`` (one pass): what a board checkpoint at that count must read."""
    want, out = set(counts), {}
    ref.reset()
    sig = SIG0
    if 0 in want:
        out[0] = sig
    last = max(counts) if counts else 0
    for i, fired, wr, addr, data in op_stream(entries, seed, last, rare_mask, idx_w):
        if fired:
            if wr:
                ref.write(addr, data)
            else:
                sig = misr(sig, ref.read(addr) & M32)
        if i + 1 in want:
            out[i + 1] = sig
    return out


def first_divergence(a: list, b: list) -> int | None:
    """Index into the traces of the first folded read where two runs differ (None: the same, up to the shorter)."""
    for k, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return k
    return None if len(a) == len(b) else min(len(a), len(b))


# ---------------------------------------------------------------- the host

def _wr64(bus, lo: int, v: int) -> None:
    bus.wr(BASE + lo, v & M32)
    bus.wr(BASE + lo + 4, (v >> 32) & M32)


def check_wrapper(bus, entries: list[Entry], idx_w: int = 4) -> list[str]:
    """Is the soak wrapper there, and built from this table? Problems, [] when fine."""
    out = []
    if bus.rd(BASE + R_ID) != SOAK_ID:
        out.append(f"soak ID reads {bus.rd(BASE + R_ID):#x}, expected {SOAK_ID:#x}: not a soak bitstream")
    elif bus.rd(BASE + R_TABLE) != table_id(entries, idx_w):
        out.append(f"TABLE_ID {bus.rd(BASE + R_TABLE):#x} is not the host table's {table_id(entries, idx_w):#x}: the bitstream and the host script disagree")
    return out


def run_one(bus, seed: int, n_ops: int, rare_mask: int = 0xFFFF, *, timeout_s: float = 600.0, poll_s: float = 0.2, snap_every_s: float | None = None,
            sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> dict:
    """One run on the bus: program, start, wait for done, read the signature and the operation count. With ``snap_every_s`` the host
    takes a checkpoint (the wrapper latches signature and count together) that often while the run goes; ``snaps`` is the list of (count, signature)."""
    _wr64(bus, R_SEED_LO, seed)
    _wr64(bus, R_N_LO, n_ops)
    bus.wr(BASE + R_RARE, rare_mask)
    bus.wr(BASE + R_CTRL, 1)
    t0 = last_snap = clock()
    snaps: list[tuple[int, int]] = []
    while True:
        st = bus.rd(BASE + R_STATUS)
        if st & 2:
            break
        now = clock()
        if now - t0 > timeout_s:
            bus.wr(BASE + R_CTRL, 2)
            return {"seed": seed, "n_ops": n_ops, "status": "timeout", "sig": None, "ops_done": bus.rd(BASE + R_OPS_LO), "snaps": snaps}
        if snap_every_s is not None and now - last_snap >= snap_every_s:
            bus.wr(BASE + R_CTRL, 4)
            snaps.append((bus.rd(BASE + R_SNAP_LO) | (bus.rd(BASE + R_SNAP_HI) << 32), bus.rd(BASE + R_SNAP_SIG)))
            last_snap = now
        sleep(poll_s)
    ops_done = bus.rd(BASE + R_OPS_LO) | (bus.rd(BASE + R_OPS_HI) << 32)
    return {"seed": seed, "n_ops": n_ops, "status": "done", "sig": bus.rd(BASE + R_SIG), "ops_done": ops_done, "snaps": snaps}


def check_snaps(snaps: list[tuple[int, int]], expected: dict[int, int], n_ops: int) -> dict:
    """Checkpoints against the reference: ``{"bad": [(count, got, want)], "window": (last good count, first bad count)}`` (window None if all good).
    The first bad checkpoint bounds the first wrong read to that window of operations; a directed test over it is ``directed_test(..., upto=)``."""
    good, bad = 0, []
    for ops, sig in sorted(snaps):
        if expected.get(ops) == sig:
            if not bad:
                good = ops
        else:
            bad.append((ops, sig, expected.get(ops)))
    return {"n_checked": len(snaps), "bad": bad, "window": (good, bad[0][0]) if bad else None}


def triage(board: int | None, board_repeat: int | None, rtl_sim: int | None, refs: dict[str, int]) -> dict:
    """What a mismatch is. ``board`` and ``board_repeat``: two runs of the same seed on the board; ``rtl_sim``: the RTL in simulation
    with the same seed and count; ``refs``: name -> signature of each reference (an independent one and the design's model).

    verdicts: ``pass`` | ``board_fault`` (the board does not repeat itself, or is the only one that differs) | ``design_bug`` (the RTL
    differs from every agreeing reference in simulation too) | ``reference_fault`` (the RTL and the board agree, one reference differs)
    | ``unresolved`` (nothing agrees: needs a person)."""
    vals = set(refs.values())
    if board is None:
        return {"verdict": "board_fault", "why": "the run did not finish on the board (timeout)"}
    agreed = vals.pop() if len(vals) == 1 else None
    if agreed is not None and board == agreed:
        return {"verdict": "pass", "why": "board signature equals every reference"}
    if board_repeat is not None and board_repeat != board:
        return {"verdict": "board_fault", "why": "two board runs of the same seed give different signatures (not repeatable: board, power, clock or bring-up)"}
    if rtl_sim is None:
        return {"verdict": "unresolved", "why": "no RTL simulation of this seed to compare with"}
    if agreed is not None:
        if rtl_sim == agreed:
            return {"verdict": "board_fault", "why": "the RTL in simulation equals the references; only the board differs, and repeatably (bring-up, timing, clocking, build)"}
        return {"verdict": "design_bug", "why": "the RTL in simulation, with the same seed, differs from the references, which agree"}
    names = [n for n, v in refs.items() if v == rtl_sim]
    if names and len(names) < len(refs) and board == rtl_sim:
        bad = sorted(set(refs) - set(names))
        return {"verdict": "reference_fault", "why": f"board and RTL agree with {', '.join(names)}; reference {', '.join(bad)} differs", "suspect": bad}
    return {"verdict": "unresolved", "why": "the references disagree and the RTL matches none of them or the board differs: a person decides"}


def directed_test(entries: list[Entry], ref: Any, seed: int, n_ops: int, rare_mask: int = 0xFFFF, upto: int | None = None, idx_w: int = 4) -> dict:
    """The operations of a seed, up to op index ``upto`` (all if None), each with the value the reference gives for a read: a
    directed test any bus (mock, simulation, board) can replay with ``replay``."""
    ref.reset()
    ops = []
    for i, fired, wr, addr, data in op_stream(entries, seed, n_ops, rare_mask, idx_w):
        if upto is not None and i > upto:
            break
        if not fired:
            continue
        if wr:
            ref.write(addr, data)
            ops.append({"i": i, "op": "wr", "addr": addr, "data": data})
        else:
            ops.append({"i": i, "op": "rd", "addr": addr, "expect": ref.read(addr) & M32})
    return {"seed": seed, "n_ops": n_ops, "rare_mask": rare_mask, "upto": upto, "ops": ops}


def replay(bus, test: dict) -> list[str]:
    """Apply a directed test to a bus; the reads that differ from ``expect``."""
    bad = []
    for o in test["ops"]:
        if o["op"] == "wr":
            bus.wr(o["addr"], o["data"])
        else:
            got = bus.rd(o["addr"])
            if got != o["expect"]:
                bad.append(f"op {o['i']}: read {o['addr']:#x} gave {got:#x}, expected {o['expect']:#x}")
    return bad


def write_directed(test: dict, out_dir: Path, name: str) -> list[Path]:
    """Write ``<name>.json`` and a pytest file ``test_<name>.py`` that replays it on a mock bus given by ``make_mock`` in the design's hw_checks."""
    out_dir.mkdir(parents=True, exist_ok=True)
    j = out_dir / f"{name}.json"
    j.write_text(json.dumps(test, indent=1) + "\n")
    p = out_dir / f"test_{name}.py"
    p.write_text(f'''"""Directed test written from soak seed {test["seed"]} (flow/soak.write_directed): the operations up to the first mismatch,
with the value a read must give. Replays on the design's mock bus; point ``bus`` at a simulation or the board to use it there."""
import json
from pathlib import Path

from flow import soak


def test_{name}(bus=None):
    t = json.loads((Path(__file__).with_name("{name}.json")).read_text())
    if bus is None:
        import hw_checks
        bus = hw_checks.make_mock()
    assert soak.replay(bus, t) == []
''')
    return [j, p]


def run_soak(bus, entries: list[Entry], ref_runs: dict[str, Callable[[int, int, int], tuple[int, list]]], seeds: list[int], n_ops: int,
             rare_mask: int = 0xFFFF, *, rtl_sim: Callable[[int, int, int], tuple[int, list]] | None = None, repeat_on_mismatch: bool = True,
             ref_at: Callable[[int, list[int], int], dict[int, int]] | None = None, idx_w: int = 4, **kw) -> dict:
    """N seeds on the bus. ``ref_runs``: name -> f(seed, n_ops, rare_mask) -> (signature, trace). Every seed is compared with every reference;
    a mismatch is run again on the board, simulated in RTL (``rtl_sim``, same signature) and triaged. ``ref_at`` (seed, counts, rare_mask) -> {count: sig}
    checks the checkpoints taken with ``snap_every_s`` (a keyword for ``run_one``) against the independent reference: a bad run says in which window of
    operations it first went wrong. Returns the record (a dict, JSON-able)."""
    problems = check_wrapper(bus, entries, idx_w)
    if problems:
        return {"ok": False, "problems": problems, "seeds": []}
    rows = []
    for s in seeds:
        r = run_one(bus, s, n_ops, rare_mask, **kw)
        refs = {n: f(s, n_ops, rare_mask)[0] for n, f in ref_runs.items()}
        row = {**r, "refs": refs}
        if r.get("snaps") and ref_at:
            exp = ref_at(s, [c for c, _ in r["snaps"]], rare_mask)
            row["snap_check"] = check_snaps(r["snaps"], exp, n_ops)
        if r["status"] == "done" and r["ops_done"] != n_ops:
            row["verdict"] = {"verdict": "board_fault", "why": f"done flag with {r['ops_done']} operations of {n_ops}"}
        elif r["status"] == "done" and set(refs.values()) == {r["sig"]}:
            row["verdict"] = {"verdict": "pass", "why": "board signature equals every reference"}
        else:
            again = run_one(bus, s, n_ops, rare_mask, **kw) if repeat_on_mismatch else None
            sim = rtl_sim(s, n_ops, rare_mask)[0] if rtl_sim else None
            row["repeat_sig"], row["rtl_sim_sig"] = (again or {}).get("sig"), sim
            row["verdict"] = triage(r["sig"], row.get("repeat_sig"), sim, refs)
        if row["verdict"]["verdict"] != "pass":
            sc = row.get("snap_check")
            row["first_bad_window"] = (sc or {}).get("window") or (max([c for c, _ in r.get("snaps") or []] + [0]), n_ops)
        rows.append(row)
    bad = [r for r in rows if r["verdict"]["verdict"] != "pass"]
    return {"ok": not bad, "n_seeds": len(rows), "n_ops": n_ops, "rare_mask": rare_mask, "mismatches": len(bad), "seeds": rows}
