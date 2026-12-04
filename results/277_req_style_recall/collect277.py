"""Brief 277: rebuild summary.json (read by the site) from the score files and the corpus runs. No model.

    python tools/req_style/score_labels.py $R/labels60.json $R/sample60.json --out $R/scores_fresh_<old|new>.json     # code at each state
    python -m flow.req_style --corpus --json $R/corpus_<old|new>.json
    python results/277_req_style_recall/collect277.py
"""
from __future__ import annotations

import json
from pathlib import Path

D = Path(__file__).resolve().parent


def load(name: str) -> dict:
    return json.loads((D / name).read_text())


def main() -> None:
    out: dict = {"sample": 60, "seed": 277}
    for tag in ("fresh_old", "fresh_new", "dev_old", "dev_new"):
        s = load(f"scores_{tag}.json")
        out[tag] = {k: {x: v[x] for x in ("tp", "fp", "fn", "tn", "labelled_positives", "precision", "recall")} for k, v in s["rules"].items()}
    new, old = load("corpus_new.json")["counts"], load("corpus_old.json")["counts"]
    out["corpus"] = {"requirements": new["requirements"], "old_rows_per_rule": old["rows_per_rule"], "new_rows_per_rule": new["rows_per_rule"], "changes": load("corpus_changes.json")}
    fo, fn = out["fresh_old"], out["fresh_new"]
    out["targets"] = {"negatives_recall_target": 0.85, "negatives_recall_old": fo["REQ-STYLE-08"]["recall"], "negatives_recall_new": fn["REQ-STYLE-08"]["recall"],
                      "negatives_met": fn["REQ-STYLE-08"]["recall"] >= 0.85,
                      "vague_recall_target": 0.70, "vague_recall_old": fo["REQ-STYLE-01"]["recall"], "vague_recall_new": fn["REQ-STYLE-01"]["recall"],
                      "vague_met": fn["REQ-STYLE-01"]["recall"] >= 0.70,
                      "rules_under_0_90_precision_new": [k for k, v in fn.items() if v["precision"] is not None and v["precision"] < 0.9 and v["labelled_positives"] >= 5],
                      "rules_under_0_90_precision_counts_only_new": [k for k, v in fn.items() if v["precision"] is not None and v["precision"] < 0.9 and v["labelled_positives"] < 5]}
    (D / "summary.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
