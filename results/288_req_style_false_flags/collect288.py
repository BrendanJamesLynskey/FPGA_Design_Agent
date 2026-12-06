"""Brief 288: rebuild summary.json (read by the site) from the score files and the two corpus runs. No model.

Run from the repository root; ``old`` is origin/main 4b91b79f1 (rules 1.2), ``new`` is this branch (rules 1.3).
    S=results/277_req_style_recall; T=results/281_req_style_rework; R=results/288_req_style_false_flags
    python tools/req_style/score_labels.py $S/labels60.json $S/sample60.json --out $R/scores_dev277_r1_<old|new>.json
    python tools/req_style/score_labels.py $S/second_reader/labels60_second_reader.json $S/sample60.json --out $R/scores_dev277_r2_<old|new>.json
    python tools/req_style/score_labels.py $T/labels60.json $T/sample60.json --out $R/scores_dev281_r1_<old|new>.json
    python tools/req_style/score_labels.py $T/second_reader/labels60_second_reader.json $T/sample60.json --out $R/scores_heldout281_r2_<old|new>.json   # once, at the end
    python -m flow.req_style --corpus --json $R/corpus_<old|new>.json
    python results/288_req_style_false_flags/collect288.py
"""
from __future__ import annotations

import json
from pathlib import Path

D = Path(__file__).resolve().parent
RULES = ("REQ-STYLE-01", "REQ-STYLE-05")
SETS = ("dev277_r1", "dev277_r2", "dev281_r1", "heldout281_r2")


def load(name: str) -> dict:
    return json.loads((D / name).read_text())


def flags(name: str) -> set[tuple[str, str, str, str]]:
    return {(r["design"], f["id"], f["rule"], f["match"]) for r in load(name)["rows"] for f in r["findings"]}


def main() -> None:
    out: dict = {}
    for tag in SETS:
        for v in ("old", "new"):
            s = load(f"scores_{tag}_{v}.json")
            out[f"{tag}_{v}"] = {c: {x: s["rules"][c][x] for x in ("tp", "fp", "fn", "tn", "labelled_positives", "precision", "recall")} for c in RULES}
    fo, fn = flags("corpus_old.json"), flags("corpus_new.json")
    out["corpus"] = {"requirements": load("corpus_new.json")["counts"]["requirements"],
                     "flags_lost": len(fo - fn), "flags_gained": len(fn - fo),
                     "old": {c: load("corpus_old.json")["counts"]["rows_per_rule"].get(c) for c in RULES},
                     "new": {c: load("corpus_new.json")["counts"]["rows_per_rule"].get(c) for c in RULES},
                     "lost_by_rule": {c: sum(1 for x in fo - fn if x[2] == c) for c in RULES}}
    (D / "summary.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
