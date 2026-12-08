# Pre-registration, brief 303: the closure search's three placer directives, built for real

Written 2026-12-08 13:10:56 (from `date`), committed and pushed before any measuring build of this brief. Part `xc7a100tcsg324-1` (Nexys A7-100T), Vivado 2026.1, no board, no live model run.

## Question

Brief 300 let the closure search offer `Explore`, `AltSpreadLogic_high` and `ExtraNetDelay_high` as placer-directive candidates but tested the search against a mocked runner only. Brief 299 showed the three give placements distinct from each other and from a no-directive build, and found no timing gain, on designs that already met or nearly met timing. On designs that miss timing, do the directives give distinct placements, and do any give better timing than the no-directive build?

## Designs (two; why)

| Design | Source | Clock | Why |
|---|---|---|---|
| `fir16` | `ip_lib/fir` variant `lut_mult`, TAPS 16, DATA_W 16, COEF_W 16, FOLD 4 | 4.0 ns | brief 284's fir16: a design that misses timing by a wide margin (284 default WNS -4.532 ns, ExtraNetDelay_high -4.207 ns), 8557 cells, runs of 6 to 27 minutes |
| `udp_tx_6p5ns` | `ip_lib/ipv4_udp_tx` variant `lutram`, MAX_PAYLOAD 8972, CSUM 1, TTL 64 | 6.5 ns | brief 284's udp_tx, whose default build at 8.0 ns met timing by 5 ps (WNS +0.005 ns, so about 125 MHz), so it is tightened to 6.5 ns here, chosen before any build of this brief, to make it miss timing by a moderate margin; 4043 cells, runs of 3 to 5 minutes |

Both are Artix-7 (the only part this machine's licence builds for in the flow), out of context, clock on port `clk`. A third design (284's fir64) was left out to stay inside the 16-build budget when the two synthesis runs are counted as builds. Timing is out-of-context (no I/O delays), the same as brief 284's numbers.

## Arms and runner

- Each design is synthesised once into a post-synthesis checkpoint (`measure.py`, using brief 284's `synth()` unchanged). Every arm starts from that checkpoint, so the arms differ only in the placer directive.
- Arms per design (4): **baseline** (no directive, `ImplPlan()`), and the closure search's three candidates `Explore`, `AltSpreadLogic_high`, `ExtraNetDelay_high` (`agent.graph.closure_search.PLACE_CANDIDATES`), each built as the plan the search builds, `apply_recipe(ImplPlan(), "impl_directive", {step: place, directive: <name>})`.
- Runner: the search's own runner, `flow.closure_recipe_run.run_one` (opt_design, place_design, phys_opt_design, route_design with the fingerprint dumps of `flow/placement_id.tcl`), not `flow/tournament.py`. `FDA_BUILD_CACHE=0` is set; this runner starts Vivado from the checkpoint every time and has no build cache, so the variable has no effect on it and is set because the brief asks.
- One thread (`general.maxThreads 1`, as the runner sets), one heavy slot for the whole sequence, declared `peak 3.5G` (`vivado_peak.py` for `fir` and `udp_tx`), each child under a scope with `MemoryMax=5G`.

## Measures (per run)

Routed WNS (ns, the `WNS(ns)` of the timing summary), tool Fmax = 1000 / (period - WNS) MHz, the placement hash after place and after route, the routing hash (brief 284's fingerprint, `placement_id.json`), wall time (the runner's, seconds) and peak memory (the scope's anonymous memory and `memory.peak`, polled every 2 s).

## Repeat ((f7))

`AltSpreadLogic_high` and `ExtraNetDelay_high` are each built a second time on `udp_tx_6p5ns` (cheapest design), after the first set of builds, same slot, same checkpoint. Brief 300's rule: **repeatable** if and only if the placement hash after place, the placement hash after route, the routing hash and the WNS are all identical on the two builds. (Brief 300 already built `Explore` twice on another design; it is not repeated.)

## Decision rule (stated now)

- A directive **helps** on a design only if its routed WNS beats that design's baseline WNS by **more than 0.1 ns** (the house seed-noise margin) **and** its placement is distinct (not the same routed placement hash and routing hash as the baseline or, for the count, as any other arm already counted as distinct on that design).
- It **hurts** if its WNS is worse than the baseline's by more than 0.1 ns. Otherwise (within 0.1 ns either way, or an exact duplicate of another arm's result) it **ties**. A better WNS that is a duplicate of the baseline cannot occur (equal fingerprint means equal WNS).
- Reported: the number of the 6 design x directive cells that help, hurt and tie; the number of duplicate placements (a directive arm whose routed placement hash and routing hash equal another arm's on the same design); and, per design, the best WNS and which arm gave it.
- Pairs of arms are compared by WNS in the tables; no pooling across designs and no significance test (two designs, one build per arm).

## Agent effect (code reading, no run)

If any cell helps: whether the search's weights (22 to 20, below the path rules, the named sets and the AMD sweep) would reach that directive before cheaper recipes, from `agent/graph/closure_search.py` and its tests. A weight change is a recommendation only, not applied.

## Budget and stopping

At most 16 builds: 2 syntheses + 8 first arm builds + 2 repeat builds = 12 planned, 4 spare for a rerun after a failure (a run that dies by timeout or memory kill is recorded as such and rerun once). A build under a 3600 s timeout. Stop at 33 % weekly usage. Any choice made after seeing a result is recorded below as a labelled amendment.

## Not tested

Two designs, one part, one thread count, one build per arm (two for two arms on one design). A directive that helps or ties here may do otherwise on another design; the cells are not a rate. Out-of-context timing, not a full-design route with I/O.

## Amendments

None. No choice was made after seeing a result.
