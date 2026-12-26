"""Data for the pictures of brief 414: one request through the stages (home), every run of the fixed set as a square (home, results) and the
hidden tests task by task (results).

    site/data/journey.json     what the pages read (written by site/export.py)

Everything is read from committed records: the order and result of each stage visit from ``stage_visit_results`` in a run record, the board run from
its bring-up record, the two rounds from flow/detectable.py (round one as scored again by round two's rules). The words are written here; a sentence
that states a result is built only when the record says so, and an assertion stops the build when it no longer does.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import agent_arch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

REACHED = "results/333_rate_baseline/attempt2_pre340/records/p2_bram_rom_r1/run_record.json"      # the run whose bitstream went to the board
BOARD = "results/341_board_bringup/p2_bram_rom_r1/p2_bram_rom_r1_bringup.json"
STOPPED = "results/333_rate_baseline/records/p2_bram_rom_r3/run_record.json"                       # the same request, stopped at the constraints
REQUEST = "pilots/209/p2_bram_rom/spec.md"

DOES = ["The agent asks about what the request leaves open.", "It plans the architecture, the clocks and the pins.",
        "Separate agents write the tests and the design, and the simulator runs them.", "It writes the timing and pin constraints.",
        "Vivado turns the design into logic cells.", "Vivado places the cells and routes the wires.", "Code reads the timing report.",
        "Code reads the power report.", "Code reads the design-rule and clock-crossing reports."]
PERSON, BOARD_ROW = 9, 10
ROWS = agent_arch.STAGE_WORDS[:9] + ["A person approves", "On the board"]


def jload(rel):
    return json.loads((ROOT / rel).read_text())


# why the agent asked for its own plan to change, in plain words, each tied to the recorded reason
WHY_BACK = [("is not a clock output pin", "the plan named the wrong pin for one of the clocks"),
            ("report_cdc raised", "a signal crossed between two clocks without protection")]


def steps(rec: dict, routing: list[dict]) -> list[dict]:
    V = rec["stage_visit_results"]
    back = [e for e in routing if e["event"] == "arch_change_requested"]
    out, seen = [], set()
    for k, v in enumerate(V):
        n, nxt = v["n"], V[k + 1]["n"] if k + 1 < len(V) else None
        cap = f"{ROWS[n]}. " + (DOES[n] + " " if n not in seen else "Another try. ")
        seen.add(n)
        if nxt is not None and nxt < n:
            ev = back.pop(0)
            assert (ev["from_stage"], ev["to_stage"]) == (n, nxt), "every way back is a recorded request to change the plan"
            why = next(w for key, w in WHY_BACK if key in ev["reason"])
            cap += f"The agent asks to change its own plan, because {why}. The work goes back to the plan."
        elif v["passed"]:
            cap += "The checks pass."
        elif nxt is None:
            cap += "A check fails again and the tries at this stage are used up, so the run stops without a bitstream."
        else:
            assert nxt == n
            cap += "A check does not pass, so the stage is tried again."
        out.append({"row": n, "ok": bool(v["passed"]), "cap": cap})
    assert not back
    return out


def summary(rel: str) -> list[dict]:
    f = ROOT / rel.replace("run_record.json", "summary.json")
    return json.loads(f.read_text()).get("routing_events") or []


def journey() -> list[dict]:
    a, b = jload(REACHED), jload(STOPPED)
    board = jload(BOARD)
    assert a["design"] == b["design"] == "p2_bram_rom", "both attempts are at the same request"
    assert a["reached_stage9_pause"] and a["all_stage_gates_pass"] and a["bitstream_built"]
    assert not b["reached_stage9_pause"] and not b["bitstream_built"] and b["stop_detail"]["kind"] == "visit_limit"
    last = jload("site/data/board.json")["agent_bringups"]["last"]
    assert last["source"] == BOARD and last["pass"] and last["checks_ok"] == last["checks"], "the board run passed every one of its checks"
    assert a["run_id"] in (ROOT / "results/341_board_bringup/README.md").read_text(), "the bring-up names this run"
    assert board
    good = steps(a, summary(REACHED))
    good.append({"row": PERSON, "ok": True, "cap": "The bitstream is ready and the run pauses. Nothing is loaded into a board until a person says yes."})
    good.append({"row": BOARD_ROW, "ok": True, "cap": "The board step is started separately, at the owner's request, not by the agent carrying on. On the board, the design passes every one of the agent's own checks. The full-length memory test in the "
                 "request has not been run there."})
    return [{"id": "reached", "button": "An attempt that reached a board", "steps": good, "source": REACHED},
            {"id": "stopped", "button": "An attempt that stopped", "steps": steps(b, summary(STOPPED)), "source": STOPPED}]


def rounds() -> dict:
    """Each run of the fixed set, both rounds, as one of: both (own checks and every hidden test), own (own checks only), no (own checks not passed)."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from flow import detectable
    obs = detectable.observations()
    out = []
    for n, title in ((1, "First round"), (2, "Second round, later version")):
        pil, dev = [], []
        for d, o in sorted(obs.items()):
            for k, own in enumerate(o["own"][n]):
                if o["set"] == "bench":
                    both = o["both"][n][k]
                    assert not (own and not both and o["share"][n][k] == 1.0)
                    dev.append({"task": d, "state": "both" if both else "own" if own else "no"})
                else:
                    pil.append({"task": f"{d}, run {k + 1}", "state": "unpub" if own else "no"})
        order = ["both", "own", "unpub", "no"]
        out.append({"title": title, "pilots": sorted(pil, key=lambda r: order.index(r["state"])), "dev": sorted(dev, key=lambda r: order.index(r["state"]))})
    cmp_ = jload("results/361_rate_round2/comparison.json")
    own, both = cmp_["primary: own gates, all runs"], cmp_["key secondary: both, development tasks"]
    for i, side in enumerate(("before", "after")):                         # the squares add up to the published comparison
        r = out[i]
        assert sum(x["state"] != "no" for x in r["pilots"] + r["dev"]) == own[side]
        assert sum(x["state"] == "both" for x in r["dev"]) == both[side]
    assert own["verdict"] == both["verdict"] == "not separable", "the caption says that no gain was shown"
    share = [{"task": d, "first": round(100 * o["share"][1][0], 1), "second": round(100 * o["share"][2][0], 1)} for d, o in sorted(obs.items()) if o["set"] == "bench"]
    down, up = sum(r["second"] < r["first"] for r in share), sum(r["second"] > r["first"] for r in share)
    assert 0 < up < down < len(share) - up - down, "the results page says: most tasks did not move, more went down than up"
    share.sort(key=lambda r: (r["second"] - r["first"], r["task"]))
    return {"rounds": out, "share": share}


def build() -> dict:
    return {"rows": ROWS, "runs": journey(), "request": REQUEST, "board": BOARD, **rounds()}
