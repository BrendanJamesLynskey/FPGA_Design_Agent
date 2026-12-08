# Brief 303 report: the closure search's placer directives, built for real

Plain headline: **on two designs that miss timing, `ExtraNetDelay_high` gave the best slack on both (0.325 ns better than no directive on `fir16`, 0.110 ns better on `udp_tx` at 6.5 ns), `AltSpreadLogic_high` helped on one and tied on the other, and `Explore` tied on both. By the rule written first, 3 of 6 design-directive cells help, none hurts, 3 tie, and no directive placement was a duplicate. No build met timing, the smallest gain is 10 ps over the margin, and the two directives that were built twice both repeated exactly.** The search's current weights would never reach any of the three directives in a default search.

## Done

- [PREREG.md](../results/303_closure_directives_live/PREREG.md), pushed before any build: two designs (`fir16` at 4.0 ns, `udp_tx` at 6.5 ns, tightened from 8.0 ns where it met timing by 5 ps), four arms each (no directive and the search's three), the search's own runner (`flow/closure_recipe_run.run_one`), the decision rule (0.1 ns margin, distinct placement), the repeat rule of brief 300 and a budget of 16 builds. No amendment.
- Twelve Vivado runs in one heavy slot (2 syntheses, 8 first builds, 2 repeat builds), Vivado 2026.1, `xc7a100tcsg324-1`: [results/303_closure_directives_live](../results/303_closure_directives_live/README.md) (tables, records, scripts).
- The agent-effect reading from the code ([agent_effect.py](../results/303_closure_directives_live/agent_effect.py)): the directives rank 13th to 17th of 16 to 18 candidates; a default search (budget 6, beam 3) never runs one.
- Docs: a clause in `docs/closure_recipes.md` ("Placer-directive candidates"), README row, site change entry.

## How it was verified

- `results/303_closure_directives_live/build.sh`: all 10 runs `status ok`, exit 0; slot released (lock text checked) and no Vivado left running.
- `summarise.py` applied the rule to the records: helps 3, hurts 0, ties 3, duplicates 0; repeats both repeatable (placement after place, after route, routing hash and WNS identical).
- Cross-check: the three `fir16` builds that brief 284 also made (no directive, `Explore`, `ExtraNetDelay_high`) gave placement hash, routing hash and WNS equal to 284's records (-4.532, -4.577, -4.207 ns).
- Peak memory from the scope's cgroup (polled every 2 s): anonymous 1747 to 1756 MiB, charged 1781 to 2022 MiB, against a declared 3.5 GiB.
- Site, doccheck, test_105a, test_144 and lint: see the PR.

## What is illustrative

Nothing is simulated or estimated. The tool Fmax figures are 1000 / (period - WNS) from out-of-context routed slack (no I/O delays), not a board result. The ranking of the directives is two designs, one build each.

## Known gaps

- Two designs, one build per arm (two for two arms on one design), one thread; no rate, no significance test.
- `ExtraNetDelay_high` on `udp_tx` clears the 0.1 ns margin by 10 ps; the margin is the house seed-noise figure, not a measured spread of directives.
- `fir16` (-4.5 ns) is beyond the search's own stop at -1.5 ns, so it shows what the directives do and not what the search would do.
- The search was not run end to end against Vivado; its runner was used one candidate at a time.
- The named set `extra_netdelay` (which contains the same placer directive plus `opt_design -directive Explore` and others) and the AMD strategy `Performance_NetDelay_high` were not built; whether they reach the same placement as the bare directive is open.

## Gotchas

- The closure runner starts from a checkpoint every time and has no build cache, so `FDA_BUILD_CACHE=0` has no effect on it (set anyway, as the brief asked).
- `run_one` takes no unit name, so the memory poll wraps `flow.tournament._child_cmd` for the call to add `--unit=`; the module's function is restored afterwards.
- The directive builds cost 0.77 to 4.01 times the baseline's time; `ExtraNetDelay_high` was the slowest on both (3.32 and 4.01 times).

## Follow-ups for the planner

- Decide whether to change the weights (recommendation only; nothing applied). The numbers support ordering `ExtraNetDelay_high` first of the three and, if the directives are to be reachable at all, a weight above the AMD sweep (31); do that only after a two-build check that the named set `extra_netdelay` does not already reach the same placement on these designs (the duplicate check would then drop the directive).
- The `vivado_peak.py` figure for these blocks (`peak 3.5G`) is about twice the measured 1.75 GiB anonymous peak of this runner; `_handoff/fpga_agent/resources/vivado_samples.csv` was not edited here.
- A third design (brief 284's `fir64`, 20741 cells, WNS -0.189 ns at 8 ns, runs of 8 minutes or more) fitted the brief but not the 16-build budget with the syntheses counted; it would show whether the `fir16` gain holds on a design with a small miss.

## Course impact

None.

## Interview note

In two lines: a placer directive is a search strategy, not a seed, so the honest test is to build each on designs that miss timing and compare against the plain build by a rule fixed first; here `ExtraNetDelay_high` was the only directive that helped on both designs, by 0.1 to 0.3 ns, and nothing closed timing. The result was also a check on how the search is wired: its weights put these directives below its other recipes, so they are never tried, which is a decision for the planner, not a bug.
