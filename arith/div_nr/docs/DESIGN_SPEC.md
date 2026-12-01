# Design specification: div_nr

Owner: Designer
Status: generated, not approved
Version: 0fc2f6802438

Every number, ID, hash and status below is filled by code from the design's records; the model writes only the prose blocks. A change to a record or to a prose block makes a new version, and an approval applies to one version only.

## Summary

<!-- filled:summary -->
- `div_nr`: div_nr.
- 5 interface items, 3 parameters, 0 clocks, 0 registers, 0 architecture blocks, 6 RTL files.
- 0 measured results; 0 gaps and 0 open questions recorded.
<!-- /filled:summary -->

## Overview

<!-- prose:overview -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:overview -->

## Identity and target

<!-- filled:identity -->
| Item | Value |
|---|---|
| design | div_nr |
| top module | div_nr |
<!-- /filled:identity -->

## Interface

<!-- filled:interface -->
| Name | Direction | Width | Description |
|---|---|---|---|
| clock |  |  | clk (rising edge) |
| reset |  |  | rst (synchronous, active high; clears only the valid pipeline, not the data path) |
| in |  |  | {"in_data": "{a, b}, 2*W bits, both unsigned and normalised (MSB set): a / b is in (1/2, 2)", "in_ready": "constant 1 (a free-running pipeline)", "in_valid": 1} |
| out |  |  | {"out_data": "q, W bits, unsigned: approximately a * 2**(W-1) / b (W - 1 fractional bits); meaningful only while out_valid is high", "out_valid": 1} |
| handshake |  |  | valid only: a new pair may be applied on every clock; out_valid is in_valid delayed by the latency; there is no stall, enable or back-pressure |
<!-- /filled:interface -->

## Parameters

<!-- filled:parameters -->
| Name | Value | Range | Meaning |
|---|---|---|---|
| W |  | 8 or more | operand width in bits (a and b are W-bit normalised significands) |
| A |  | 2 to W - 2 | seed-table address bits (2**A entries, the A bits below the leading one of b) |
| IT |  | 1 or more | iterations: Newton steps of the reciprocal, or Goldschmidt iterations |
<!-- /filled:parameters -->

## Clocks and resets

<!-- filled:clocks -->
No clock is recorded.

| Reset | Active | Note |
|---|---|---|
| reset |  | rst (synchronous, active high; clears only the valid pipeline, not the data path) |
<!-- /filled:clocks -->

## Register map

<!-- filled:registers -->
The design has no register map in its specification.
<!-- /filled:registers -->

## Architecture

<!-- filled:architecture -->
No architecture blocks are recorded.

| Variant | Latency (clocks) | Throughput | Protocol |
|---|---|---|---|
| newton | 2 + 4 * IT | one quotient per clock | valid only: in_ready is constant 1, fixed latency, one result per clock, no stall or enable; out_valid is in_valid delayed by the latency, results in input orde |
| goldschmidt | 2 + 2 * IT | one quotient per clock | valid only: in_ready is constant 1, fixed latency, one result per clock, no stall or enable; out_valid is in_valid delayed by the latency, results in input orde |
<!-- /filled:architecture -->

## Budgets and measured results

<!-- filled:budgets -->
No measured result is recorded.
<!-- /filled:budgets -->

## Design decisions and their reasons

<!-- prose:decisions -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:decisions -->

## Open items

<!-- filled:open -->
No open item is recorded.
<!-- /filled:open -->

## RTL files

<!-- filled:rtl -->
| File | SHA-256 |
|---|---|
| rtl/div_nr_gs.sv | c192496d57341e61 |
| rtl/div_nr_iter.sv | d40b4887866d7e2d |
| rtl/div_nr_newton.sv | 47c58dc775e1bcb3 |
| rtl/div_nr_ooc.sv | a6d62328498ca6bb |
| rtl/div_nr_seed.sv | fc74db002d2a501e |
| rtl/div_nr_sel.sv | 6e5b09a5dbc5639f |
<!-- /filled:rtl -->

## Records

<!-- filled:records -->
| File | SHA-256 | What it is |
|---|---|---|
| spec.yaml | 7cc00e95e4218e45 | the specification |
<!-- /filled:records -->
