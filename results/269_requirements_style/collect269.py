"""Brief 269: rebuild summary.json from the corpus run and the label scores (no model).

    python -m flow.req_style --corpus --json results/269_requirements_style/corpus.json
    python tools/req_style/score_labels.py <private labels.json> <sample40.json> --out results/269_requirements_style/scores.json
    python tools/req_style/score_labels.py <private labels.json> <sample40.json> --key breaks_pass2 --out results/269_requirements_style/scores_pass2.json
    python results/269_requirements_style/collect269.py
"""
from __future__ import annotations

import json
from pathlib import Path

D = Path(__file__).resolve().parent


def main() -> None:
    corpus = json.loads((D / "corpus.json").read_text())
    c = corpus["counts"]
    out = {"rules_version": corpus["rules_version"], "designs": len([d for d in corpus["designs"] if "counts" in d]), "requirements": c["requirements"], "with_a_finding": c["with_a_finding"],
           "findings": c["findings"], "rows_per_rule": c["rows_per_rule"], "ears": c["ears"], "ears_rewrite_offered": c["ears_rewrite_offered"], "doubtful_rows": c["doubtful_rows"]}
    for name, f in (("pass1", "scores.json"), ("pass2", "scores_pass2.json")):
        s = json.loads((D / f).read_text())
        out[f"labels_{name}"] = {"sample": s["sample"], "ears_agreement": s["ears_agreement"],
                                 "rules": {k: {x: v[x] for x in ("tp", "fp", "fn", "labelled_positives", "precision", "recall")} for k, v in s["rules"].items()}}
    live = {}
    for k in ("before", "after"):
        r = json.loads((D / "live" / k / "build" / "requirements" / "readiness.json").read_text())["rounds"][0]
        live[k] = {"blocking_questions": len(r["questions"]) if k == "before" else len([q for q in r["questions"]]), "style_questions": len((r.get("style") or {}).get("questions") or [])}
        live[k]["model_calls"] = json.loads((D / "live" / k / "build" / "requirements" / "readiness.json").read_text())["model_calls"]
    out["live"] = live
    (D / "summary.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
