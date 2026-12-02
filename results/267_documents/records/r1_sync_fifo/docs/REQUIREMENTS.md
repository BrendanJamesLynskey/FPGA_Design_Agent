# Requirements: r1_sync_fifo

Owner: Requirements agent, with the user
Status: generated, not approved
Version: 2026e4a6e3c7

Every number, ID, hash and status below is filled by code from the design's records; the model writes only the prose blocks. A change to a record or to a prose block makes a new version, and an approval applies to one version only.

## Summary

<!-- filled:summary -->
- 23 requirements for `r1_sync_fifo`, read from spec.yaml: SHALL 23.
- Verification methods (T test, A analysis, I inspection, D demonstration): A 22, T 23.
- Evidence state: not evaluated 23.
- Agreed by a human: 0 of 23. With a rationale: 0 of 23.
<!-- /filled:summary -->

## Overview

<!-- prose:overview -->
This document states the requirements for r1_sync_fifo, a synchronous first-word-fall-through FIFO with a single clock and a synchronous, active-high reset input. A producer pushes words with a write request and a consumer pops them with a read request. The head entry is always visible on the read data output, so a reader sees the oldest unread word without waiting a clock. The block reports its state through full, empty, a registered almost_full flag and an occupancy count. The requirements serve the engineers who integrate the FIFO between a producer and a consumer, and those who verify it. They cover how count changes for each combination of write and read requests, the behaviour at the full and empty boundaries, first-in first-out ordering, the exact meaning of the status flags, the state after reset, the bound on count, and a timing target at a 10 ns clock period. The records show that every requirement is written in spec.yaml and is still a draft. No requirement has been agreed by a person, none carries a rationale, and none has been evaluated yet. The table lists the requirements together with the verification method (analysis, test, or both) assigned to each.
<!-- /prose:overview -->

## Requirements

<!-- filled:requirements -->
| ID | Modal | Requirement | Method | Evidence | Status | Origin |
|---|---|---|---|---|---|---|
| REQ-01 | SHALL | A write accepted with no read accepted increments count by 1. | A, T | REQ-01:bench_sync_fifo.test_fill_drain_order, REQ-01:bench_sync_fifo.test_random_traffic | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-22 | SHALL | A write accepted stores wr_data as the new tail entry. | A, T | REQ-22:bench_sync_fifo.test_fill_drain_order, REQ-22:bench_sync_fifo.test_reset_state | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-02 | SHALL | With full high, wr_en high, rd_en low, count stays equal to DEPTH. | A, T | REQ-02:bench_sync_fifo.test_full_behaviour | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-23 | SHALL | With full high, wr_en high, rd_en low, the stored entries are unchanged. | A, T | REQ-23:bench_sync_fifo.test_full_behaviour | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-03 | SHALL | A read accepted with no write accepted decrements count by 1. | A, T | REQ-03:bench_sync_fifo.test_fill_drain_order | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-04 | SHALL | With empty high, rd_en high, wr_en low, count stays equal to 0. | A, T | REQ-04:bench_sync_fifo.test_empty_behaviour | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-05 | SHALL | Entries are read in the order they were written. | A, T | REQ-05:bench_sync_fifo.test_fill_drain_order, REQ-05:bench_sync_fifo.test_simultaneous_mid | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-06 | SHALL | While empty is low, rd_data equals the oldest unread entry with 0 clocks of latency. | A, T | REQ-06:bench_sync_fifo.test_fill_drain_order, REQ-06:bench_sync_fifo.test_simultaneous_mid | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-07 | SHALL | With empty high, wr_en high, rd_en high, count becomes 1 at the next edge. | A, T | REQ-07:bench_sync_fifo.test_empty_behaviour | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-17 | SHALL | With empty high, wr_en high, rd_en high, the written word is the head after the edge. | A, T | REQ-17:bench_sync_fifo.test_empty_behaviour | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-08 | SHALL | With count in the range 1 to DEPTH-1, wr_en high, rd_en high, count is unchanged. | A, T | REQ-08:bench_sync_fifo.test_simultaneous_mid | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-09 | SHALL | With full high, wr_en high, rd_en high, count becomes DEPTH-1. | A, T | REQ-09:bench_sync_fifo.test_full_behaviour | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-10 | SHALL | full is high exactly when count equals DEPTH. | A, T | REQ-10:bench_sync_fifo.test_fill_drain_order, REQ-10:bench_sync_fifo.test_almost_full_threshold | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-11 | SHALL | empty is high exactly when count equals 0. | A, T | REQ-11:bench_sync_fifo.test_fill_drain_order | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-12 | SHALL | almost_full is a register that is high exactly when count is at least AF_LEVEL, at every clock edge. | A, T | REQ-12:bench_sync_fifo.test_almost_full_threshold | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-13 | SHALL | After rst is high at a clock edge, count is 0. | A, T | REQ-13:bench_sync_fifo.test_reset_state | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-18 | SHALL | After rst is high at a clock edge, empty is high. | A, T | REQ-18:bench_sync_fifo.test_reset_state | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-19 | SHALL | After rst is high at a clock edge, full is low. | A, T | REQ-19:bench_sync_fifo.test_reset_state | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-20 | SHALL | After rst is high at a clock edge, almost_full is low. | A, T | REQ-20:bench_sync_fifo.test_reset_state | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-14 | SHALL | After reset the first write after reset is the head entry. | T | REQ-14:bench_sync_fifo.test_reset_state, REQ-14:bench_sync_fifo.test_empty_behaviour | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-15 | SHALL | count never exceeds DEPTH. | A, T | REQ-15:bench_sync_fifo.test_full_behaviour, REQ-15:bench_sync_fifo.test_random_traffic | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-21 | SHALL | count never wraps below 0 on a read at empty. | A, T | REQ-21:bench_sync_fifo.test_empty_behaviour, REQ-21:bench_sync_fifo.test_random_traffic | not evaluated | written in spec.yaml (spec.yaml) |
| REQ-16 | SHALL | The design meets timing at a 10 ns clock period with defaults. | A, T | REQ-16:bench_sync_fifo.test_clock_period_10ns | not evaluated | written in spec.yaml (spec.yaml) |
<!-- /filled:requirements -->

## Rationale

<!-- filled:rationale -->
No rationale is recorded for this design.
<!-- /filled:rationale -->

## Defaults and confirmations

<!-- filled:defaults -->
| Question | Answer | Status | Risk |
|---|---|---|---|
| What happens to rd_data while empty is high? | Unconstrained; the implementation shows whatever the memory holds, and tests do not check it. | defaulted | high |
| Is wr_data or rd_data checked when the write is ignored (full)? | Ignored writes store nothing and are never observed. | defaulted | medium |
| Is a register map needed? | No; there is no test shell or register bus, so the single registers entry only documents count as an output. | defaulted | high |
| This design has no reset input. Is every reset a reconfiguration of the FPGA (the device is reprogrammed, so every register starts from its initial value), or does something restart the running design (then it needs a reset input)? | Every reset is a reconfiguration of the FPGA (reset model: reprogram): registers get initial values, control state included, and the design has no reset input. Record it in spec.yaml as reset: {model: reprogram}; a design that restarts whil | defaulted | high |
<!-- /filled:defaults -->

## Interface contract

<!-- filled:interface -->
| Item | Contract |
|---|---|
| clk | 1 bit(s); clock input of the block |
| rst | 1 bit(s); input, synchronous reset active high |
| wr_en | 1 bit(s); input, write request |
| wr_data | WIDTH bit(s); input, data to write |
| rd_en | 1 bit(s); input, read request (pop) |
| rd_data | WIDTH bit(s); output, head entry (first-word-fall-through) |
| full | 1 bit(s); output, count == DEPTH |
| empty | 1 bit(s); output, count == 0 |
| almost_full | 1 bit(s); output, registered, count >= AF_LEVEL |
| count | $clog2(DEPTH)+1 bit(s); output, number of entries held |
<!-- /filled:interface -->

## Change record

<!-- filled:changes -->
No change after a spec return is recorded.
<!-- /filled:changes -->

## Assumptions and open questions

<!-- prose:assumptions -->
The requirements take several answers for granted because no one has given them yet; each is recorded as a default, not a decision. First, rd_data while empty is high is treated as unconstrained: the implementation shows whatever the memory holds and tests do not check it. This is marked high risk, so anyone who reads rd_data while empty should confirm it. Second, when a write is ignored because the FIFO is full, nothing is stored and neither wr_data nor rd_data is checked; this is medium risk. Third, no register map is assumed, since there is no test shell or register bus; the single registers entry only documents count as an output. This is marked high risk. Fourth, the reset model is a question the records leave open. The default treats every reset as a reconfiguration of the FPGA, with registers taking initial values, but the interface lists a synchronous reset input, and several requirements describe the state after rst is high at a clock edge. The default answer says the design has no reset input, which does not match the interface record. This needs to be resolved by the design owner, along with whether spec.yaml should record reset as reprogram. Also, the modal verb is not stated in the source text of any requirement, so SHALL is a default there too. All four defaults are still marked defaulted, and nothing records that a person has confirmed them or any requirement. No evidence is attached to any requirement, so nothing here shows that the design meets them.
<!-- /prose:assumptions -->

## Records

<!-- filled:records -->
| File | SHA-256 | What it is |
|---|---|---|
| spec.yaml | 78cbe9371553a622 | the requirements |
| verif/testplan.yaml | dca1798a365d79f2 | the test plan |
<!-- /filled:records -->
