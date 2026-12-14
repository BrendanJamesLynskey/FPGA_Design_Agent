# Brief 318 report: do two small know-how maps pick better skills than the current index?

Plain headline: **no detectable gain: on 43 saved pilot failures a lookup from gate codes to skills returned the labelled skills less often than the current index (recall at six 0.085 against 0.381), the two together were no better than the index alone (0.396, a difference below the 0.149 that 43 items can detect), and a lookup of the most similar past failure scored 0.679 but only 0.485 when the neighbour had to come from another design (below the threshold), so nothing is wired into the flow.** Model work: Sonnet 5.5 built and labelled, Opus 5.5 labelled blind; no model produced a score. No Vivado, no board, no agent run.

Interview note: the owner asked whether a knowledge graph would help the know-how. The cheap, testable form of that idea (two flat lookups with a source on every edge, scored against labelled failures before anything was built) gave a plain null, and the test also showed why: most failures name no code that any skill names, and the labels favour process skills over code-specific ones. A graph database would have been built on the same two edge types.
How to say it: "tested the graph idea as two lookups on saved failures, labels fixed first and a second model labelling blind; the lookups lost to the existing search, the pooled version tied, and the one structure that looked good (nearest past failure) lost most of its edge once the neighbour had to be from another design."

Executor: Sonnet 5.5, 2026-12-14 (stamps from `date`). Branch `b318-maps` from main `b90f2f861`; private repository PR 128 (commit `30c1ad5576508fa2ba70760255b838027eed829a`, no CI there). Results: [results/318_know_how_maps/README.md](../results/318_know_how_maps/README.md). Pre-registration committed 10:58 UTC (`eaa504a0f`), before any map existed or any retrieval was scored.

## Done

1. **Related structures, one paragraph each** (typed graph and ontologies, decision tables and rule engines, case-based reasoning, taxonomies and facets, graph-filtered vector search, FMEA-style tables, symbol and code indexes): what each would hold, who reads it, cost, how it would be measured; arms A to D chosen from it ([related_structures.md](../results/318_know_how_maps/related_structures.md)).
2. **Pre-registered** the test set (43 failure items from the saved records of 307, 309, 310, 312 and 313 after deduplication; 6 pilot specs), the labelling by two models, the four arms, recall and precision at six with bootstrap intervals, the leakage rule and the decision rule; then fixed the items and labels (committed before any map existed), and stated the minimum detectable difference (0.149 for failures, 0.400 for specs).
3. **Labels:** labeller 1 (this executor) from the text and the fixes; labeller 2 (Opus 5.5, blind, subscription login, `apiKeySource` none on all 49 calls). Agreement: mean Jaccard 0.421, 48 of 49 items share a skill; union used.
4. **Maps** in the private repository (`maps/m1_features.yaml`: 19 features; `maps/m2_failure_codes.yaml`: 90 codes, 16 gates, with the owning stage), each edge with its source, built by `agent/core/know_how_maps.py` from skill text, `SECTIONS.yaml` and this repository's documentation; validator and tests in both repositories.
5. **Replay and scoring** (`replay.py`): arms A (current index), B (map), C (map then index), D (case-based, leave one out) and D' (neighbour from another source group), with per-item results in skill names only.

## Results (43 failure items)

| Arm | recall@6 | precision@6 | difference from A (95 % interval) |
|---|---|---|---|
| A, current index | 0.381 | 0.380 | |
| B, map alone | 0.085 | 0.134 | -0.295 (-0.369 to -0.217) |
| C, map then index | 0.396 | 0.395 | +0.015 (-0.019 to +0.058) |
| D, case-based, leave one out | 0.679 | 0.678 | +0.298 (+0.209 to +0.388) |
| D', neighbour from another group | 0.485 | 0.484 | +0.105 (+0.019 to +0.186) |

Minimum detectable difference 0.149 (assumed SD 0.35; 0.121 with the observed SD of D', which still exceeds +0.105). Leakage count 9 (entries left out of M1). Decision rule: not met. Spec items (6): A 0.417, B 0.139; descriptive only.

## Recommendation (nothing is wired in this brief)

- **Do not wire M1 or M2 into the flow.** Forced loading of the map's skills at a stage, or loading them at repair time, would add cost (a forced skill is read in every run) for a recall no better than the index's. The map is a faithful lookup of what the skills name, and the failures mostly name nothing the skills name.
- **Case-based memory (arm D) is the one structure worth a second look, later.** It costs nothing to author (the labelled past failures are the data) and read at repair time it would be a code-chosen hint, not an optional retrieval a role may skip. Its edge here is partly sibling lines of one failure; the fair figure (+0.105) is below what 43 items can detect. Test it again when records from more than three designs exist, with labels written by someone who has not seen the fix.
- **Maintenance map (fact, skill, tool version, record):** not built, noted as a follow-up; it answers "which skills go stale when a tool version changes", not "which skills to load".
- The owning-stage field of M2 (taken from the stage table in `docs/methodology.md`) was not scored; `agent/graph/stages.py` already holds that routing.

## How it was verified

- Every number is from `results/318_know_how_maps/scores.json` (written by `replay.py`, rerun gives the same files). Labels and per-call login records are committed.
- Tests: `agent/tests/test_318_know_how_maps.py` (6, synthetic bank); `tools/test_know_how_maps.py` in the private repository (5; the repository's 328 tools tests pass). The validator passes on the built maps (no unknown skill, code, gate or section).

## Needs the owner

Nothing.

## Not done

- No wiring, no live agent run, no third map.
- The labels come from a model and the model that built the maps; no human labelled. A human review of a sample of the 49 labels would be the next check.

## Limits

- 43 items from three pilot designs and one out-of-context study; intervals resample items, not source groups.
- The first scoring run used a tie-break the pre-registration did not state; both orders are in the record, and the conclusion is the same.
- One catalogue (KR260), failing lines cut at 200 characters in the records.
