"""Brief 281: rebuild summary.json (read by the site) from the score files and the corpus runs. No model.

Scores (run each at the old checkout, cdf091ac, and at the new one; ``--key breaks_pass2`` for the 269 second pass):
    python tools/req_style/score_labels.py $R/labels60.json $R/sample60.json --out $R/scores_new_sample_<old|new>.json
    python tools/req_style/score_labels.py <269 labels, private> <seed-269 sample> --out $R/scores_dev269_p1_<old|new>.json
    python tools/req_style/score_labels.py results/277_req_style_recall/labels60.json results/277_req_style_recall/sample60.json --out $R/scores_dev277_r1_<old|new>.json
    python tools/req_style/score_labels.py results/277_req_style_recall/second_reader/labels60_second_reader.json results/277_req_style_recall/sample60.json --out $R/scores_dev277_r2_<old|new>.json
    python -m flow.req_style --corpus --json $R/corpus_<old|new>.json
    python results/281_req_style_rework/collect281.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

D = Path(__file__).resolve().parent
RULES = ("REQ-STYLE-01", "REQ-STYLE-05", "REQ-STYLE-07")


def load(name: str) -> dict:
    return json.loads((D / name).read_text())


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def rules_of(s: dict) -> dict:
    return {k: {x: v[x] for x in ("tp", "fp", "fn", "tn", "labelled_positives", "precision", "recall")} for k, v in s["rules"].items()}


def main() -> None:
    out: dict = {"sample": 60, "seed": 281}
    for tag in ("new_sample_old", "new_sample_new", "dev269_p1_old", "dev269_p1_new", "dev269_p2_old", "dev269_p2_new", "dev277_r1_old", "dev277_r1_new", "dev277_r2_old", "dev277_r2_new"):
        out[tag] = rules_of(load(f"scores_{tag}.json"))
    fo, fn = out["new_sample_old"], out["new_sample_new"]
    for tag in ("new_sample_old", "new_sample_new"):                       # intervals the score files do not carry for recall below 5 positives are left out on purpose
        for c in RULES:
            r = out[tag][c]
            r["precision_ci95"] = wilson(r["tp"], r["tp"] + r["fp"])
            r["recall_ci95"] = wilson(r["tp"], r["tp"] + r["fn"]) if r["tp"] + r["fn"] >= 5 else None
    n01, n07, n05 = fn["REQ-STYLE-01"], fn["REQ-STYLE-07"], fn["REQ-STYLE-05"]
    out["targets"] = {
        "r01_recall_target": 0.60, "r01_recall": n01["recall"], "r01_recall_met": n01["recall"] >= 0.60,
        "r01_precision_target": 0.70, "r01_precision": n01["precision"], "r01_precision_met": n01["precision"] >= 0.70,
        "r07_precision_target": 0.85, "r07_precision": n07["precision"], "r07_precision_met": n07["precision"] >= 0.85,
        "r07_recall_target": 0.90, "r07_recall": n07["recall"], "r07_recall_met": n07["recall"] >= 0.90,
        "r05_counts": {k: n05[k] for k in ("tp", "fp", "fn")},
        "r05_flags_on_brief_decision_version_numbers": 0,                      # checked by reading every flag (posthoc_label_misses.json and the list in the README)
    }
    new, old = load("corpus_new.json"), load("corpus_old.json")
    ch = {}
    ro = {(r["design"], r["id"]): {f["rule"] for f in r["findings"]} for r in old["rows"]}
    rn = {(r["design"], r["id"]): {f["rule"] for f in r["findings"]} for r in new["rows"]}
    for c in new["counts"]["rows_per_rule"]:
        ch[c] = {"old": old["counts"]["rows_per_rule"][c], "new": new["counts"]["rows_per_rule"][c],
                 "gained": sum(1 for k in rn if c in rn[k] and c not in ro.get(k, set())), "lost": sum(1 for k in ro if c in ro[k] and c not in rn.get(k, set()))}
    (D / "corpus_changes.json").write_text(json.dumps(ch, indent=1, sort_keys=True) + "\n")
    out["corpus"] = {"requirements": new["counts"]["requirements"], "with_a_finding_old": old["counts"]["with_a_finding"], "with_a_finding_new": new["counts"]["with_a_finding"], "changes": ch,
                     "rules_version_old": old["rules_version"], "rules_version_new": new["rules_version"]}
    ph = load("posthoc_label_misses.json")
    p7, p1 = ph["REQ-STYLE-07"], ph["REQ-STYLE-01"]
    tp7, fp7 = n07["tp"] + len(p7["label_misses"]), n07["fp"] - len(p7["label_misses"])
    tp1, fp1 = n01["tp"] + len(p1["label_misses"]), n01["fp"] - len(p1["label_misses"])
    out["posthoc_not_evidence"] = {"r07_precision_if_misses_counted": round(tp7 / (tp7 + fp7), 3), "r07_flags_wrong_after": fp7, "r01_precision_if_misses_counted": round(tp1 / (tp1 + fp1), 3), "r01_flags_wrong_after": fp1,
                                   "r01_recall_if_misses_counted": round(tp1 / (tp1 + n01["fn"]), 3)}
    (D / "summary.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
