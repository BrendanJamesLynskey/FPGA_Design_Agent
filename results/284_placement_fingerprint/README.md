# Brief 284: when are two "placements" the same placement?

Plain headline: **placer directives do sometimes give the identical placement, so a count of placement settings is not a count of placements. On two blocks of the ip library (xc7a100t, out of context, Vivado 2026.1) five different settings gave five and four distinct placements; in the recorded 248 and 178 studies the reports show duplicates (Default and Explore in all nine 248 groups; about a third of the 178 sets), and none of their conclusions flips.** Every run now records a placement fingerprint, and the closure search treats a run with an earlier fingerprint as a duplicate, not a new result.

## What was built

| Part | File |
|---|---|
| Tcl dump after `place_design` and after `route_design` (cells and sites; routed nets and route strings; worst setup slack) | `flow/placement_id.tcl`, called from `flow/build.tcl`, `flow/ipchar.tcl`, `flow/managed_placement_run.tcl` and the closure runner |
| Reader, hashes, `same`, `distinct`, `record` | `flow/placement_id.py` (the line hash is that of `flow/result_hash.py`) |
| Records | `placement_id.json` in each run directory; added to `run.json` of a full build |
| Duplicate check in the closure search | `agent/graph/closure_search.py`: `duplicate_of`, `same_placement_as`, result fields `duplicates`, `distinct`, `distinct_placements` |
| Managed-placement evidence | `flow/managed_placed.py` records `placements_distinct`; `agent/core/managed.py` trust needs two distinct placements when recorded |
| Tests | `agent/tests/test_284_placement_fingerprint.py` (18, no Vivado) |

Budget rule (a choice, recommended and done): a duplicate **still counts against the search budget**, because the Vivado run was spent; it does not count as a result, cannot become the best node, and does not fill a beam place. Identity of a result is the routed placement hash plus the routing hash; a route directive on one placement is a second routing (`same_placement_as`), not a duplicate.

## Result of the measurement (part 3): which settings give identical placements

Vivado 2026.1, xc7a100tcsg324-1, out of context, one thread, clock on `clk`, each run from one post-synthesis checkpoint (`measure.py`, `summarise.py`; per-run records in `records/`, table in `measured.md`, `measured.json`).

| Block (clock) | Settings run | Distinct placements | Identical groups |
|---|---|---|---|
| ipv4_udp_tx, lutram, 8 ns (4043 cells) | default, default again, place Explore, place WLDrivenBlockPlacement, place ExtraNetDelay_high, opt ExploreWithRemap + place ExtraNetDelay_high | 5 of 6 runs | default = default again only |
| fir, lut_mult, 16 taps, 4 ns (8557 cells) | the same six | 4 of 6 runs | default = default again; **ExtraNetDelay_high = ExploreWithRemap + ExtraNetDelay_high** |

* The repeated default gave the same placement and routing hashes and the same WNS on both blocks: the flow is deterministic here, so an identical hash is not noise.
* On udp_tx every setting differs, including `Explore` (WNS +0.129 ns against +0.005 ns for the default), so the decoder lane's finding (directives alone identical) does not hold for this block. `ExploreWithRemap` changed the netlist (4049 cells against 4043) and so gave a different placement.
* On fir16 `ExploreWithRemap` changed nothing the placer could see (same cell count, same placement, same routing, same WNS -4.207 ns): that pair is one result counted twice, the case the duplicate check exists for. Expected from the decoder lane, not assumed; it appears on one of two blocks.
* Two blocks and one run each: this shows duplicates occur and which pairs they were here, not how often.

### Cost of the fingerprint

Seconds inside Vivado to write the dump (a large part is the setup-slack query, not the file), and seconds in Python to hash it, per run; the run itself is place and route from the post-synthesis checkpoint.

| Block | Cells | Nets | Dump after placement | Dump after routing (cells and nets) | Hash (Python) | Run | Dump file after routing |
|---|---|---|---|---|---|---|---|
| ipv4_udp_tx | 4043 | 3718 | about 3.5 to 4.2 s | about 4.2 to 4.6 s (8.4 s once) | 0.03 s | 170 to 323 s | 2.0 MB |
| fir, 16 taps, 4 ns | 8557 | 11578 | 4.1 to 6.6 s | 5.8 to 10.1 s | 0.06 to 0.12 s | 367 to 1622 s | not kept |
| fir, 64 taps, 8 ns (the largest committed block) | 20741 | 28008 | 11.5 s | 15.3 s | 0.16 s | 490 s | 9.7 MB |

About 27 s of a 490 s run on the largest block (5 to 6 %), under 3 % on the slow runs. The route strings add little (a fraction of a second to the placed dump's cost), so the build writes both stages; the dumps are removed after hashing. Dump time grows about linearly with cells. A design of the 36k-LUT size of brief 33 would have a route dump of tens of MB; not measured here. The declared peak of 2G in the brief was too low for the 64-tap block (Vivado reported 2.99 GB peak in the log); the slot was declared at 4G.

## Retro-count from the records (part 4, no Vivado)

`retro_count.py` writes `retro_count.json`. No earlier study recorded a fingerprint, so identity can only be hinted at from reports; a different report proves a different result, an identical report is a hint (identical WNS, TNS, hold slack, area, and for 248 the 50 worst fast-path paths to the picosecond).

| Study | Settings | Distinct on the evidence | Does a conclusion change? |
|---|---|---|---|
| 248 pblock, per design and arm (9 groups, five placement settings each) | Default, Explore, ExtraTimingOpt, WLDrivenBlockPlacement, AltSpreadLogic_medium | **4 of 5 in every group**: Default and Explore give identical summaries and identical top-50 path reports in all nine (the 248 collector already listed `arms_where_explore_equals_default`) | No. Re-applying the pre-registered rule with Explore dropped (medians over four settings): arm B helps on 0 of 3 designs, as before. One reading changes: b119's median gain of +3.81 % becomes -2.41 % (it fails the rule either way); b110 3.23 % becomes 1.28 %; b96 is unchanged at -1.51 %. The null stands, resting on four placements per arm and not five. |
| 178 tournament, 10 implementation sets per synthesis | six named sets and four AMD strategies | adder 10 of 10 (both syntheses); divider 7 of 10; isqrt 7 of 10; lzc 6 of 10; mac 8 of 10 | Weakened, not reversed. Pairs that share the place and route directives give the same result (for example `extra_netdelay` and `amd:Performance_NetDelay_high`; `explore` and `default` on lzc), so "the best AMD strategy equalled the best result on 4 of 5 designs" is partly the same placement reached by two names, not two independent agreements. The recorded 20 candidates per design are also 2 syntheses that were identical netlists on four designs (178 says so), so the distinct results are the 6 to 8 per synthesis, not 20. The winners and the gain figures stand; the cost multiples (35 to 120 times a default run) count runs, not distinct results. |
| 178d seed repeats (clock period 0.99, 1.01, 1.02 times nominal) | 3 to 4 per setting | all distinct in all 14 settings | No: a changed period changes the placement. |
| 216 live search cache (outcomes by plan) | 4 to 11 plans per design | adder 6 of 8 (three plans with identical WNS, hold slack and area: the same four directives plus, respectively, nothing, post-route `phys_opt_design` flags, and retiming in synthesis), mac 10 of 11 (two plans differing only in the phys_opt directive), the others all distinct | No. The search already skips a plan that ran; this adds the case of different plans with the same result. |
| 102 managed placement (p0, p0x Explore, p0y pblock) | 3 | not judged from records (block-internal evidence only) | No. Evidence with fingerprints will report `placements_distinct`. |

These are hints, not proofs. No old result file was edited; the notes in `../178_tournament/README.md` and `../248_pblock/README.md` point here.

## Records

| File | What it is |
|---|---|
| `measure.py`, `summarise.py` | the measurement driver (synthesis once per block, then each setting from the checkpoint through the closure runner) and the script that copies the records and writes the tables |
| `measured.json`, `measured.md` | one row per run: hashes (first 12 hex digits), WNS, cells, nets, dump and hash seconds, run seconds |
| `records/<block>/<setting>/` | per run: `placement_id.json` (full hashes), `timing_summary.rpt`, `utilization.rpt`, `run.tcl` (what Vivado executed), `done.txt` |
| `retro_count.py`, `retro_count.json` | the read-back of the 248, 178, 178d and 216 records, and the 248 rule recomputed on distinct settings |

## Known gaps and limits

* Two blocks, one run per setting, one part and one Vivado version: this shows that duplicates occur and which pairs they were here, not how often; the Vivado placer is deterministic here (the repeated default was identical), which is what makes an identical hash meaningful.
* The retro-count is from reports, not fingerprints: an identical report is a hint, not proof.
* The fir 64-tap timing run used a relaxed clock (8 ns) so that it times the dump and does not fight closure.
* The route dump of a design much larger than the 20741-cell block was not timed.

## Gotchas

* `flow/closure_recipes.guard_rendered_tcl` refuses `source`; it now allows exactly one fixed file (`flow/placement_id.tcl`), checked by a pattern, and `placement_fingerprint`. A default render (no fingerprint) is unchanged, so no golden moves.
* `flow/ipchar.tcl` and `flow/ipchar.py` carry small additions (one `source`, two `placement_fingerprint` lines, one `record` call per job); the characterisation JSON is unchanged. Brief 283's `ip_lib/*/char/` and `results/283_*` were not touched.
* A routed placement hash can differ from the placed one when `phys_opt_design` or the router moves a cell; both are recorded.

## Reproduce

The tests and the read-back need no Vivado; the measurement needs Vivado 2026.1, one heavy slot declared at 4G, and about two hours (the slowest runs took 25 minutes).

```
python3 -m pytest agent/tests/test_284_placement_fingerprint.py agent/tests/test_216_closure_recipes.py agent/tests/test_102_stage2.py
python3 results/284_placement_fingerprint/retro_count.py                 # no Vivado
# Vivado, one heavy slot, peak 4G: python3 results/284_placement_fingerprint/measure.py build/284 && python3 results/284_placement_fingerprint/summarise.py build/284
python3 flow/placement_id.py same results/284_placement_fingerprint/records/fir16/place_ExtraNetDelay_high results/284_placement_fingerprint/records/fir16/opt_ExploreWithRemap+place_ExtraNetDelay_high
```
