#!/usr/bin/env python3
"""Brief 318: extract the test items from the saved records (rules in PREREG.md). Writes items.json. No model call.

    python3 results/318_know_how_maps/extract_items.py        (from the repo root)
"""
from __future__ import annotations

import glob
import json
import random
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RES = ROOT / "results"


def key_of(text: str) -> str:
    t = text.lower()
    t = " ".join("<path>" if "/" in w else w for w in t.split())
    t = re.sub(r"\d+", "0", t)
    return re.sub(r"\s+", " ", t).strip()[:140]


class Items:
    def __init__(self) -> None:
        self.by_key: dict[str, dict] = {}
        self.order: list[str] = []

    def add(self, kind: str, text: str, source: str, group: str) -> None:
        text = " ".join(text.split())
        if not text:
            return
        k = key_of(text)
        if k not in self.by_key:
            self.by_key[k] = {"kind": kind, "text": text, "sources": [], "groups": []}
            self.order.append(k)
        it = self.by_key[k]
        if source not in it["sources"]:
            it["sources"].append(source)
        if group not in it["groups"]:
            it["groups"].append(group)


def as_list(x) -> list[str]:
    return [x] if isinstance(x, str) else list(x or [])


def from_pilots(items: Items) -> None:
    for brief in ("307_failed_pilots_cc", "310_failed_pilots_rerun"):
        for f in sorted(glob.glob(str(RES / brief / "*" / "run*" / "summary.json"))):
            p = Path(f)
            design, run = p.parent.parent.name, p.parent.name
            src = f"{brief.split('_')[0]}/{design}/{run}"
            grp = f"{brief.split('_')[0]}:{design}"
            s = json.loads(p.read_text())
            rr = json.loads((p.parent / "run_record.json").read_text())
            stop = s.get("stop") or ""
            if stop and not stop.startswith("paused"):
                items.add("stop", stop, src, grp)
            sd = s.get("stop_detail") or {}
            for ln in as_list(sd.get("last_fails")):
                items.add("line", ln, src, grp)
            for ln in as_list((sd.get("last_failed_gate") or {}).get("fails")):
                items.add("line", ln, src, grp)
            for e in s.get("routing_events", []):
                if e.get("event") == "report_gates_checked" and e.get("blocked"):
                    for ln in as_list(e.get("text")):
                        items.add("line", ln, src, grp)
            for g in ((rr.get("final_gates_json") or {}).get("failed_gates") or []):
                items.add("gate", g.replace("_", " "), src, grp)


def from_309(items: Items) -> None:
    d = json.loads((RES / "309_pilot_stop_causes" / "recheck.json").read_text())
    for row in d["rows"]:
        for ln in as_list(row.get("text")):
            items.add("line", ln, f"309/{row['run']}", f"309:{row['run']}")


def from_ooc(items: Items) -> None:
    for brief, rec in (("312_lutram_fifo_segmentation", "records_followup"), ("313_cg_overridden_cdc_rows", "records")):
        base = RES / brief / rec
        verdicts = json.loads((base / "gate_verdicts.json").read_text())
        n = brief.split("_")[0]
        for cfg in sorted(verdicts):
            v = verdicts[cfg]
            if v.get("pass"):
                continue
            for code in v.get("failures") or []:
                items.add("gate", f"gate code {code} in an out-of-context synthesis of a distributed-RAM async FIFO", f"{n}/{cfg}", f"{n}:ooc")
            rows = base / cfg / "exceptions_ignored_rows.txt"
            if rows.is_file():
                lines = {ln.split(None, 1)[0]: ln for ln in rows.read_text().splitlines() if ln.strip() and ln.split(None, 1)[0].isdigit()}
                for r in v.get("ignored_rows_failed") or []:
                    if str(r) in lines:
                        items.add("line", "EXC-IGNORED ignored exception row " + lines[str(r)].split(None, 1)[1][:300], f"{n}/{cfg}", f"{n}:ooc")


def spec_items() -> list[dict]:
    out = []
    for d in sorted((ROOT / "pilots" / "209").glob("p[1-6]_*")):
        t = (d / "spec.md").read_text()
        out.append({"kind": "spec", "text": t[:6000], "sources": [f"pilots/209/{d.name}/spec.md"], "groups": [f"spec:{d.name}"]})
    return out


def main() -> None:
    items = Items()
    from_pilots(items)
    from_309(items)
    from_ooc(items)
    fail = [items.by_key[k] for k in items.order]
    n_all = len(fail)
    if n_all > 150:
        ids = list(range(n_all))
        keep = sorted(random.Random(318).sample(ids, 150))
        fail = [fail[i] for i in keep]
    out = []
    for i, it in enumerate(fail, 1):
        out.append({"id": f"F{i:03d}", **it})
    for i, it in enumerate(spec_items(), 1):
        out.append({"id": f"S{i:02d}", **it})
    (HERE / "items.json").write_text(json.dumps({"n_failure_before_sampling": n_all, "items": out}, indent=1) + "\n")
    print("failure items", len(fail), "(before sampling", n_all, ") spec items", len(out) - len(fail))


if __name__ == "__main__":
    main()
