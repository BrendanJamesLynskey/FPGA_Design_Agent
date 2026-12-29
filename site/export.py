#!/usr/bin/env python3
"""Export the site's data from committed results only: site/data/*.json.

    python3 site/export.py          # write the JSON files
    python3 site/export.py --check  # exit 1 if a committed file differs from what the results give

Every number the pages show comes from these files (site/build.py --check fails the build otherwise).
Development tasks and the hand-built T1 design only: no held-out task is read (see LEAK below).
"""
from __future__ import annotations

import csv
import hashlib
import json
import random
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "data"
COURSE = ROOT / "results" / "course"

# the held-out ids are public in split.yaml, but this exporter never reads them: only dev-labelled records
STAGE_ORDER = ["clarify", "board-and-device-planning", "rtl-design-creation", "constraints", "synthesis",
               "implementation", "timing-closure", "power-closure", "drc-closure", "configuration-and-debug"]


def jload(p):
    return json.loads(Path(p).read_text())


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def boot(per_task, seed=20261109, b=2000):
    rnd = random.Random(seed)
    n = len(per_task)
    ms = sorted(statistics.fmean(rnd.choices(per_task, k=n)) for _ in range(b))
    return [round(100 * ms[int(0.025 * b)], 1), round(100 * ms[int(0.975 * b)], 1)]


# Brief 49: the site shows only Vivado 2026.1 numbers. A run's timing, area and power come from a rebuild of that run's saved
# design on 2026.1 (results/vivado_2026_1_remeasure/dev_rebuilds.json); a run whose design files were not kept has none (withdrawn).
# The run records themselves (results/course/*/run_*.json) keep the numbers their own Vivado reported.
REBUILDS = ROOT / "results" / "vivado_2026_1_remeasure" / "dev_rebuilds.json"


def dev_rebuilds():
    return jload(REBUILDS)["runs"] if REBUILDS.exists() else {}


def dev_runs():
    runs = []
    rebuilt = dev_rebuilds()
    for p in sorted(COURSE.glob("*/run_*.json")):
        r = jload(p)
        if r.get("split") != "dev":
            continue  # never include anything not labelled development
        q = rebuilt.get(f'{r["task"]}/run_{r["run"]}') or {}
        runs.append({
            "task": r["task"], "run": r["run"], "date": r["date"], "outcome": r["outcome"],
            "escape_level": r.get("escape_level"),
            "hidden_pass": r["hidden_pass"], "tests_passed": r["hidden_tests_passed"], "tests_total": r["hidden_tests_total"],
            "agent_turns": r.get("agent_turns"), "wall_h": r.get("wall_h_total"), "tokens": r.get("tokens"),
            "plan_cost_usd": r.get("plan_cost_estimate_usd"), "model": r["model"],
            "claude_code_version": r.get("claude_code_version"), "agent_commit": r.get("agent_commit"),
            "wns_ns": q.get("wns_ns_at_100MHz_post_route"), "lut": q.get("lut"), "ff": q.get("ff"),
            "dsp": q.get("dsp"), "bram36": q.get("bram36"),
            "failure_class": (r["failure"].get("class") if isinstance(r.get("failure"), dict) else None),
            "stage_visits": r.get("stage_visits"), "questions": r.get("questions"), "gates": r.get("gates"),
            "stop": r.get("stop"), "qor": q,
        })
    return runs


def build_dev(runs):
    tasks = {}
    for r in runs:
        tasks.setdefault(r["task"], []).append(r)
    rows = []
    for t in sorted(tasks):
        rs = tasks[t]
        k = sum(1 for r in rs if r["hidden_pass"])
        rows.append({"task": t, "k": k, "n": len(rs), "outcomes": [r["outcome"] for r in rs]})
    per_task = [x["k"] / x["n"] for x in rows]
    k = sum(x["k"] for x in rows)
    n = sum(x["n"] for x in rows)
    oc = {}
    for r in runs:
        oc[r["outcome"]] = oc.get(r["outcome"], 0) + 1
    esc = {}
    for r in runs:
        if r["outcome"] == "escape":
            esc[r["escape_level"] or "unclassified"] = esc.get(r["escape_level"] or "unclassified", 0) + 1
    wall = [r["wall_h"] for r in runs if isinstance(r["wall_h"], (int, float))]
    cost = [r["plan_cost_usd"] for r in runs if isinstance(r["plan_cost_usd"], (int, float))]
    return {
        "label": "development tasks, not the held-out score",
        "runs": n, "tasks": len(rows), "hidden_pass": k, "pass_pct_runs": round(100 * k / n),
        "wilson_runs_pct": wilson(k, n),
        "pass_at_1_tasks_pct": round(100 * statistics.fmean(per_task)),
        "bootstrap_tasks_pct": boot(per_task),
        "outcomes": oc, "escape_levels": esc,         "escapes": oc.get("escape", 0),
        "mean_wall_h": round(statistics.fmean(wall), 1), "wall_n": len(wall),
        "mean_plan_cost_usd": round(statistics.fmean(cost), 2),
        "model": sorted({r["model"] for r in runs}), "dates": [min(r["date"] for r in runs), max(r["date"] for r in runs)],
        "per_task": rows,
        "runs_list": [{k2: r[k2] for k2 in ("task", "run", "outcome", "tests_passed", "tests_total", "failure_class",
                                              "wns_ns", "lut", "ff", "dsp", "bram36", "wall_h", "agent_turns")} for r in runs],
    }


def replay(runs):
    r = [x for x in runs if x["task"] == "c14_int8_dot_requant" and x["run"] == 5][0]
    v = r["stage_visits"]
    q = r["questions"]
    g = r["gates"]
    qo = r["qor"]
    facts = {
        "clarify": f"{q['asked']} questions asked; {q['answered']} answered by the model playing the customer, {q['defaulted']} defaulted; the register map was asked for and the final spec carries 11 registers.",
        "board-and-device-planning": "Architecture, clocking plan, resource budget on the xc7a100t.",
        "rtl-design-creation": "RTL, constraints and the independent bench are written; the verification stages run here, from the test plan (V0) to coverage and mutation testing (V3). V3: " + g["V3"].split(" (")[0] + "; " + g["V3"].split("; ")[-1].split(", per")[0] + ".",
        "constraints": "Pin and clock constraints checked against the board's master XDC.",
        "synthesis": "Synthesis gates: " + g["stage_gates_post_route"].split(" (")[0] + " by the end of the run.",
        "implementation": "Place and route; bitstream built.",
        "timing-closure": f"The run's timing gates passed. Its saved design rebuilt on Vivado {qo['vivado']}: post-route setup slack {qo['wns_ns_at_100MHz_post_route']:+.3f} ns, hold slack {qo['whs_ns']:+.3f} ns at 100 MHz.",
        "power-closure": f"The run's power gate passed. Rebuilt on Vivado {qo['vivado']}: vectorless power estimate {qo['power_w']:.3f} W.",
        "drc-closure": f"The run's design-rule gates passed. Rebuilt on Vivado {qo['vivado']}: {qo['lut']} LUT, {qo['ff']} FF, {qo['dsp']} DSP, {qo['bram36']} BRAM after place and route (test shell included)"
                       + (". The rebuild fails one gate added after the run: the I/O-constraint check, because the run's XDC gives slow pins invented input delays." if "io_timing_clean" in qo.get("gates_failed", []) else "."),
        "configuration-and-debug": "Stops here: " + r["stop"]["reason"] + ".",
    }
    steps = []
    for s in STAGE_ORDER:
        for i in range(v[s]):
            steps.append({"stage": s, "stage_no": STAGE_ORDER.index(s), "visit": i + 1, "visits": v[s], "fact": facts[s]})
    return {"task": r["task"], "run": r["run"], "date": r["date"], "model": r["model"], "turns": r["agent_turns"],
            "wall_h": r["wall_h"], "stages": STAGE_ORDER, "steps": steps, "hidden": f"{r['tests_passed']} of {r['tests_total']}"}


def spec_excerpt(task, paras):
    t = (ROOT / "benchmark" / "course" / "tasks" / task / "spec.md").read_text().split("\n\n")
    return "\n\n".join(t[:paras]).strip()


def examples(runs):
    by = {}
    for r in runs:
        by.setdefault(r["task"], []).append(r)
    def brief(r):
        return {k: r[k] for k in ("run", "outcome", "tests_passed", "tests_total", "failure_class", "wns_ns", "lut", "ff", "dsp",
                                  "bram36", "agent_turns", "wall_h", "questions", "gates", "stop") if k in r}
    ex = []
    for task, title, paras in (("c9_median3x3", "Median filter behind the test shell", 99),
                               ("c10_dds_sine", "Sine-wave generator behind the test shell", 2),
                               ("c14_int8_dot_requant", "INT8 dot product with requantisation", 2)):
        ex.append({"task": task, "title": title, "spec": spec_excerpt(task, paras), "runs": [brief(r) for r in by[task]]})
    c14 = jload(ROOT / "benchmark/course/tasks/c14_int8_dot_requant/hidden/spec.yaml") if False else None
    return ex


def board():
    f0a = jload(ROOT / "results/f0a_2026_1/t1_dimmer_counter_base.json")
    bring = jload(ROOT / "results/f0b_2026_1/t1_dimmer_counter_bringup.json")
    runs = [jload(p) for p in sorted((ROOT / "results/f0b_2026_1/runs").glob("*.json"))]
    base_md = (ROOT / "results/f0a_2026_1/t1_dimmer_counter.md").read_text()
    def row(label):
        m = re.search(r"^\| " + re.escape(label) + r" \| ([^|]+) \| ([^|]+) \|", base_md, re.M)
        return [m.group(1).strip(), m.group(2).strip()]
    cap = {}
    for n, duty in (("08", 8), ("40", 64), ("a0", 160)):
        rows = list(csv.reader(open(ROOT / f"results/f0b_2026_1/captures/t1_dimmer_counter_pwm_{n}.csv")))
        i = [j for j, x in enumerate(rows[0]) if "led_reg" in x or x.startswith("LED_OBUF")][0]   # 2026.1 IP-route captures name the LED bus LED_OBUF
        v = [int(r[i], 16) & 1 for r in rows[2:]]
        edges = [[0, v[0]]] + [[j, v[j]] for j in range(1, len(v)) if v[j] != v[j - 1]]
        cap[n] = {"duty": duty, "samples": len(v), "on": sum(v), "edges": edges}
        model = bring["steps"]["ila_captures"]["captures"]["pwm_" + n]["led_on_clocks_model"]
        meas = bring["steps"]["ila_captures"]["captures"]["pwm_" + n]["led_on_clocks_measured"]
        assert model == meas
        cap[n]["model_on"] = model[0]
    ts = []
    for r in runs:
        ts.append(round(sum(s.get("seconds", 0) for s in r["steps"].values() if isinstance(s, dict)), 1))
    uart = bring["steps"]["uart_tests"]
    mut = jload(ROOT / "results/04f/mutation_t1.json")
    v2 = [jload(p) for p in sorted((ROOT / "results/board_v2").glob("b2_*.json"))]
    v2runs = [jload(p) for p in sorted((ROOT / "results/board_v2/runs").glob("*.json"))]
    ab = jload(ROOT / "results/f2/agent_luna_05c2_run7_bringup.json")["run_as_written"]     # 05e: the agent's own design
    ab_steps = ab["steps"]
    agent_board = {"source": "results/f2/agent_luna_05c2_run7_bringup.json", "pass": ab["pass"], "failed_step": ab["failed_step"],
                   "uart_tests": ab_steps["uart_tests"]["tests"],
                   "uart_passed": ab_steps["uart_tests"]["tests"] - ab_steps["uart_tests"]["failures"],
                   "programmed": ab_steps["program_base"]["pass"] and ab_steps["program_ila"]["pass"]}
    # brief 349: bring-ups of agent-built designs of the December set (results/341_board_bringup/<design>/<design>_bringup.json)
    dec = []
    for p in sorted((ROOT / "results/341_board_bringup").glob("*/*_bringup.json")):
        b = jload(p)
        chk = b["steps"]["bus_checks"]["checks"]
        clean = next(c for c in chk if c["name"] == "clean_run_status")
        dec.append({"design": p.parent.name, "source": str(p.relative_to(ROOT)), "pass": b["pass"], "date": b["started"][:10],
                    "checks": len(chk), "checks_ok": sum(1 for c in chk if c["ok"]),
                    "clean_march_passes": (int(clean["detail"].split()[1], 16) >> 16) & 0xFFFF,
                    "seconds": round(b["seconds"]), "inside_roc": b["steps"]["program_base"]["conditions"]["inside_roc"]})
    agent_bringups = {"n": len(dec), "passed": sum(1 for d in dec if d["pass"]), "last_date": max(d["date"] for d in dec) if dec else None,
                      "last": dec[-1] if dec else None, "runs": dec}
    return {
        "agent_board": agent_board,
        "agent_bringups": agent_bringups,
        "design": "t1_dimmer_counter", "vivado": bring["steps"]["discover"]["vivado_version"], "part": bring["steps"]["discover"]["part"],
        "wns": row("setup WNS (ns)"), "whs": row("hold WHS (ns)"), "lut": row("LUTs"), "ff": row("FFs"), "bram": row("BRAM tiles"),
        "dsp": row("DSP48E1"), "power": row("power, total on-chip (W, vectorless)"),
        "uart_tests": uart["tests"], "uart_failures": uart["failures"], "ila_captures": 4,
        "board_runs": len(runs), "board_runs_passed": sum(1 for r in runs if r.get("pass") is True),
        "run_totals_s": ts, "pass_total_s": round(sum(s.get("seconds", 0) for s in bring["steps"].values() if isinstance(s, dict)), 1),
        "captures": cap,
        "mutants": mut["mutants"], "mutants_killed": mut["killed_by_bench"], "mutation_first_run_pct": mut["first_run"]["score_pct"],
        "mutation_survivors_first": len(mut["first_run"]["survivors"]),
        "board_v2_designs": len(v2), "board_v2_runs": len(v2runs), "board_v2_passed": sum(1 for x in v2runs if x.get("pass") is True),
        "rtl": (ROOT / "designs/t1_dimmer_counter/rtl/debounce.sv").read_text().strip(),
    }


def packs():
    t = (ROOT / "knowledge/PACKS.md").read_text()
    rows = []
    for m in re.finditer(r"^\| (`[^`]+`|\*\*[^|]+\*\*) \| ([^|]+) \| ([^|]+) \| (\d+|-) \| ([\d,-]+|-) \| ([\d,]+|see[^|]*|-) ", t, re.M):
        rows.append({"unit": m.group(1).replace("`", "").strip("*"), "name": re.sub(r"\s*\(.*", "", m.group(2)).strip(), "skills": m.group(4),
                     "bytes": m.group(6).split(" ")[0] if m.group(6)[0].isdigit() else None})
    import expertise
    c = expertise.packs_section_counts()      # (unit, section) -> skills, from the "By section" table
    return {"units": [x for x in rows if x["bytes"]], "sections": len({s for _, s in c}), "units_n": len({u for u, _ in c})}


def evaldata():
    t = (ROOT / "docs/eval/eval1_preregistration.md").read_text()
    for need in ("19 held-out tasks", "3 independent runs per task (57 runs)", "±17.5", "2,000 resamples", "seed 20261109"):
        assert need in t, need
    return {"tasks": 19, "runs_per_task": 3, "runs": 57, "resamples": 2000, "planned_halfwidth": 17.5,
            "dev_runs_for_width": 21, "dev_tasks_for_width": 11, "seed": 20261109, "seed_text": "20261109", "tag": "eval-1",
            "tool_versions": {"claude_code": "2.1.319", "icarus": "12.0", "cocotb": "2.0.1", "verilator": "5.048"},
            "model": "claude-sonnet-5-5", "oracle": "claude-haiku-5-5", "mutants_per_task": "5-8"}


# ---------------------------------------------------------------- problem catalogue (brief 09b S2)
# Development tasks get a page with spec, hidden spec, reference RTL, tests, model, mutants, a model trace and the
# development run records. Held-out tasks of v1 and the course tier: id and tier only (already public in the split
# files). Held-out tasks of v2: a count per (domain, tier) cell from the public ledger. Nothing else about them.
BENCH = ROOT / "benchmark"
SPLITS = [("v1", BENCH / "split.yaml", BENCH / "tasks"),
          ("course", BENCH / "course" / "split.yaml", BENCH / "course" / "tasks"),
          ("course", BENCH / "course" / "split_c9_c12.yaml", BENCH / "course" / "tasks")]
V2 = BENCH / "v2"
CODE_EXT = {".sv": "systemverilog", ".v": "verilog", ".py": "python"}


def _yaml(p):
    import yaml
    return yaml.safe_load(Path(p).read_text())


def ledger():
    p = V2 / "ledger.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def split_lists():
    """[(set, tier, id, 'dev'|'held_out', task_dir)] from the public split files, with the ledger's moves applied."""
    moved = {e["task"] for e in ledger() if e["kind"] == "move"}
    out = []
    for setname, f, tdir in SPLITS:
        for tier, v in _yaml(f)["tiers"].items():
            for t in v["dev"]:
                out.append((setname, tier, t, "dev", tdir / t))
            for t in v["held_out"]:
                out.append((setname, tier, t, "moved" if t in moved else "held_out", None))
    return out


DIGIT = re.compile(r"\d+")


def descriptions():
    d = {}
    for p in sorted((Path(__file__).resolve().parent / "catalogue_parts").glob("*.yaml")):
        if p.name == "example.yaml":
            continue
        d.update(_yaml(p))
    d.update({k: v for k, v in _yaml(Path(__file__).resolve().parent / "catalogue_parts" / "example.yaml").items() if k not in d})
    return d


def code_file(p, rel):
    return {"path": rel, "name": p.name, "lang": CODE_EXT.get(p.suffix, "text"), "text": p.read_text(),
            "lines": p.read_text().count("\n"), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()[:12]}


def interface(y):
    ports = [{"name": p["name"], "dir": p["dir"], "width": p["width"], "note": p.get("note", "")} for p in y["ports"]]
    regs = y["registers"].get("map") or []
    regs = [{"offset": f'{r["offset"]:#04x}' if isinstance(r["offset"], int) else str(r["offset"]), "name": r["name"],
             "access": r.get("access", ""), "bits": str(r.get("bits", ""))} for r in regs]
    params = {k: v for k, v in (y.get("parameters") or {}).items()}
    clocks = [f'{c["port"]} at {c["freq_mhz"]} MHz ({c.get("source", "")})' for c in y["clocks"]]
    rs = y["reset"]
    reset = f'{rs.get("port")}, {str(rs.get("polarity", "")).replace("_", " ")}: {rs.get("effect", "")}'
    return {"ports": ports, "registers": regs, "unmapped": y["registers"].get("unmapped", ""), "parameters": params,
            "clocks": clocks, "reset": reset, "top": y["top"]}


def flat_behaviour(b):
    """The spec.yaml behaviour section as (heading, [lines]) in file order."""
    out = []
    if isinstance(b, dict):
        for k, v in b.items():
            lines = v if isinstance(v, list) else [v]
            out.append([str(k).replace("_", " "), [str(x) if not isinstance(x, dict) else "; ".join(f"{a}: {c}" for a, c in x.items()) for x in lines]])
    elif isinstance(b, list):
        out.append(["behaviour", [str(x) for x in b]])
    return out


def check_result(tid):
    """The newest committed check_task.py result (icarus) for the reference and its mutants, or None."""
    cands = [p for p in (BENCH / "results" / "reference" / f"{tid}__icarus.json", BENCH / "course" / "results" / f"{tid}__icarus.json") if p.exists()]
    if not cands:
        return None
    rs = sorted((jload(p) | {"_path": p.relative_to(ROOT).as_posix()} for p in cands), key=lambda r: r.get("date", ""))
    r = rs[-1]
    return {"date": r.get("date"), "sim": r.get("sim"), "path": r["_path"], "ref_pass": bool(r["ref"]["pass"]),
            "ref_tests": len(r["ref"].get("tests", {})),
            "mutants": {m["name"]: {"killed": bool(m.get("killed")), "failed_tests": m.get("failed_tests", [])} for m in r.get("mutants", [])}}


import rationale  # noqa: E402  (brief 264: every published requirement carries a rationale)


def task_page(setname, tier, tid, tdir, cat, desc, runs):
    from traces import build as build_trace
    y = _yaml(tdir / "hidden" / "spec.yaml")
    spec_md = (tdir / "spec.md").read_text()
    allowed = set(DIGIT.findall(spec_md)) | set(DIGIT.findall((tdir / "hidden" / "spec.yaml").read_text()))
    for k in ("what", "where"):
        bad = [x for x in DIGIT.findall(desc[k]) if x not in allowed]
        assert not bad, (tid, k, "digits not in the spec", bad)
    mut = _yaml(tdir / "hidden" / "mutants.yaml")["mutants"]
    rel = tdir.relative_to(ROOT).as_posix()
    files = {"rtl": [code_file(p, f"{rel}/ref/rtl/{p.name}") for p in sorted((tdir / "ref" / "rtl").glob("*")) if p.is_file()],
             "tests": [code_file(tdir / "hidden" / "acceptance.py", f"{rel}/hidden/acceptance.py")],
             "model": [code_file(tdir / "hidden" / "model.py", f"{rel}/hidden/model.py")]}
    data_files = sorted(p.name for p in (tdir / "data").glob("*")) if (tdir / "data").exists() else []
    bench = _yaml(tdir / "hidden" / "bench.yaml")
    my = [r for r in runs if r["task"] == tid]
    return {
        "id": tid, "set": setname, "tier": tier, "title": y["title"], "heading": spec_md.splitlines()[0].lstrip("# ").strip(),
        "board": y["board"], "part": y["part"], "domain": cat["domain"], "survey": cat["survey"],
        "difficulty": y.get("difficulty"), "what": desc["what"].strip(), "where": desc["where"].strip(),
        "spec_md": spec_md, "data_files": data_files, "path": rel,
        "interface": interface(y), "behaviour": flat_behaviour(y.get("behaviour")),
        "requirements": rationale.attach(tid, [{"id": r["id"], "text": r["text"], "proof": r.get("proof", [])} for r in y["requirements"]]),   # brief 264
        "assumptions": [{"assumption": a.get("assumption", ""), "reason": a.get("reason", "")} for a in (y.get("assumptions") or [])],
        "resources_expected": y.get("resources_expected"), "scope": y.get("scope"),
        "bench_parameters": bench.get("parameters") or {}, "no_shell": bool(bench.get("no_shell")),
        "mutants": [{"name": x["name"], "file": x.get("file", ""), "why": x.get("why", "")} for x in mut],
        "files": files,
        "runs": [{k: r[k] for k in ("run", "date", "outcome", "escape_level", "tests_passed", "tests_total", "hidden_pass",
                                    "failure_class", "wns_ns", "lut", "ff", "dsp", "bram36", "agent_turns", "wall_h", "model",
                                    "claude_code_version")} for r in my],
        "trace": build_trace(tid, tdir),
        "check": check_result(tid),
        "showcase": tid in cat.get("_showcase", []),
    }


def december_runs():
    """task id -> the benchmark task's one run in the December fixed set (brief 333), for the problem pages."""
    out = {}
    for p in sorted((ROOT / "results/333_rate_baseline/records").glob("*/run_record.json")):
        r = jload(p)
        if r["kind"] != "bench":
            continue
        g = r.get("grader") or {}
        out[r["design"]] = {"own": bool(r.get("primary_success")), "tests": g.get("tests") or 0, "passed": g.get("tests_passed") or 0,
                            "path": p.relative_to(ROOT).as_posix()}
    return out


def catalogue(runs):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    cy = _yaml(Path(__file__).resolve().parent / "catalogue.yaml")
    desc = descriptions()
    pages, rows, held = {}, [], []
    for setname, tier, tid, status, tdir in split_lists():
        if status == "dev":
            cat = dict(cy["tasks"][tid]); cat["_showcase"] = cy["showcase"]
            pg = task_page(setname, tier, tid, tdir, cat, desc[tid], runs)
            pages[tid] = pg
            rows.append({k: pg[k] for k in ("id", "set", "tier", "title", "heading", "board", "domain", "showcase")} |
                        {"runs": len(pg["runs"]), "hidden_passes": sum(1 for r in pg["runs"] if r["hidden_pass"]),
                         "mutants": len(pg["mutants"]), "trace_steps": len(pg["trace"]["x"]) if pg["trace"] else 0})
        else:
            held.append({"id": tid, "set": setname, "tier": tier, "status": status})
    # v2: development task pages once benchmark/v2/tasks/<id> exists and the ledger lists it as development; held-out
    # tasks only as a count per (domain, tier) cell.
    v2cells = {}
    for e in ledger():
        if e["kind"] in ("draw", "family_draw"):          # brief 82R: a family draw (brief 79) counts like a block draw
            c = v2cells.setdefault(f'{e["domain"]}/{e["tier"]}', {"domain": e["domain"], "tier": e["tier"], "dev": 0, "held_out": 0})
            c["held_out"] += 1 if e["kind"] == "draw" else len(e["held_out"])
            c["dev"] += len(e["dev"])
            for dv in e["dev"]:
                tdir = V2 / "tasks" / dv["task"]
                if tdir.exists() and dv["task"] in cy["tasks"] and dv["task"] in desc:
                    cat = dict(cy["tasks"][dv["task"]]); cat["_showcase"] = cy["showcase"]
                    pg = task_page("v2", e["tier"], dv["task"], tdir, cat, desc[dv["task"]], runs)
                    pages[dv["task"]] = pg
                    rows.append({k: pg[k] for k in ("id", "set", "tier", "title", "heading", "board", "domain", "showcase")} |
                                {"runs": len(pg["runs"]), "hidden_passes": sum(1 for r in pg["runs"] if r["hidden_pass"]),
                                 "mutants": len(pg["mutants"]), "trace_steps": len(pg["trace"]["x"]) if pg["trace"] else 0})
    for e in ledger():                       # brief 83: a v2 held-out task moved to development (family re-draw)
        if e["kind"] == "move" and "manifest" in e:
            d = next(x for x in ledger() if x["kind"] == "draw" and x["held_out"]["manifest"] == e["manifest"])
            c = v2cells[f'{d["domain"]}/{d["tier"]}']
            c["held_out"] -= 1
            c["dev"] += 1
            tdir = V2 / "tasks" / e["task"]
            if tdir.exists() and e["task"] in cy["tasks"] and e["task"] in desc:
                cat = dict(cy["tasks"][e["task"]]); cat["_showcase"] = cy["showcase"]
                pg = task_page("v2", d["tier"], e["task"], tdir, cat, desc[e["task"]], runs)
                pages[e["task"]] = pg
                rows.append({k: pg[k] for k in ("id", "set", "tier", "title", "heading", "board", "domain", "showcase")} |
                            {"runs": len(pg["runs"]), "hidden_passes": sum(1 for r in pg["runs"] if r["hidden_pass"]),
                             "mutants": len(pg["mutants"]), "trace_steps": len(pg["trace"]["x"]) if pg["trace"] else 0})
    held_ids = {h["id"] for h in held}
    assert not held_ids & set(pages), "a held-out task has a page"
    dec = december_runs()
    for tid, pg in pages.items():
        pg["december"] = dec.get(tid)
    for r in rows:
        r["december"] = r["id"] in dec
    idx = {
        "domains": cy["domains"], "boards": cy["boards"], "showcase": cy["showcase"], "tasks": rows,
        "held_out": [h for h in held if h["status"] == "held_out"], "moved": [h for h in held if h["status"] == "moved"],
        "v2_cells": sorted(v2cells.values(), key=lambda c: (c["domain"], c["tier"])),
        "counts": {"dev_pages": len(pages), "v1_dev": sum(1 for r in rows if r["set"] == "v1"),
                   "course_dev": sum(1 for r in rows if r["set"] == "course"), "v2_dev": sum(1 for r in rows if r["set"] == "v2"),
                   "held_listed": sum(1 for h in held if h["status"] == "held_out"), "moved": sum(1 for h in held if h["status"] == "moved"),
                   "v2_held_out": sum(c["held_out"] for c in v2cells.values()), "with_runs": sum(1 for r in rows if r["runs"]), "december_runs": sum(1 for r in rows if r["december"]),
                   "mutants": sum(r["mutants"] for r in rows)},
    }
    return idx, pages


RIG_WHAT = {  # one line per mutant of the CDC soak rig (hil/cdc_soak/README.md)
    "M1": "two flops, no ASYNC_REG", "M1b": "one flop, no synchroniser", "M2": "one asynchronous bit into two flops, compared",
    "M3": "binary counter crossed bit by bit", "M4": "two toggles XORed before the synchroniser", "M5": "one-cycle pulse into a level synchroniser",
    "M6a": "Gray bus with no max-delay or bus-skew exception", "M7": "two flags synchronised separately, then compared",
    "M8": "source reset clears a destination register", "M9": "async FIFO reset on the write side only",
    "M10": "raw reset released asynchronously into destination flops", "M11": "2-phase handshake, source side reset alone",
}


def flow_notes():
    """Data for flow-notes.html: the XPM probe, the CDC mutant table (rig and gate) and the synchroniser-tearing model."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import flow_model
    inp = jload(ROOT / "results" / "vivado_2026_1_remeasure" / "xpm_probe.json")     # brief 49: the QR1 probe re-measured on 2026.1
    gate = {r["fixture"].lower(): r for r in jload(ROOT / "results" / "16_cdc_gate_2026_1" / "mutant_table.json")["rows"]}
    rig = jload(ROOT / "hil" / "cdc_soak" / "results" / "cdc_rig_sim.json")["variants"]
    rows = []
    for k, what in RIG_WHAT.items():
        g = gate.get(k.lower())
        # brief 49: a rig-only mutant's report_cdc verdict came from the rig build on an earlier release: withdrawn (None)
        rep = g["report_cdc_alone_flags"] if g else None
        rig_err = sum(c["errors"] for c in rig[k]["copies"])
        rows.append({"id": k, "what": what, "report_cdc": rep, "rig_sim": rig_err > 0,
                     "gate_sim": g["sim_flags"] if g else None, "gate": g["gate_flags"] if g else None, "ported": g is not None})
    mut = [r for r in gate.values() if r["kind"] == "mutant"]
    cor = [r for r in gate.values() if r["kind"] == "correct"]
    xp = inp["xpm_probe"]
    return {
        "xpm": xp,
        "mutants": rows,
        "counts": {"ported": len(mut), "report_cdc_flags": sum(r["report_cdc_alone_flags"] for r in mut),
                   "gate_flags": sum(r["gate_flags"] for r in mut), "correct": len(cor),
                   "correct_pass": sum(not r["gate_flags"] for r in cor), "rig_mutants": len(rows),
                   "rig_sim_flags": sum(r["rig_sim"] for r in rows)},
        "tear": flow_model.export(),
    }


def blockdesigns():
    """Every designs/*/blockdesign.yaml that has been generated: its graph, merged with its build (flow/blockdesign)."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from flow.blockdesign import viewer
    out = [viewer.load_graph(p.parent) for p in sorted((ROOT / "designs").glob("*/blockdesign.yaml")) if (p.parent / "gen" / "graph.json").is_file()]
    return {"designs": out}


def main():
    runs = dev_runs()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import agent_arch
    import expertise
    cat, pages = catalogue(runs)
    out = {"dev": build_dev(runs), "replay": replay(runs), "examples": examples(runs), "board": board(),
           "packs": packs(), "eval": evaldata(), "catalogue": cat, "flow_notes": flow_notes(),
           "skills": expertise.skills_doc(), "expertise": expertise.build()}
    out["dev"]["rebuild_vivado"] = jload(REBUILDS)["vivado"] if REBUILDS.exists() else None   # the release the saved designs were rebuilt on
    out["agent_graph"] = agent_arch.build(out["replay"], out["skills"])     # brief 43: the agent's graph, roles and two replays, from the code
    import separation
    out["separation"] = separation.build()                              # brief 263: the who-sees-what matrix, from the role jails
    import loop
    out["loop"] = loop.build(dict(out["agent_graph"], vivado=out["board"]["vivado"]))     # brief 47: the home page's feedback loop
    import showcase
    out["showcase"] = showcase.build()                                   # brief 61: the Showcase section, from site/showcase/*.yaml
    import story
    out["story"] = story.build()                                         # brief 76: how the agent was built, from site/story/story.yaml
    import verification
    out["verification"] = verification.build()                          # brief 81: how the designs are verified, from site/verification/verification.yaml
    import traceability
    out["traceability"] = traceability.build()                          # brief 116: specification-to-evidence matrices, from flow/trace_v1.py
    import verified
    out["verified"] = verified.build()                                  # brief 144: the verification records' labels, from <dir>/verified.json
    import worked
    out["kr260"] = worked.build()                                       # brief 117: the worked example, from site/worked/worked.yaml and the committed records
    out["blockdesigns"] = blockdesigns()                                # brief 65A: every block design's graph, with its build
    out.update({f"tasks/{k}": v for k, v in pages.items()})
    (OUT / "tasks").mkdir(exist_ok=True)
    bad = 0

    def emit(items):
        nonlocal bad
        for k, v in items.items():
            s = json.dumps(v, indent=1, sort_keys=True) + "\n"
            p = OUT / f"{k}.json"
            if "--check" in sys.argv:
                if not p.exists() or p.read_text() != s:
                    print("stale:", p)
                    bad = 1
            else:
                p.write_text(s)
    emit(out)
    import changes
    emit({"changes": changes.build()})                                  # brief 237: what changed since 23 November, from site/changes/changes.yaml
    import stand
    emit({"stand": stand.build()})                                      # brief 347: "where we stand" and the fixed-set section, from site/stand/stand.yaml and the run records
    import journey
    emit({"journey": journey.build()})                                  # brief 414: the pictures, from the run records; reads board.json, written just above
    import aims
    import short
    emit({"aims": aims.build(), "short": short.build()})             # brief 436: the aims (home and why.html) and the figures in short (Results)
    import what_ran
    emit({"what_ran": what_ran.build()})                              # brief 454: which checks ran in the measured runs (/how and /results)
    import practices
    import ideas
    emit({"practices": practices.build(), "ideas": ideas.build()})      # brief 457: how a good team works, and the ideas not yet tested
    import navigator_page
    emit({"navigator": navigator_page.build()})                        # brief 476: what the Navigator is for, with pictures of the page
    import gains
    emit({"gains": gains.build()})                                      # brief 414: what a business would gain (home and why.html)
    import home, runfull                                                # brief 417: the home page's words and the one complete run
    emit({"home": home.build(), "fullrun": runfull.build()})            # read board.json and journey.json, written above
    import questions                                                    # brief 402: "Have you tried ...?", site/questions/questions.yaml
    emit({"questions": questions.build()})
    import why                                                          # brief 193: "Why FPGA Force", site/why/why.yaml; reads the data files
    emit({"why": why.build()})                                          # written just above, so it comes last (one export run is enough)
    extra = sorted(set(p.stem for p in (OUT / "tasks").glob("*.json")) - set(pages))
    if extra:
        print("task data with no development page (delete it):", extra)
        bad = 1
    sys.exit(bad)


if __name__ == "__main__":
    main()
