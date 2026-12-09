# Pre-registration, brief 305: is the placer directive redundant with the `extra_netdelay` set, and should the search reach it?

Written 2026-12-08 23:40:37 (from `date`), committed and pushed before any measuring build of this brief. Part `xc7a100tcsg324-1`, Vivado 2026.1, out of context, one thread, no board, no live model run.

## Question

Brief 303 measured `ExtraNetDelay_high` (a placer directive) as the best arm on both designs, but the closure search weights it 22 to 20, below the AMD sweep (30 to 25) and the named sets (28 to 24), so a default search with directives enabled does not reach it. The named set `extra_netdelay` (rank 12 in the search) already contains `place ExtraNetDelay_high` plus `route NoTimingRelaxation` and `Explore` for opt, phys and post. Is the bare directive a duplicate of the set, and if not, does it beat the set?

## Builds (6 at most)

Designs and clocks unchanged from brief 303 (`fir16` 4.0 ns, `udp_tx_6p5ns` 6.5 ns) and brief 284 (`fir64_8ns`: `ip_lib/fir` `lut_mult`, TAPS 64, DATA_W 12, COEF_W 12, FOLD 16, 8.0 ns, a small miss, brief 284 default WNS -0.189 ns). Each design is synthesised once (brief 284's `synth()`, unchanged) into a post-synthesis checkpoint. Every build then runs through brief 303's runner (`flow.closure_recipe_run.run_one`, with the named scope for memory polling, as 303's `measure.py`):

1. `extra_netdelay` set on `fir16`;
2. `extra_netdelay` set on `udp_tx_6p5ns`;
3. no-directive baseline on `fir64_8ns`;
4. `ExtraNetDelay_high` bare directive on `fir64_8ns`;
5. and 6. spare: used only to repeat build 1 or 2 (or the fir64 pair) if the decision rule fires on a result that needs a reproduction check. If not needed, not run.

The 303 `ExtraNetDelay_high` and baseline records on `fir16` and `udp_tx` are not rebuilt; they are the comparison (brief 303 showed the bare directive repeatable on `udp_tx`; brief 284 equals 303 on `fir16`). Three syntheses are run (fir16, udp_tx, fir64); brief 303 showed that a new checkpoint reproduces the hashes.

## Measures (per build)

Routed WNS, tool Fmax = 1000 / (period - WNS), brief 284's placement hash (after place and after route) and routing hash, wall time, peak memory (scope anonymous and charged).

## Decision rule for the weights (stated now)

Compare `extra_netdelay` with 303's `ExtraNetDelay_high` on `fir16` and `udp_tx_6p5ns`:

- (a) if the set gives the **same** placement hash as the bare directive on both designs, the directive is redundant: keep the weights, change no code;
- (b) if the set gives a distinct placement and the bare directive beats it by **more than 0.1 ns** on at least one design without losing by more than 0.1 ns on the other, **apply**: order `ExtraNetDelay_high` first among the directives, with a weight just above the AMD sweep's top (31); directives stay off by default;
- (c) otherwise keep the weights, change no code.

`fir64` does not enter the rule. It is reported as whether the `fir16` gain holds when the miss is small (WNS above `HOPELESS_WNS_NS`, so the search could reach it): the directive's gain over the baseline, with the 0.1 ns margin.

Mixed case, stated now: if the set gives the same placement on one design and a distinct one on the other, rule (b) is judged on the distinct design alone and on the same-hash design the difference is zero, so (b) can fire only if the distinct design shows the bare directive better by more than 0.1 ns.

## Budget and stopping

4 builds planned (3 syntheses, 4 implementation runs), 2 spare implementation runs. Each under a 3600 s timeout, heavy slot declared from `vivado_peak.py`. Stop at 48 % weekly usage.

## Not tested

Three designs, one part, one thread, one build per arm. Out-of-context timing. No search run against Vivado.

## Amendments

None yet.
