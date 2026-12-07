# Brief 287: pre-registration of the real check (written before the run)

Written 2026-12-06 (clock: see the commit time), before any Vivado run of this brief.

* Fixture: `fir16`, ip_lib block `fir`, variant `lut_mult`, TAPS 16, DATA_W 16, COEF_W 16, FOLD 4, part xc7a100tcsg324-1, out of context, clock 4.0 ns, Vivado 2026.1 (the brief 284 fixture).
* Run: `python3 results/287_tournament_fingerprint/run_check.py <work>`: one synthesis, then the tournament implementation stage with three candidates, `default`, `netdelay_only` (place ExtraNetDelay_high) and `remap_netdelay` (opt ExploreWithRemap + place ExtraNetDelay_high). One run each, one thread, k = 2. Declared peak 4G (brief 284 measured 2G as too low for blocks of this size).
* Expected: `remap_netdelay` is recorded `duplicate_of: default/netdelay_only` (brief 284 measured the two as one placement and routing with the same WNS, on this fixture); `default` is a third, distinct placement. Report line: "2 distinct placements of 3 runs". The kept set is the better of the two distinct entrants (k = 2 keeps both); `remap_netdelay` has `rank: null` and is not kept.
* Not expected, and what each would mean: no duplicate found means the 284 result does not reproduce in this flow (the tournament's Tcl differs from the closure runner's in having no `-directive` lines for the Default steps and no write_checkpoint), reported as a null. Three distinct placements likewise.
* No score comes from a model; WNS and hashes come from the Vivado reports and `flow/placement_id.py`.
