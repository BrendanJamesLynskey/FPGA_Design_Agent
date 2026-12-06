# crc32_step 0.2.0

One CRC-32 update (IEEE 802.3, reflected, polynomial 0xEDB88320) by a 32-bit word: two operands, one result, no state; the shape of a CPU custom instruction.

Generated from `ip.yaml` by `flow/net/ipdoc.py`; do not edit by hand.

**Verification: not assessed: no requirements recorded (no verif/testplan.yaml), so nothing here is traced to a requirement.** [VERIFIED.md](VERIFIED.md) is the generated, hash-pinned record; [what the label means](../../docs/verified.md).

Status: simulated bit-exact against model.py and zlib in both variants; built into a pinned copy of the BRV32P RV32 core as a custom instruction and run there in simulation (results/64a_hwsw); not run on a board.

## Parameters

| Name | Default | Allowed | Note |
|---|---|---|---|
| `IMPL` | word | word, byte, word_reg, byte_reg | implementation variant (see variants); the _reg variants register the operand inputs once (brief 286) |

Out-of-space values fail at elaboration with `$error` (tested: `IMPL=nibble`).

## Interfaces

- `operation`: native; in_valid, crc_in, data_in -> out_valid, crc_out (LATENCY clocks later)

Clocks: `clk`. Reset: `rst`, active high, synchronous.

## Latency and throughput

- result: the variant's latency (1, 4, 2 or 5 clocks for word, byte, word_reg, byte_reg) from the in_valid pulse to the out_valid pulse
- throughput: the variant's II (a new word every clock, or every 4 clocks)

## Evidence

Bit-exact against `model.py` (written from the CRC definition, not from the RTL) and against zlib over whole buffers; latency and II measured; cocotb with Icarus Verilog 12. Tests: `ip_lib/crc32_step/tb/test_crc32_step_rtl.py`.

Try it: `python3 -m pytest ip_lib/crc32_step/tb/test_crc32_step_rtl.py`.

Parameter points simulated: `IMPL=['word', 'byte', 'word_reg', 'byte_reg']`.

Seeded faults (`faults.yaml`, run by `hil/ip_faults.py --blocks crc32_step`):

| Fault | What it breaks | Result |
|---|---|---|
| `wrong_polynomial` | the normal (unreflected) polynomial in a reflected update | caught |
| `msb_first` | the word variant drops the last bit of the update | caught |
| `byte_order` | the byte variant starts from the most significant byte | caught |
| `accepts_while_busy` | an operation offered while the byte variant is busy restarts it (the II contract) | caught |
| `valid_early` | the byte variant reports after three bytes (latency 3, wrong result) | caught |
| `regin_data_stale` | the registered variants never capture the data operand (the first result is wrong) | not run |

## Variants

Selected by `IMPL`; every variant has the same ports, the same bit-exact result and the same tests. Latency is clocks from an accepted input to its result; II (initiation interval) is clocks between accepted inputs, 1 meaning a new input every clock.

| Variant | What | Latency | II | Use when |
|---|---|---|---|---|
| `word` | the 32-bit update in one clock (an XOR network) | `1` | `1` | the lowest latency: the custom-instruction variant and the word-per-clock stream. Measured: 95 LUTs out of context; inside the BRV32P core the core grows by 371 LUTs with it, and the hierarchy report shows the unit at 283 LUTs because synthesis merges logic in front of it into it, most likely the operand multiplexers (one run each; 97 LUTs with its hierarchy kept; results/64a_hwsw/core_ooc.json) |
| `byte` | one byte per clock through an 8-bit update, four clocks per word | `4` | `4` | area before speed. Measured: out of context no saving (98 LUTs against 95), but inside the BRV32P core it grows the core by 148 LUTs against 371 for word; as a custom instruction it costs three more stall clocks per word (2.29 against 1.54 cycles per byte) |
| `word_reg` | the word update with the three operand inputs registered once, so no path runs from a port into the XOR network | `2` | `1` | the operands come from another block or a port and the unit must meet a faster clock than the word variant does with its boundary timed; costs one clock of latency and 65 flip-flops (in_valid, crc_in, data_in) |
| `byte_reg` | the byte-per-clock update with the three operand inputs registered once | `5` | `4` | the same, for the area-first byte variant: the first byte update no longer starts at a port; one more clock of latency (5), the same II of 4 |

Measured at : built alone (out of context) on an Artix-7, xc7a100tcsg324-1, for a 4.0 ns clock (250 MHz), Vivado 2026.1 (build 6511674). Not run on a board.

| Variant | DSP | Block RAM tiles | LUT | Fmax estimate (MHz) | II | Latency |
|---|---|---|---|---|---|---|
| `word` | 0 | 0 | 95 | 221 | 1 | 1 |
| `byte` | 0 | 0 | 98 | 253 | 4 | 4 |
| `word_reg` | 0 | 0 | 99 | 283 | 1 | 2 |
| `byte_reg` | 0 | 0 | 97 | 299 | 4 | 5 |

Fmax is estimated from one routed run at the target clock (1000 / (period - WNS)); it is not a closure at that frequency. WNS (worst slack against the clock) below zero means the target was missed. The block's ports are timed: every input and output has a delay of a quarter of the period against a virtual clock that carries the block's clock insertion (briefs 274 and 276; an assumed budget, not a measured parent), so WNS and Fmax include the paths at the ports. Each row's `before_boundary` field in the JSON keeps the figures measured with the ports unconstrained.

<details><summary>Every measured point (4 rows; source: <a href="char/xc7a100tcsg324-1.json">char/xc7a100tcsg324-1.json</a>)</summary>

| Variant |  | LUT | FF | LUT RAM | Block RAM tiles | DSP | WNS (ns) | Fmax estimate (MHz) | Dynamic power (W) | Latency | II |
|---|---|---|---|---|---|---|---|---|---|---|
| `word` |  | 95 | 33 | 0 | 0 | 0 | -0.524 | 221.0 | 0.005 | 1 | 1 |
| `byte` |  | 98 | 92 | 0 | 0 | 0 | 0.048 | 253.0 | 0.009 | 4 | 4 |
| `word_reg` |  | 99 | 98 | 0 | 0 | 0 | 0.465 | 282.9 | 0.009 | 2 | 1 |
| `byte_reg` |  | 97 | 157 | 0 | 0 | 0 | 0.654 | 298.9 | 0.011 | 5 | 4 |

Dynamic power is vectorless (default toggle rates, no simulation activity): use it to rank variants, not as a measurement. Regenerate with `python3 -m flow.ipchar crc32_step` (Vivado, minutes per point).

</details>

## Boundary and reuse

- Registered outputs: yes.
- Clock crossings: none.
- Part, board or pin: none.
- Depends on: nothing.

## Cost table

measured costs are in the Variants section above.

Licence: MIT (this repository).

## Known gaps and limits

- The word variant has a combinational XOR network from the operand inputs to the result register: out of context that path has no register before it; with the boundary timed (brief 283) it is the worst path (from crc_in, WNS -0.524 ns at a 4 ns clock, Fmax estimate 221 MHz), and word_reg registers the operands (283 MHz). Inside a core, synthesis can merge the logic that drives the operands into the network, so the unit's line in a hierarchy report overstates it (283 LUTs in the BRV32P core, 97 with its hierarchy kept, 95 out of context); read the cost as the whole core's growth (371 LUTs: results/64a_hwsw/core_ooc.json).
- Board: no board run of this entry is recorded; its evidence is simulation and out-of-context builds.
- Seeded faults not run: `regin_data_stale`.

## Next steps

1. Run the BRV32P core with the custom instruction on a board and compare its CRC results with zlib.
2. Run word_reg inside the BRV32P core and compare the core's own Fmax with the word variant (registering the operands is built; not yet measured in the core).

## History

- 0.2.0 (brief 286): New variants `word_reg` and `byte_reg`: the operand inputs (`in_valid`, `crc_in`, `data_in`) are registered once, latency one clock more (2 and 5), II unchanged. The default and the other variants are unchanged.
- 0.1.0 (2026-11-13): First version (brief 64A+): two implementation variants (`word`, `byte`) behind one contract, bit-exact against `model.py` and zlib, latency and II measured, seeded faults, and a `function_unit` contract that `hwsw/cfu.py` turns into a CPU custom instruction.

Full entries: [CHANGELOG.md](CHANGELOG.md).
