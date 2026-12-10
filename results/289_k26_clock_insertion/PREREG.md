# Brief 289 pre-registration (written 2026-12-06, before any re-measurement of K26 rows)

## Diagnosis (done; records in `records/*.diag.txt`, Tcl in `diagnose.tcl`; block crc32_step, clock 4 ns, boundary 0.25, Vivado 2026.1)

| Part | `HD.CLK_SRC` the flow sets | Clock buffer cell | Insertion read by `ooc_insertion` (ns) |
|---|---|---|---|
| xc7a100tcsg324-1 | `BUFGCTRL_X0Y16` | none placed (the property models it) | 1.817 (after placement) |
| xck26-sfvc784-2LV-c | none (empty) | none | 0.043 after placement, 0.000 after routing (not applied) |
| xck26-sfvc784-2LV-c, set by hand | `BUFGCE_X0Y48` | none placed | 2.735 |
| xck26-sfvc784-2LV-c, set by hand | `BUFGCE_X0Y24` | none placed | 2.231 |
| xck26-sfvc784-2LV-c, set by hand | `BUFGCE_X0Y72` | none placed | 3.012 |
| xck26-sfvc784-2LV-c, set by hand | `BUFGCE_X0Y0` | none placed | 2.507 |

**Cause.** `flow/ooc_clock_src.py` has `SITES = {"a7": ..., "z7": ...}`: `site()` returns None for the K26 (`family()` gives `k26`, which
has no entry), so the flow never sets `HD.CLK_SRC` there, the clock port is an unbuffered net, and the insertion is the 0.04 ns of the clock net.
The K26 has 96 BUFGCE sites (X0Y0 to X0Y95, clock regions X1Y0 to X1Y3) and no BUFG or BUFGCTRL-only fabric of the 7-series kind
(32 BUFGCTRL sites exist, but the UltraScale+ global buffer of AMD's fabric clocking is the BUFGCE). Setting a BUFGCE site is accepted
by the tool and moves the insertion to 2.2 to 3.0 ns depending on the site (the tool times the route from the buffer site to the block's placement).

**Fix (chosen before the re-measurement).** `SITES["k26"] = "BUFGCE_X0Y24"`: the lowest insertion of the four sites tried (2.231 ns), in clock region X1Y1
near the middle of the device, as BUFGCTRL_X0Y16 sits mid-way up the 7-series part. The site is a model of one global buffer, not the parent's real one; the
spread over the four sites (2.2 to 3.0 ns) is stated beside every K26 figure. Only the K26 changes: `a7` and `z7` keep `BUFGCTRL_X0Y16`, the other
UltraScale+ parts (zu2) keep no property (not measured). `FDA_OOC_CLK_SRC` still overrides.

## Re-measurement (K26 only; nothing else changes)

Blocks, all their K26 rows (12 rows): **arp_responder** (2 rows, worst path at an input), **ipv4_udp_tx** (4 rows, worst path at an input),
**sg_dma** (6 rows; 4 have an internal worst path, `none`, and 2 end at an output). Chosen now, before running; no row is dropped or swapped afterwards.
Through the real flow (`python -m flow.ipchar <block> --part xck26-sfvc784-2LV-c --build-dir build/ipchar289 --no-record`; each file's own clock_ns,
defaults otherwise). Same RTL and tool as the existing rows (Vivado 2026.1).

Reported per row, old (the committed row) against new: insertion (from `ooc_boundary` / `ooc_boundary_refine` in the log), WNS, Fmax, worst-path kind.

Comparison rules (stated before the data):
- The expected direction is lower WNS and Fmax for rows whose worst path starts at an input port (the virtual reference clock now arrives about 2.2 ns
  late, the block's own clock too; input paths were read as conservative on the 7-series and the same is expected here), and little change for a
  register-to-register worst path. Whatever the direction, the numbers are reported as measured.
- The K26 flow reproduced the old rows exactly in brief 283's control (median spread 0.0 %), so a difference between old and new on a row is the clock-source
  setting, unless the netlist (LUT/FF count) also differs; a row whose LUT or FF count differs is flagged.
- Char files are not rewritten: new figures go in `records/` and the README; no char row is replaced. What the IP lookup reads is said plainly.
- 7-series unchanged: the jobs file written for xc7a100t has the same `clk_src` line before and after the fix (byte-identical `jobs.tcl` apart from paths), and
  one real run (crc32_step word, 4 ns, xc7a100t) reproduces the committed row (WNS -0.524 ns, Fmax 221.0 MHz) and the diagnosis insertion (1.817 ns).
- Not re-measured, stated as a known gap: the K26 rows of icmp_echo (4 rows), igmp_join (2) and ipv4_udp_rx (2): 8 rows.

Stopping rules: one run per row; a failed job is re-run once and both results kept.
