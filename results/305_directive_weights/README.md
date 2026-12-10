# Brief 305: is the placer directive redundant with the `extra_netdelay` set, and should the search reach it?

Plain headline: **the named set `extra_netdelay` is not a duplicate of the bare directive `ExtraNetDelay_high` (a distinct placement on both designs), but it reaches almost the same slack: 0.017 ns worse on `fir16` and 0.002 ns worse on `udp_tx` at 6.5 ns, so the bare directive does not beat the set by the 0.1 ns the rule asks for. Rule (c) fired: the search's weights are unchanged and no code changed. On `fir64` at 8.0 ns, a small miss, the directive gained 0.084 ns over the no-directive build, below the 0.1 ns margin.**

Part `xc7a100tcsg324-1`, Vivado 2026.1, out of context, one thread, no board and no model run. Pre-registration, committed and pushed before any measuring build (2026-12-08 23:40:37): [PREREG.md](PREREG.md) (no amendment).

## What was built

[measure.py](measure.py) is brief 303's method (each design synthesised once with brief 284's `synth()`, each arm run from that checkpoint through the closure search's own runner `flow.closure_recipe_run.run_one`, the scope's memory polled every 2 s) with a new job list: the named set `extra_netdelay` (`opt Explore`, `place ExtraNetDelay_high`, `phys Explore`, `route NoTimingRelaxation`, `post Explore`) on `fir16` (4.0 ns) and `udp_tx_6p5ns` (6.5 ns), and on `fir64_8ns` (`ip_lib/fir` `lut_mult`, TAPS 64, DATA_W 12, COEF_W 12, FOLD 16, 8.0 ns) the no-directive baseline and the bare directive. Designs, clocks and parameters are unchanged from briefs 303 and 284. The comparison rows for `fir16` and `udp_tx` (baseline and bare directive) are brief 303's records, not rebuilt. Four implementation runs and three syntheses ran; the two spare builds were not needed.

## Records: tables

Routed WNS, tool Fmax = 1000 / (period - WNS), brief 284's fingerprint (first 12 hex digits), wall time of the runner, scope peak anonymous / charged memory.

### fir16 (4.0 ns)

| Arm | WNS (ns) | Tool Fmax (MHz) | Placement after place | Placement after route | Routing | Wall (s) | Peak anon / charged (MiB) |
|---|---|---|---|---|---|---|---|
| baseline (303) | -4.532 | 117.2 | `5258b95cd038` | `5258b95cd038` | `b0708ab38da8` | 426.2 | 1748 / 1820 |
| `ExtraNetDelay_high` bare (303) | -4.207 | 121.8 | `5bb6925f84ed` | `5bb6925f84ed` | `82e655e735a1` | 1413.3 | 1747 / 2022 |
| `extra_netdelay` set (305) | -4.224 | 121.6 | `b030230043d1` | `69cd6768bf94` | `dbefaa3594cb` | 1803.1 | 1751 / 1873 |

### udp_tx at 6.5 ns

| Arm | WNS (ns) | Tool Fmax (MHz) | Placement after place | Placement after route | Routing | Wall (s) | Peak anon / charged (MiB) |
|---|---|---|---|---|---|---|---|
| baseline (303) | -0.926 | 134.7 | `19817e494c8d` | `19817e494c8d` | `af521eed49b5` | 180.4 | 1756 / 1798 |
| `ExtraNetDelay_high` bare (303) | -0.816 | 136.7 | `297e42de6542` | `297e42de6542` | `574fd4980e90` | 724.0 | 1749 / 1981 |
| `extra_netdelay` set (305) | -0.818 | 136.6 | `c2c67ee411aa` | `c2c67ee411aa` | `bd442cbba53e` | 866.2 | 1749 / 1929 |

### fir64 at 8.0 ns (not in the rule)

| Arm | WNS (ns) | Tool Fmax (MHz) | Placement after place | Placement after route | Routing | Wall (s) | Peak anon / charged (MiB) |
|---|---|---|---|---|---|---|---|
| baseline | -0.189 | 122.1 | `065e234d42db` | `065e234d42db` | `16ac182fef07` | 404.9 | 1774 / 1912 |
| `ExtraNetDelay_high` bare | -0.105 | 123.4 | `03509f9f9887` | `03509f9f9887` | `6e91d2446dac` | 1529.1 | 1775 / 1912 |

The `fir64` baseline equals brief 284's default build (WNS -0.189 ns).

### By the decision rule (written first)

- (a) same placement hash as the bare directive on both designs: **no** (distinct on both).
- (b) the bare directive beats the set by more than 0.1 ns on at least one design: **no** (0.017 ns and 0.002 ns).
- (c) otherwise keep the weights: **fired**. No code changed; a default search is as before. The 192-feature-set equivalence check of brief 300 needs no rerun because nothing in `agent/graph` changed.
- `fir64`: the directive gained 0.084 ns over the baseline, below the 0.1 ns margin, and the miss shrank from -0.189 to -0.105 ns without closing. The `fir16` gain (0.325 ns) does not clearly hold when the miss is small; it is one design and one build each. The design is within the search's reach (its WNS is above `HOPELESS_WNS_NS`, -1.5 ns).

What this means: the gain of `ExtraNetDelay_high` is available through the named set that already contains it (set against baseline: +0.308 ns on `fir16`, +0.108 ns on `udp_tx`). The set took 1.3 and 1.2 times the bare directive's runner time. Placements differ between the two because the set also changes the other steps (`phys`, `route`, `post`); that those steps do not matter to the slack here is a statement about two designs.

## Known gaps and limits

- Three designs, one part, one thread, one build per arm, no repeat of the set builds (the spare builds were not run). Differences of 0.017 ns and 0.002 ns are far below the 0.1 ns house noise margin, so the result is "no measured difference", not "equal".
- The comparison rows come from brief 303's builds on a different synthesis checkpoint; brief 303 showed a fresh checkpoint reproduces the hashes, and brief 284 equals 303 on `fir16`, but the set builds were not re-paired with a rebuilt bare directive in this brief.
- `fir16` (-4.2 ns) is beyond the search's reach (-1.5 ns); `fir64` is within it but the directive's gain there is under the margin.
- The search itself was not run against Vivado; whether a default search reaches `extra_netdelay` (rank 12 of the candidates, from the brief) was not re-checked here.
- Out-of-context timing (no I/O delays), not a board result.

## Records

- [PREREG.md](PREREG.md): written and pushed before the builds.
- [measure.py](measure.py), [build.sh](build.sh), [summarise.py](summarise.py): the builds and the rule applied to the records.
- [records/fir16/](records/fir16), [records/udp_tx_6p5ns/](records/udp_tx_6p5ns), [records/fir64_8ns/](records/fir64_8ns): per build `placement_id.json`, `timing_summary.rpt`, `utilization.rpt`, `worst_path.rpt`, `run.tcl`, `done.txt`.
- [records/summary.json](records/summary.json), [records/summary.md](records/summary.md).
- Peaks added to `_handoff/fpga_agent/resources/vivado_samples.csv` (anonymous 1756 MiB for brief 303, 1775 MiB for this brief).

## Reproduce

Vivado 2026.1, one heavy slot declared `peak 3.5G` (the measured anonymous peak was 1.75 GiB; `vivado_peak.py` now says 2.5G), about 70 minutes (the slowest run took 30 minutes). From the repository root:

```
results/305_directive_weights/build.sh build/305                      # heavy slot; 3 syntheses, 4 runs; progress in _handoff/fpga_agent/progress/305.log
python3 results/305_directive_weights/summarise.py build/305          # the rule applied; copies the records
```
