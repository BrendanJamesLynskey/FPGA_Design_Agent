# Brief 292 pre-registration (written 2026-12-07, before any run)

Background: brief 289 gave the Kria K26's block-alone builds a clock-buffer site (`SITES["k26"] = "BUFGCE_X0Y24"`, `flow/ooc_clock_src.py`) and re-measured 12 of the 20 K26
characterisation rows into `results/289_k26_clock_insertion/records/` without rewriting any char file. The committed K26 char files (`ip_lib/<block>/char/xck26-sfvc784-2LV-c.json`)
still hold brief 283's figures, measured with no buffer modelled (insertion about 0.04 ns), and the IP lookup reads them.

## Rows

The 8 rows brief 289 did not re-measure (its known-gaps section), all at 8 ns, Vivado 2026.1, part `xck26-sfvc784-2LV-c`:

| Block | Rows |
|---|---|
| icmp_echo | bram BUF_BYTES 2048; bram 16384; lutram 2048; lutram 16384 (TTL 64) |
| igmp_join | base N_GROUPS 4; base N_GROUPS 8 |
| ipv4_udp_rx | base N_PORTS 4; base N_PORTS 8 |

The other 12 K26 rows (arp_responder 2, ipv4_udp_tx 4, sg_dma 6) are run again as well, through the same command. Reason: brief 289's build directories were removed, so only its
summary figures survive, not the complete row (resources, hold slack, pulse width, power) a char file needs. Brief 283's control showed the K26 flow repeats exactly, so these 12 should
reproduce brief 289's WNS to the third decimal; any row that does not is reported against brief 289's figure, and the new run is the one used. No row is dropped or swapped afterwards.

Command, one batch per block, each file's own `clock_ns`, defaults for everything else:
`python -m flow.ipchar <block> --part xck26-sfvc784-2LV-c --build-dir build/ipchar292 --no-record` (the char files are then rewritten by `results/292_k26_remeasure/apply.py`,
under the rule below, from these runs only).

## Measures, per row

Insertion (the `ooc_boundary_refine` value in the log, the one the boundary delays end up referenced to), WNS, Fmax (`fmax_mhz`, the figure the lookup reads), LUT and FF, and the
worst path's kind (input port, output port, both, none) and, from the worst setup report, whether it starts or ends at a port or is internal. Old = the committed row; new = this run.

## Comparison rules (stated before the data)

- Same as brief 289: an input-started worst path is expected to lose slack (the virtual reference clock now arrives about 2 ns late); a register-to-register worst path is expected to
  change little; whatever the direction, the numbers are reported as measured. A row whose LUT or FF count differs from the old row is flagged, not discarded.
- A change of Fmax beyond 3 % counts as a change; inside 3 % is not claimed as one (one placement per row; no repeat with a perturbed placement).
- The headline counts rows losing more than 3 %, gaining more than 3 %, the median and the range, over the 20 rows and over the 8 new ones separately.

## The rule for the lookup and the char files (decided now)

1. **Every K26 char row (all 20) takes the new figures** (lut, ff, lutram, srl, bram_tiles, ramb36, ramb18, dsp, wns_ns, whs_ns, wpws_ns, fmax_setup_mhz, fmax_mhz, fmax_bound,
   fmax_clock_buffer_mhz, power_w, worst_path_port) from this brief's run, and the **old row's figures stay in the same row as `before_clock_source`** (lut, ff, wns_ns, fmax_setup_mhz,
   fmax_mhz, fmax_bound, worst_path_port, date), the form brief 283 used for `before_boundary`. Each row's `before_boundary` is left as it is. Each file gets a `clock_source` field
   (the site, the family) and a sentence in `flow`.
2. The only reasons a row keeps its old figures: its new run did not finish with status ok after one re-run (both results kept in `records/`), or the new run is not a K26 run at the
   same clock. Such a row is listed in the README with the reason; none is expected.
3. The lookup (`agent ip`, `flow/ipvariants.py`) reads each row's own figures, so after this brief it reads the new K26 figures for all 20 rows. The README says, for each of the six K26
   blocks, what the lookup read before and reads now, and whether the ranking of variants, or the set meeting the entry's clock, changed (the 283 ranking check, K26 points only).
4. `ip.yaml` status sentences and the generated READMEs, `VERIFIED.md` and `verified.json` of the six blocks are regenerated or edited so they quote the new K26 figures; the
   Artix-7 and Zynq-7000 rows and the RTL are not touched. The 286 work (PR #418, registered variants) is not touched.
5. The flow is not changed except to record `before_clock_source` and `clock_source` (`flow/ipchar.py`), the matching README sentence (`flow/net/ipdoc.py`) and the row key
   (`flow/ipvariants.py`).

Stopping rules: one run per row; a failed job is re-run once and both results kept. The run stops if the weekly usage (all models) reads 15 %.

## Amendment 1 (2026-12-07, before any run of the added rows): the 10 registered-variant K26 rows of brief 286

PR #418 (brief 286) merged to main after this pre-registration and added 10 K26 characterisation rows of registered variants, measured without the clock buffer model:
arp_responder `reg_in` (CACHE_N 4, 16), icmp_echo `bram_reg` and `lutram_reg` (BUF_BYTES 2048, 16384), igmp_join `reg_in` (N_GROUPS 4, 8), ipv4_udp_rx `reg_cfg` (N_PORTS 4, 8).
Brief 286's registered-against-base comparison on the K26 was therefore made with the registered side unbuffered and the base side unbuffered (both before brief 289); the base side is now buffer-modelled.

- **Rule extended:** the rule above applies to these 10 rows unchanged: new figures from a run with `HD.CLK_SRC BUFGCE_X0Y24`, the 286 figures kept in the row as `before_clock_source`; none excepted unless its run fails twice. The char file merge keeps both sides' rows (the re-measured base rows of this brief beside 286's variant rows). The 286 RTL and the 286 non-K26 rows are not touched.
- **Rows run:** only the 10 (the base rows are not run again; their figures are those of this brief's runs, which reproduced brief 289 exactly where both existed). Command: `python -m flow.ipchar <block> --part xck26-sfvc784-2LV-c --only <variant> --build-dir build/ipchar292b --no-record`, each file's own clock (8 ns), then `--parse-only`.
- **Comparison, decided now:** for each of the 10 variant rows, its Fmax against the base row of the same parameter point, both buffer-modelled (the variant row's gain = its Fmax over the base row's, in %); the same figure before (both without the buffer: 286's rows against this brief's `before_clock_source` of the base rows). The statement "286's registered-over-base gain on the K26 still holds" is made per block only if the sign is the same and the gain is above 3 % on at least as many points as before; otherwise it is reported as reduced or reversed, with the numbers. One placement per row; a difference under 3 % is not claimed.
- Stopping rules: as above (one run per row, a failed job re-run once, both kept; stop at 15 % of the week, all models). Heavy slot taken afresh, declared peak 5G.
