# Brief 303: the closure search's placer directives, built for real on two designs that miss timing

Plain headline: **on two designs that miss timing, `ExtraNetDelay_high` gave the best slack in both, 0.325 ns better than the no-directive build on `fir16` and 0.110 ns better on `udp_tx` at 6.5 ns; `AltSpreadLogic_high` helped on `fir16` (0.217 ns) and tied on `udp_tx`; `Explore` tied on both. By the rule written first (better by more than 0.1 ns with a distinct placement) 3 of 6 design-directive cells help, none hurts, 3 tie, and none of the 6 directive placements was a duplicate. No directive closed timing (the best slacks are -4.207 and -0.816 ns), the `udp_tx` gain is 10 ps over the margin, and both designs are two single builds, so this is a measured tendency on two designs and not a rate.** Both directives that were built twice repeated exactly (`AltSpreadLogic_high` and `ExtraNetDelay_high` on `udp_tx`), which closes the repeat question left open by brief 300 for all three directives.

Part `xc7a100tcsg324-1`, Vivado 2026.1, out of context, one thread, no board and no model run. Pre-registration, committed and pushed before any measuring build: [PREREG.md](PREREG.md) (no amendment). The planned 12 Vivado runs (2 syntheses, 8 first builds, 2 repeat builds) were all that ran; the budget was 16.

## What was built

[measure.py](measure.py) synthesises each design once into a post-synthesis checkpoint (brief 284's `synth()`, unchanged) and then runs every arm from that checkpoint through the closure search's own runner, `flow.closure_recipe_run.run_one` (`opt_design`, `place_design`, `phys_opt_design`, `route_design`, with brief 284's placement-fingerprint dumps). The directive arms use the plan the search builds, `apply_recipe(ImplPlan(), "impl_directive", {step: place, directive: <name>})`; the baseline is `ImplPlan()`. The runner starts Vivado from the checkpoint every time and has no build cache, so `FDA_BUILD_CACHE=0` (set, as the brief asked) changes nothing for it. [build.sh](build.sh) takes one heavy slot (declared `peak 3.5G`, `vivado_peak.py`) for the whole sequence; each child ran under a named systemd scope (`MemoryMax=5G`) whose memory was polled every 2 s. [summarise.py](summarise.py) applies the pre-registered rule to the records.

| Design | Source | Clock | Baseline WNS |
|---|---|---|---|
| `fir16` | `ip_lib/fir` `lut_mult`, TAPS 16, DATA_W 16, COEF_W 16, FOLD 4 (8557 cells) | 4.0 ns | -4.532 ns |
| `udp_tx_6p5ns` | `ip_lib/ipv4_udp_tx` `lutram`, MAX_PAYLOAD 8972, CSUM 1, TTL 64 (4043 cells) | 6.5 ns | -0.926 ns |

`fir16` is brief 284's design at 284's clock. `udp_tx` met timing by 5 ps at 8.0 ns in brief 284, so it is tightened to 6.5 ns (chosen before any build) to make it miss.

## Measured: the tables

Routed WNS of the clock, tool Fmax = 1000 / (period - WNS), the fingerprint of brief 284 (first 12 hex digits; the placement hash after place equals the one after route in every run), wall seconds of the runner, and the scope's peak anonymous memory and peak charged memory (page cache included). Full tables: [records/summary.md](records/summary.md), [records/summary.json](records/summary.json).

### fir16 (4.0 ns)

| Arm | WNS (ns) | Tool Fmax (MHz) | Placement | Routing | vs baseline | Wall (s) | Peak anon / charged (MiB) |
|---|---|---|---|---|---|---|---|
| baseline | -4.532 | 117.2 | `5258b95cd038` | `b0708ab38da8` | | 426.2 | 1748 / 1820 |
| Explore | -4.577 | 116.6 | `57f8d8c3e0e6` | `2f6ae6b9b7d5` | ties (-0.045) | 329.6 | 1752 / 1967 |
| AltSpreadLogic_high | -4.315 | 120.3 | `c158b8a57d35` | `b11bfaf2302a` | **helps (+0.217)** | 831.3 | 1749 / 1883 |
| ExtraNetDelay_high | -4.207 | 121.8 | `5bb6925f84ed` | `82e655e735a1` | **helps (+0.325)** | 1413.3 | 1747 / 2022 |

### udp_tx at 6.5 ns

| Arm | WNS (ns) | Tool Fmax (MHz) | Placement | Routing | vs baseline | Wall (s) | Peak anon / charged (MiB) |
|---|---|---|---|---|---|---|---|
| baseline | -0.926 | 134.7 | `19817e494c8d` | `af521eed49b5` | | 180.4 | 1756 / 1798 |
| Explore | -0.912 | 134.9 | `0f4a8825d661` | `7aa0e515f478` | ties (+0.014) | 271.7 | 1752 / 1883 |
| AltSpreadLogic_high | -0.923 | 134.7 | `a40b91fc2b2f` | `b1015f873f1c` | ties (+0.003) | 328.1 | 1748 / 1781 |
| ExtraNetDelay_high | -0.816 | 136.7 | `297e42de6542` | `574fd4980e90` | **helps (+0.110)** | 724.0 | 1749 / 1981 |

### By the decision rule

Written first: a directive helps only if its WNS beats the baseline's by more than 0.1 ns and its placement is distinct; hurts if worse by more than 0.1 ns; otherwise ties.

| | helps | hurts | ties |
|---|---|---|---|
| 6 design x directive cells | 3 (`AltSpreadLogic_high` and `ExtraNetDelay_high` on `fir16`, `ExtraNetDelay_high` on `udp_tx`) | 0 | 3 (`Explore` on both, `AltSpreadLogic_high` on `udp_tx`) |

Duplicate placements: **0** of the 6 directive arms (each differs in routed placement and routing hash from the baseline and from the other arms of its design; the 8 arms are 8 distinct results). Best slack per design: `ExtraNetDelay_high` on both.

Cost: the three directives took 0.77 to 4.01 times the baseline's runner time (`fir16`: 0.77, 1.95 and 3.32; `udp_tx`: 1.51, 1.82 and 4.01); `ExtraNetDelay_high` is the slowest, as brief 299 found. Peak anonymous memory was 1747 to 1756 MiB for every run (charged 1781 to 2022 MiB), well below the declared 3.5 GiB, so the `vivado_peak.py` figure for these two blocks is conservative for this runner.

### Cross-check with brief 284

The three `fir16` builds that brief 284 also made (no directive, `Explore`, `ExtraNetDelay_high`) are the same builds again: the placement hash, the routing hash and the WNS are equal to 284's records in all three (-4.532, -4.577, -4.207 ns). They were rebuilt from a new synthesis checkpoint, so they are three more repeats of those builds, outside the repeat rule below.

## Measured: the repeat (closes the repeat question for the other two directives)

`AltSpreadLogic_high` and `ExtraNetDelay_high` each built twice on `udp_tx_6p5ns`, one slot, same checkpoint. Brief 300's rule (placement hash after place, placement hash after route, routing hash and WNS all identical):

| Directive | Build 1 / build 2 WNS (ns) | Placement after place | Placement after route | Routing | Wall (s) | Verdict |
|---|---|---|---|---|---|---|
| `AltSpreadLogic_high` | -0.923 / -0.923 | equal | equal | equal | 328.1 / 324.1 | repeatable |
| `ExtraNetDelay_high` | -0.816 / -0.816 | equal | equal | equal | 724.0 / 723.2 | repeatable |

With brief 300's `Explore` repeat, all three directives the closure search offers have been built twice with the same result. Each is one design and two builds on one machine at one thread.

## What this means for the search (code reading, nothing changed)

[agent_effect.py](agent_effect.py) lists the order the search ranks its candidates in ([records/agent_effect.json](records/agent_effect.json)). With the three directives asked for, they are ranked 13th to 15th of 16 when no path rule fires, and 15th to 17th when a logic-bound or routing-bound rule fires (weights 22, 21, 20, below the AMD sweep at 30 to 25, the named sets at 28 to 24 and the post-route `phys_opt` pass at 25). The search's defaults are a budget of 6 runs and a beam of 3: level 1 looks at the first 6 ranked calls and runs at most 3, level 2 runs at most 3 more, each time the first call in the re-ranked list that has not run. So **the directives would not be reached before the cheaper recipes** unless 12 or more earlier candidates were refused or already run; with the current weights a default search never runs one. Two further limits, both from the code: the search stops at once on a root slack worse than -1.5 ns (`HOPELESS_WNS_NS`), so `fir16` at -4.532 ns would be handed back to the RTL loop without trying any candidate (only `udp_tx` at -0.926 ns is inside the search's reach), and the named set `extra_netdelay` (rank 12, weight 24) already contains `place_design -directive ExtraNetDelay_high` together with `opt_design -directive Explore`, `phys_opt` Explore and the `NoTimingRelaxation` route directive, so on a design where that set gives the same placement as the bare directive the duplicate check of brief 284 would drop the directive as a twin. Brief 284 saw both outcomes: the pair `ExtraNetDelay_high` and `ExploreWithRemap` plus `ExtraNetDelay_high` was identical on `fir16` and different on `udp_tx`; the named set (with `opt Explore`) was not built here.

**Recommendation, not applied.** The weights stay as they are on this evidence: two designs, one gain 10 ps over the margin, and neither design closes timing. If the planner wants the placer directives reachable, two changes would follow from these numbers: order `ExtraNetDelay_high` first among the three (it was the best arm on both designs, `Explore` the weakest on both; the code orders them `Explore`, `AltSpreadLogic_high`, `ExtraNetDelay_high`), and, since no weight at or below 22 is ever reached, give it a weight just above the sweep's top (31) only after a check that the named set `extra_netdelay` does not reach the same placement on these two designs (about 2 builds, not done here).

## Known gaps and limits

- Two designs, one part, one thread, out-of-context timing (no I/O delays), one build per arm; two arms built twice on one design. The cells are not a rate and no significance test was run. A different seed does not exist in the tool (a directive is a search strategy, not a seed), so a different design is the only other sample.
- The `udp_tx` gain of `ExtraNetDelay_high` (0.110 ns) is 10 ps over the 0.1 ns margin, and the margin is the house noise figure for seed changes, not a measured spread of directives. The `fir16` gains (0.217 and 0.325 ns) are 5 to 7 % of a 4.5 ns miss; none of the 8 builds meets timing.
- `fir16` is outside the search's reach (WNS below -1.5 ns), so it is evidence about the directives and not about what the search would do.
- The search itself was not run against Vivado: its own runner was used for each candidate, one at a time, not `search()`; the order, budget and duplicate check are from the code and its tests.
- The named set `extra_netdelay` and the AMD strategy `Performance_NetDelay_high` were not built here; whether they reach the same placement as the bare directive on these designs is open.
- Timing is routed WNS from `place_design` through `route_design` with the runner's one-thread setting; the full flow (`flow/run_vivado.sh`, in-context, board clock) was not used, and `place_directive` of that flow is a separate path.
- The two repeats are on the cheapest design. `ExtraNetDelay_high` on `fir16` (1413 s) was not repeated by the rule, but equals brief 284's build of it.

## Records

- [PREREG.md](PREREG.md): written and pushed before the builds.
- [measure.py](measure.py), [build.sh](build.sh): the builds; [summarise.py](summarise.py): the rule applied to the records; [agent_effect.py](agent_effect.py): the candidate order (no Vivado).
- [records/fir16/](records/fir16), [records/udp_tx_6p5ns/](records/udp_tx_6p5ns): per build (`<arm>_<n>`) `placement_id.json`, `timing_summary.rpt`, `utilization.rpt`, `worst_path.rpt`, `run.tcl` (what Vivado executed), `done.txt`.
- [records/summary.json](records/summary.json), [records/summary.md](records/summary.md), [records/agent_effect.json](records/agent_effect.json).

## Reproduce

The builds need Vivado 2026.1, one heavy slot declared `peak 3.5G`, and about 2 hours (the slowest run took 24 minutes (1413.3 s)). From the repository root:

```
results/303_closure_directives_live/build.sh build/303                      # heavy slot; 2 syntheses, 10 runs; progress in _handoff/fpga_agent/progress/303.log
python3 results/303_closure_directives_live/summarise.py build/303          # the rule applied; copies the records
python3 results/303_closure_directives_live/agent_effect.py                 # no Vivado
```
