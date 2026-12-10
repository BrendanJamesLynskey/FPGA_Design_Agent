# Brief 305 report: is the placer directive redundant with the `extra_netdelay` set?

Plain headline: **the named set `extra_netdelay` gives a different placement from the bare `ExtraNetDelay_high` directive but almost the same slack (0.017 ns worse on `fir16`, 0.002 ns worse on `udp_tx` at 6.5 ns), so the bare directive does not beat it by the 0.1 ns the rule required and the search's weights stay as they are. On `fir64` at 8.0 ns, a small miss, the directive gained 0.084 ns over no directive, under the 0.1 ns margin.**

## Done

- [PREREG.md](../results/305_directive_weights/PREREG.md), pushed before any build (2026-12-08 23:40:37): four builds, the three-branch rule for the weights, `fir64` outside the rule.
- Four implementation runs and three syntheses in one heavy slot, Vivado 2026.1, `xc7a100tcsg324-1`: [results/305_directive_weights](../results/305_directive_weights/README.md). The spare builds were not run.
- Rule (c) fired; no code changed, so there is no test change and the 192-feature-set equivalence check was not rerun (nothing under `agent/graph` differs from main).
- Peaks of briefs 303 and 305 added to `vivado_samples.csv` (1756 and 1775 MiB anonymous); `vivado_peak.py` now declares 2.5G for this brief's builds.
- Docs: a clause in `docs/closure_recipes.md`, README row, site change entry and `merged_prs.json` line.

## How it was verified

- `build.sh`: all 4 runs `status ok`, exit 0, slot released (lock text checked), no Vivado left running.
- `summarise.py` applied the rule to the records: branch (c).
- Peak memory from the scope cgroup: anonymous 1749 to 1775 MiB, charged 1873 to 1929 MiB, against a declared 3.5 GiB.
- Site tests, doccheck, test_105a, test_144, test_300, test_284 and lint: see the PR.

## What is illustrative

Nothing is simulated or estimated. Tool Fmax is 1000 / (period - WNS) from out-of-context routed slack, not a board result.

## Known gaps

- Three designs, one build per arm, one thread; the set builds were not repeated, and brief 303's rows come from a different synthesis checkpoint.
- Differences of 0.017 and 0.002 ns are far below the 0.1 ns noise margin: no measured difference, not proof of equality.
- `fir64`'s gain (0.084 ns) is just under the margin; one build each.
- The search was not run end to end against Vivado.

## Gotchas

- The set changes the placement hash (it also sets `phys`, `route` and `post` directives), so the duplicate check would not drop the bare directive as a copy of the set; it would still be a near-equal result at about 0.8 times the set's runner time.
- On `fir16` the set's placement hash after place differs from the one after route (its `phys_opt` step moves cells); the bare directive's hashes are equal.

## Follow-ups for the planner

- No weight change is justified by this evidence. If the placer directives are wanted reachable anyway, the named set `extra_netdelay` already carries the gain; a cheaper question is whether a default search budget reaches that set (rank 12), which is a code-reading check, not a build.
- Larger evidence for `fir64`-sized misses would need more designs at small misses; one gave 0.084 ns.

## Course impact

None.

## Interview note

A placer directive is a search strategy, so the honest test of whether it is worth its own slot in the search was to build the named set that already contains it: the set reached the same slack within 0.02 ns on both designs, so the directive is not worth a weight change. The rule was fixed before the builds, and it fired on "keep as is".
