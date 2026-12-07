# igmp_join 0.3.0

Multicast group membership for a host (IGMPv2, RFC 2236) for up to 8 configured groups: unsolicited reports on joining, reports in answer to general, group-specific and version 3 queries after a random delay, suppression by other hosts' reports, leaves. IGMPv2 only: IGMPv3 reports are not implemented (a version 3 query is answered as version 2).

Generated from `ip.yaml` by `flow/net/ipdoc.py`; do not edit by hand.

**Verification: not assessed: no requirements recorded (no verif/testplan.yaml), so nothing here is traced to a requirement.** [VERIFIED.md](VERIFIED.md) is the generated, hash-pinned record; [what the label means](../../docs/verified.md).

Status: Meets 125 MHz out of context on xc7a100t-1 (Fmax estimates 128 MHz at 4 and 8 groups, WNS +0.16 to +0.21 ns, the same as before the block boundary was timed, brief 283) and with margin on xck26-2LV (215-220 MHz for the base variant and 216-249 MHz for reg_in with the clock buffer modelled, brief 292). Version 0.2.0 starts a frame 3 clocks after the group is picked and acts on a received query or report 1 clock later. Simulated against RFC 2236 (directed sequence, every frame compared with the model, scapy decoding); built alone out of context with Vivado 2026.1 (single runs at 8 ns, estimates); not yet run on a board (the Nexys A7 network design carries it behind eth_mac_rmii; built, not yet run: a cable check comes first, see designs/b63d_nexys_net/host/PLAN.md).

## Parameters

| Name | Default | Allowed | Note |
|---|---|---|---|
| `N_GROUPS` | 4 | 1..8 |  |
| `TICK_CLKS` | 12500000 | 1..16777215 | clocks per tick; RFC 2236 counts tenths of a second (12_500_000 at 125 MHz) |
| `UNSOL_TICKS` | 100 | 1..255 | the repeat of a join's report comes within this many ticks |
| `IMPL` | base | base, reg_in | implementation variant (see variants); reg_in registers the inputs once (brief 286) |

Out-of-space values fail at elaboration with `$error` (tested: `N_GROUPS=0`, `N_GROUPS=9`, `TICK_CLKS=0`, `UNSOL_TICKS=0`, `UNSOL_TICKS=256`).

## Interfaces

- `s_axis`: axis (dir slave, tdata 8, tuser 1, tready always 1). received Ethernet frames without FCS
- `m_axis`: axis (dir master, tdata 8, tready True). 46-byte reports and leaves (TTL 1, Router Alert); the MAC pads them
- `config`: native; own_mac[47:0], own_ip[31:0], groups[N_GROUPS*32-1:0], group_en[N_GROUPS-1:0]. a group joins when its group_en rises and leaves when it falls; the MAC filter must accept the groups (01-00-5E plus the low 23 bits)
- `events`: native; ev_query, ev_report, ev_leave, ev_suppressed

Clocks: `clk`. Reset: `rst`, active high, synchronous.

## Latency and throughput

- report: a join's first report follows 3 clocks after the group is picked (no tick wait; 0.1.0 was at once); query answers after a random 1..Max Response Time ticks, checked against that window in the bench
- throughput: one frame at a time, lowest group first

## Evidence

cocotb, a directed sequence written from RFC 2236 with short ticks: joins (a report at once and one repeat), general, group-specific and version 3 queries answered within the Max Response Time, the timer-restart rule, a query with a bad checksum ignored, suppression by another host's report, leaves only after being the last reporter; every frame compared byte for byte with ip_lib/igmp_join/model.py and decoded by scapy; Icarus Verilog 12. Formal (bounded): every frame 46 bytes and the AXI-Stream protocol rules (valid held until ready, data steady while waiting) on m_axis; an independent adversarial bench adds report timing in ticks, version 1 queries and scapy-built frames. Tests: `flow/net/tests/test_63d_igmp_rtl.py`, `flow/net/tests/test_63d_adversarial_rtl.py`, `flow/net/tests/test_63d_formal.py`.

Try it: `python3 -m pytest flow/net/tests/test_63d_igmp_rtl.py flow/net/tests/test_63d_adversarial_rtl.py flow/net/tests/test_63d_formal.py` (the formal jobs need SymbiYosys on PATH; they are skipped without it).

Parameter points simulated: `IMPL=['base', 'reg_in'], N_GROUPS=4, TICK_CLKS=40, UNSOL_TICKS=10`; `N_GROUPS=1, TICK_CLKS=25, UNSOL_TICKS=1`; `N_GROUPS=8, TICK_CLKS=60, UNSOL_TICKS=20`.

Terms (ARP, ICMP, IGMP, MDIO, RMII, RGMII, VLAN, pause, OOC, WNS, Fmax) are defined in [the library's terms](../README.md#terms).

Seeded faults (`faults.yaml`, run by `flow/net/faults.py`):

| Fault | What it breaks | Result |
|---|---|---|
| `igmp_no_router_alert` | the Router Alert option is missing from reports and leaves | caught |
| `igmp_no_suppression` | another host's report does not cancel our pending report | caught |
| `igmp_leave_always` | a leave is sent even when another host sent the last report | caught |
| `igmp_timer_never_restarted` | a query with a shorter Max Response Time does not shorten a running timer | caught |
| `igmp_ttl_two` | reports leave with TTL 2 instead of 1 | caught |
| `igmp_timer_always_restarted` | a query with a longer Max Response Time restarts a running timer (found by the independent review) | caught |
| `igmp_join_regin_table_not_captured` | the reg_in variant never captures the group table (every group is zero) | not run |

## Variants

Selected by `IMPL`; every variant has the same ports, the same bit-exact result and the same tests. Latency is clocks from an accepted input to its result; II (initiation interval) is clocks between accepted inputs, 1 meaning a new input every clock.

| Variant | What | Latency | II | Use when |
|---|---|---|---|---|
| `base` | the ports go straight into the logic they feed | `3` | `1` | the lowest latency; with the boundary timed (brief 283) the worst path starts at an input port: the group table |
| `reg_in` | the receive stream (always ready), own_mac, own_ip, the group table and the enables are registered once | `3` | `1` | the group table, the own addresses or the receive stream come from another block or a pin and the unit must meet a faster clock than base does with its boundary timed; a join, a leave or a query verdict is seen one clock later; m_axis_tready is a handshake input and is not registered |

Measured at N_GROUPS 4, TICK_CLKS 12500000, UNSOL_TICKS 100: built alone (out of context) on an Artix-7, xc7a100tcsg324-1, for a 8.0 ns clock (125 MHz), Vivado 2026.1 (build 6511674). Not run on a board.

| Variant | DSP | Block RAM tiles | LUT | Fmax estimate (MHz) | II | Latency |
|---|---|---|---|---|---|---|
| `base` | 0 | 0 | 1010 | 128 | - | - |
| `reg_in` | 0 | 0 | 695 | 128 | 1 | 3 |

Fmax is estimated from one routed run at the target clock (1000 / (period - WNS)); it is not a closure at that frequency. WNS (worst slack against the clock) below zero means the target was missed. The block's ports are timed: every input and output has a delay of a quarter of the period against a virtual clock that carries the block's clock insertion (briefs 274 and 276; an assumed budget, not a measured parent), so WNS and Fmax include the paths at the ports. Each row's `before_boundary` field in the JSON keeps the figures measured with the ports unconstrained.

<details><summary>Every measured point (4 rows; source: <a href="char/xc7a100tcsg324-1.json">char/xc7a100tcsg324-1.json</a>)</summary>

| Variant | N_GROUPS | TICK_CLKS | UNSOL_TICKS | LUT | FF | LUT RAM | Block RAM tiles | DSP | WNS (ns) | Fmax estimate (MHz) | Dynamic power (W) | Latency | II |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `base` | 4 | 12500000 | 100 | 1010 | 568 | 0 | 0 | 0 | 0.205 | 128.3 | 0.023 | - | - |
| `base` | 8 | 12500000 | 100 | 1514 | 661 | 0 | 0 | 0 | 0.161 | 127.6 | 0.036 | - | - |
| `reg_in` | 4 | 12500000 | 100 | 695 | 502 | 0 | 0 | 0 | 0.208 | 128.3 | 0.021 | 3 | 1 |
| `reg_in` | 8 | 12500000 | 100 | 1519 | 1016 | 0 | 0 | 0 | 0.007 | 125.1 | 0.037 | 3 | 1 |

Dynamic power is vectorless (default toggle rates, no simulation activity): use it to rank variants, not as a measurement. Regenerate with `python3 -m flow.ipchar igmp_join` (Vivado, minutes per point).

</details>

## Boundary and reuse

- Registered outputs: yes.
- Clock crossings: none.
- Part, board or pin: none.
- Depends on: nothing.

## Cost table

measured out of context: see the Cost section above.

Licence: MIT (this repository).

## Known gaps and limits

- IGMPv2 host side only: no IGMPv3 reports or source filtering (a version 3 query is answered as a version 2 query, RFC 3376 7.2.1); no version 1 router compatibility timer; the random delay comes from a 16-bit LFSR; measured Fmax estimates 128 MHz (xc7a100t-1) out of context; the added pipeline stage moves some decisions one clock later, so a same-clock race between a frame's verdict and a free-running input (a tick, a flush, a lookup, an output handshake) resolves one clock later than in 0.1.0 (no bench reaches these races; the CHANGELOG lists them); the formal checks were written for 0.1.0 and run in CI on 0.2.0.
- Board: no board run of this entry is recorded; its evidence is simulation and out-of-context builds.
- Seeded faults not run: `igmp_join_regin_table_not_captured`.

## Next steps

1. Time the block in context behind eth_mac_rgmii on the KR260 (out-of-context numbers are single runs).
2. Run designs/b63d_nexys_net on the board and record the joins on a switch.

## History

- 0.3.0 (brief 286): New variant `reg_in` (parameter `IMPL`, default `base`): the receive stream, own_mac, own_ip, groups and group_en are registered once; a join, a leave or a query verdict is seen one clock later. `base` is unchanged.
- 0.2.0 (2026-11-16): Pipelined to meet 125 MHz out of context on xc7a100t-1 (brief 88; Vivado 2026.1, single runs). Behaviour is unchanged apart from latency: see the status line and the latency entry in ip.yaml. Same-clock races between a frame's verdict and free-running inputs (a tick, a flush, a lookup, an output handshake) resolve one clock later than in 0.1.0; no bench reaches them. Seeded faults re-expressed for the new RTL.
- 0.1.0 (2026-11-12): Initial version: simulated against a Python model, seeded faults caught, formal checks (bounded except where the README says proved), out-of-context cost on an Artix-7 (Vivado 2026.1); not run on a board. See README.md.

Full entries: [CHANGELOG.md](CHANGELOG.md).
