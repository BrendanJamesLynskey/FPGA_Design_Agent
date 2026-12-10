# mdio_master 0.2.0

PHY management (MDIO, IEEE 802.3 clause 22): the two-wire bus (MDC clock, MDIO data) that reads and writes an Ethernet PHY chip's registers; one access at a time, MDC = clk / (2 x DIV), the line released for the PHY in a read from the turnaround on.

Generated from `ip.yaml` by `flow/net/ipdoc.py`; do not edit by hand.

**Verification: not assessed: no requirements recorded (no verif/testplan.yaml), so nothing here is traced to a requirement.** [VERIFIED.md](VERIFIED.md) is the generated, hash-pinned record; [what the label means](../../docs/verified.md).

Status: Meets 125 MHz out of context (263-270 MHz estimated at a 250 MHz target with the block boundary timed, brief 283; 285-307 MHz with the ports unconstrained); simulated against a clause 22 PHY model at DIV 2, 5 and 32; frame timing proved by k-induction at DIV 2 (SymbiYosys); built alone on an Artix-7 with Vivado 2026.1; first written for designs/b58a_trigger (its own copy is used there); not yet run on a board as a library entry.

## Parameters

| Name | Default | Allowed | Note |
|---|---|---|---|
| `DIV` | 32 | 2..1024 | clocks per half MDC period |
| `IMPL` | base | base, reg_in | implementation variant (see variants); reg_in registers the inputs once (brief 286) |

Out-of-space values fail at elaboration with `$error` (tested: `DIV=1`, `DIV=1025`).

## Interfaces

- `cmd`: native; go, rd, phy[4:0], reg_a[4:0], wdata[15:0], rdata[15:0], busy. go is taken while busy is low; rdata holds the value read once busy falls
- `mdio`: native; mdc, mdio_o, mdio_t, mdio_i. mdio_t = 1 releases the line (the board top makes the tristate; the pin needs a pull-up); mdio_i must be synchronised by the board top

Clocks: `clk` (any; DIV sets MDC (at 125 MHz, DIV 32 gives 1.95 MHz, under the 2.5 MHz of clause 22)). Reset: `rst`, active high, synchronous.

## Latency and throughput

- go_to_busy: 1 clock (base) or 2 clocks (reg_in), counted from the go clock to the first clock with busy high
- frame: 64 bit times of 2 x DIV clocks from go to busy falling (measured in the bench and proved formally)
- throughput: one register access per 128 x DIV clocks plus one idle clock

## Evidence

cocotb against a clause 22 PHY written from IEEE 802.3 clause 22.2.4.5 (ip_lib/mdio_master/model.py) that samples on rising MDC and answers reads after a random clock-to-output delay; every bit driven, the releases, MDIO steady a clock either side of each rising MDC edge, the MDC period, the frame length and the values read; Icarus Verilog 12. Formal: the frame position, the MDC waveform, the releases and the setup and hold rule proved by k-induction at DIV 2, and a whole read covered. Tests: `flow/net/tests/test_63d_mdio_rtl.py`, `flow/net/tests/test_63d_formal.py`.

Try it: `python3 -m pytest flow/net/tests/test_63d_mdio_rtl.py flow/net/tests/test_63d_formal.py` (the formal jobs need SymbiYosys on PATH; they are skipped without it).

Parameter points simulated: `IMPL=['base', 'reg_in'], DIV=32`; `DIV=2`; `DIV=5`.

Terms (ARP, ICMP, IGMP, MDIO, RMII, RGMII, VLAN, pause, OOC, WNS, Fmax) are defined in [the library's terms](../README.md#terms).

Seeded faults (`faults.yaml`, run by `flow/net/faults.py`):

| Fault | What it breaks | Result |
|---|---|---|
| `mdio_preamble_31_ones` | the preamble has 31 ones before the start bits | caught |
| `mdio_turnaround_driven` | in a read the station drives the second turnaround bit that belongs to the PHY | caught |
| `mdio_read_lsb_first` | the read value is assembled least significant bit first (clause 22 sends the most significant first) | caught |
| `mdio_release_without_hold` | the line is released one clock after the last rising edge of MDC, short of the hold time at small DIV | caught |
| `mdio_regin_line_not_captured` | the reg_in variant never captures the line, so every read returns the reset value of the register | not run |

## Variants

Selected by `IMPL`; every variant has the same ports, the same bit-exact result and the same tests. Latency is clocks from an accepted input to its result; II (initiation interval) is clocks between accepted inputs, 1 meaning a new input every clock.

| Variant | What | Latency | II | Use when |
|---|---|---|---|---|
| `base` | go, rd, phy, reg_a, wdata and mdio_i go straight into the frame logic | `1` | `128 * DIV + 1` | the command comes from registers in the same clock domain; with the boundary timed the go and rd ports are the worst path (263-270 MHz estimated at a 4 ns target) |
| `reg_in` | go, rd, phy, reg_a, wdata and mdio_i are registered once at the ports; mdio_i is sampled one clock later from its register, which is the same instant on the line | `2` | `128 * DIV + 2` | the command ports come from another block or a pin and the unit must meet a faster clock than base does with its boundary timed; a frame starts one clock after go (busy rises one clock later), the MDC waveform, the sampling instant, the hold times and rdata are unchanged; 5 + 5 + 16 + 1 + 1 + 1 = 29 flip-flops |

Measured at DIV 32: built alone (out of context) on an Artix-7, xc7a100tcsg324-1, for a 4.0 ns clock (250 MHz), Vivado 2026.1 (build 6511674). Not run on a board.

| Variant | DSP | Block RAM tiles | LUT | Fmax estimate (MHz) | II | Latency |
|---|---|---|---|---|---|---|
| `base` | 0 | 0 | 99 | 270 | - | - |
| `reg_in` | 0 | 0 | 98 | 274 | 4098 | 2 |

Fmax is estimated from one routed run at the target clock (1000 / (period - WNS)); it is not a closure at that frequency. WNS (worst slack against the clock) below zero means the target was missed. The block's ports are timed: every input and output has a delay of a quarter of the period against a virtual clock that carries the block's clock insertion (briefs 274 and 276; an assumed budget, not a measured parent), so WNS and Fmax include the paths at the ports. Each row's `before_boundary` field in the JSON keeps the figures measured with the ports unconstrained.

<details><summary>Every measured point (4 rows; source: <a href="char/xc7a100tcsg324-1.json">char/xc7a100tcsg324-1.json</a>)</summary>

| Variant | DIV | LUT | FF | LUT RAM | Block RAM tiles | DSP | WNS (ns) | Fmax estimate (MHz) | Dynamic power (W) | Latency | II |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `base` | 32 | 99 | 162 | 0 | 0 | 0 | 0.294 | 269.8 | 0.002 | - | - |
| `base` | 2 | 101 | 167 | 0 | 0 | 0 | 0.196 | 262.9 | 0.003 | - | - |
| `reg_in` | 32 | 98 | 191 | 0 | 0 | 0 | 0.353 | 274.2 | 0.004 | 2 | 4098 |
| `reg_in` | 2 | 104 | 196 | 0 | 0 | 0 | 0.220 | 264.6 | 0.004 | 2 | 258 |

Dynamic power is vectorless (default toggle rates, no simulation activity): use it to rank variants, not as a measurement. Regenerate with `python3 -m flow.ipchar mdio_master` (Vivado, minutes per point).

</details>

## Boundary and reuse

- Registered outputs: yes (mdc, mdio_o, mdio_t, busy, rdata).
- Clock crossings: none inside; mdio_i comes from the pin through the board top's synchroniser.
- Part, board or pin: none (the tristate buffer is the board top's).
- Depends on: nothing.

## Cost table

measured out of context: see the Cost section above.

Licence: MIT (this repository).

## Known gaps and limits

- Clause 22 only (no clause 45 indirect access); no preamble suppression; one access at a time; the line changes DIV clocks after each rising edge of MDC, so the hold time is DIV clock periods (at least 10 ns asks DIV >= 2 at 125 MHz).
- Board: no board run of this entry is recorded; its evidence is simulation and out-of-context builds.
- Seeded faults not run: `mdio_regin_line_not_captured`.

## Next steps

1. Run the library entry on a board against a real PHY (the KR260 or the Nexys A7 network design).

## History

- 0.2.0 (brief 286): New variant `reg_in` (parameter `IMPL`, default `base`): the command inputs and mdio_i are registered once; busy rises one clock after go, mdio_i is sampled at the same instant on the line as before. `base` is unchanged. Bench, seeded faults at both.
- 0.1.0 (2026-11-12): Initial version: simulated against a Python model, seeded faults caught, formal checks (bounded except where the README says proved), out-of-context cost on an Artix-7 (Vivado 2026.1); not run on a board. See README.md.

Full entries: [CHANGELOG.md](CHANGELOG.md).
