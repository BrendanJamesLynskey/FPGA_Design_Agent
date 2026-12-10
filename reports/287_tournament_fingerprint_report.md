# Brief 287 report: the tournament counts distinct placements

Plain headline: **the strategy tournament now records brief 284's placement fingerprint on every implementation run and treats a run with an earlier entrant's fingerprint as `duplicate_of` that entrant: it counts against the budget, is not ranked, and is not carried into the top k. On fir16 (xc7a100t, out of context) the real check gave "2 distinct placements of 3 runs", with the duplicate the one expected.** Details: [results/287_tournament_fingerprint/README.md](../results/287_tournament_fingerprint/README.md).

## Done

- `flow/tournament.py`: fingerprint per implementation run (`placement_id`, `fingerprint`), `mark_duplicates`, `rank` skipping duplicates, `distinct_summary` and a `distinct` block in `tournament.json`, `impl_extra` spec key for extra directive candidates. Reuses `flow/placement_id.*`; nothing new for hashing.
- Docs: `docs/tournament.md` (the "not built here" sentence replaced), `docs/closure_recipes.md`; README row; journal line; site entry.
- Pre-registration committed before the run ([PREREGISTRATION.md](../results/287_tournament_fingerprint/PREREGISTRATION.md)).

## How it was verified

- `pytest flow/tests/test_178_tournament.py flow/tests/test_287_tournament_fingerprint.py agent/tests/test_216_closure_recipes.py agent/tests/test_284_placement_fingerprint.py`: 111 passed before the docs; site, doccheck and CI results are in the PR.
- Real check: fir16, three implementation runs, 2 distinct placements, `remap_netdelay` marked `duplicate_of default/netdelay_only` (same WNS -4.207 ns, same hashes). Matches the pre-registration. The default's fingerprint equals 284's.

## What is illustrative

One block, one run per candidate: shows the mechanism, not a duplicate rate. WNS values are the block's closure state at 4 ns, not a target.

## Known gaps

- `run_two_step` and `stop_at_pass` are unchanged in behaviour apart from the fingerprint and duplicate marking; a duplicate in two-step step 2 is simply unranked. Not exercised on Vivado.
- 178 results not re-ranked (no fingerprints exist for them).
- Declared peak 4G rather than the brief's 2G (as in 284); the heavy slot was held for about 65 minutes.

## Gotchas

- The shared `IMPL_MENU` is mirrored by brief 216's recipe sets (a test enforces it), so the pair under study is added through the spec's `impl_extra`, not the menu.
- The tournament's duplicate rule picks the earlier entrant by run order, not by score, so the surviving entrant does not depend on tie-breaking.

## Course impact

None (a tool change and one measurement; no lesson states a tournament count).

## Follow-ups for the planner

1. Re-run a tournament on a block that has several AMD strategy sets to see how many of the 15 two-step candidates are duplicates (costs a heavy slot for hours).
2. The 248 pblock study runner still counts by setting name.
