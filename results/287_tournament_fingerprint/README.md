# Brief 287: the strategy tournament counts distinct placements, not names

Plain headline: **on the one fixture checked (fir16, xc7a100t, out of context, 4 ns), the tournament ran three implementation candidates and recorded two distinct placements of three runs: `ExploreWithRemap` with `ExtraNetDelay_high` gave the same placement, routing and WNS as `ExtraNetDelay_high` alone, so it is marked `duplicate_of`, is not ranked and is not kept. The result was the one written down before the run.** One block, one run per candidate: it shows the check works, not how often duplicates occur.

Pre-registration (committed before the run): [PREREGISTRATION.md](PREREGISTRATION.md).

## What changed

* `flow/tournament.py`: every implementation run records `placement_id` and `fingerprint` (the brief 284 files `flow/placement_id.tcl` and `flow/placement_id.py`, no second fingerprint). `mark_duplicates` sets `duplicate_of: <earlier entrant>`; `rank` leaves such a candidate unranked (`rank` null), never keeps it, and fills the top k from distinct entrants; `distinct_summary` gives "N distinct placements of M runs", written to `tournament.json` as `distinct`. A duplicate still counts as a run (its CPU time is in `cpu_s`), as in the closure search. Synthesis candidates carry no fingerprint and are never duplicates, so synthesis rankings are unchanged. Specs may add candidates with `impl_extra`.
* Tests: `flow/tests/test_287_tournament_fingerprint.py` (mocked runner: duplicate in the first round, in the top k, earlier entrant wins, all identical, no fingerprint, failed run, Tcl order, a whole `run` with a fake Vivado).

## The check

`python3 results/287_tournament_fingerprint/run_check.py <work dir>` (Vivado 2026.1, one heavy slot, declared peak 4G; the brief's 2G was too low for this block size, as in 284). One synthesis (89 s), then three implementation runs. Record: [tournament_fir16.json](tournament_fir16.json); per-run records in `records/`.

| Candidate | Rank | Kept | WNS (ns) | LUT / FF | Run (s) | Fingerprint (placement : routing) |
|---|---|---|---|---|---|---|
| `netdelay_only` (place ExtraNetDelay_high) | 1 | yes | -4.207 | 5461 / 1552 | 1718 | 5bb6925f84ed8afc:82e655e735a1459e |
| `default` | 2 | yes | -4.532 | 5377 / 1552 | 474 | 5258b95cd0386e4b:b0708ab38da8c404 |
| `remap_netdelay` (opt ExploreWithRemap + place ExtraNetDelay_high) | none | no | -4.207 | 5461 / 1552 | 1540 | 5bb6925f84ed8afc:82e655e735a1459e, `duplicate_of default/netdelay_only` |

"2 distinct placements of 3 runs." The default's fingerprint equals the one brief 284 recorded for the same block and setting (`results/284_placement_fingerprint/records/fir16/default`), so the tournament's Tcl and the closure runner's give the same placement for the same inputs.

## Effect on 178

None beyond what brief 284 noted: the 178 records were made before fingerprints existed and are not re-ranked or edited. No conclusion of `results/178_tournament` is weakened further by this change.

## Known gaps and limits

One block, one run per candidate, no repeated runs; the duplicate rate is not measured. The fingerprint dump adds a few seconds per run (284's measurement). A run whose routing differs while its placement is the same is not a duplicate (it is a different result).

## Records

* [tournament_fir16.json](tournament_fir16.json): the tournament record (`distinct`, every candidate with `rank`, `kept`, `duplicate_of`, `placement_id`, `fingerprint`).
* `records/<candidate>/placement_id.json`, `timing_summary.rpt`, `done.txt`: per-run fingerprint, timing report and run time.
* [PREREGISTRATION.md](PREREGISTRATION.md): written and committed before the run.

## Reproduce

Tests (no Vivado): `python3 -m pytest flow/tests/test_287_tournament_fingerprint.py flow/tests/test_178_tournament.py`. The check needs Vivado 2026.1, one heavy slot declared at 4G, and about 55 minutes:
`python3 results/287_tournament_fingerprint/run_check.py build/287`; read back the two placements with `python3 flow/placement_id.py same results/287_tournament_fingerprint/records/default_netdelay_only results/287_tournament_fingerprint/records/default_remap_netdelay` (from the repository root).
