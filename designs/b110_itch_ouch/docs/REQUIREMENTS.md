# Requirements: b110_itch_ouch

Owner: Requirements agent, with the user
Status: generated, not approved
Version: 5811faf9b81a

Every number, ID, hash and status below is filled by code from the design's records; the model writes only the prose blocks. A change to a record or to a prose block makes a new version, and an approval applies to one version only.

## Summary

<!-- filled:summary -->
- 17 requirements for `b110_itch_ouch`, read from verif/testplan.yaml: SHALL 17.
- Verification methods (T test, A analysis, I inspection, D demonstration): A 1, T 17.
- Evidence state: fail 1, partially_verified 3, stale 13.
- EARS pattern (advisory, `flow/req_style.py`): event (condition last) 1, state (condition last) 1, ubiquitous 14, unwanted (condition last) 1. Acceptance criterion stated: 0 of 17.
- Agreed by a human: 0 of 17. With a rationale: 17 of 17.
- Roll-up label: not verified: 1 of 17 requirements fail.
<!-- /filled:summary -->

## Overview

<!-- prose:overview -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:overview -->

## Requirements

<!-- filled:requirements -->
| ID | Modal | Requirement | EARS | Acceptance | Method | Evidence | Status | Origin |
|---|---|---|---|---|---|---|---|---|
| B110-F-ORDER-BYTES | SHALL | Each order frame with a good FCS equals the reference frame byte for byte (Ethernet, IPv4, TCP headers, SoupBinTCP 3.00 length and type, OUCH 5.0 Enter Order fields, ClOrdID, appendage), the orders come in order with UserRefNum rising by one per accepted candidate, and a frame with a wrong FCS is never an order. | ubiquitous | not stated | T | V-UVM-ORDERS, V-UVM-SVA | stale | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/spec_notes.md#3-ouch-50-hardware-rtlouch_entersv-section-21-type-o-enter-order) |
| B110-F-MOLD | SHALL | For every packet the packet, message, gap, missing, duplicate, overlap, session, heartbeat, end-of-session, short, truncated and bad-length counters and the gap, session-lock and end-of-session flags equal the reference model's at every checkpoint, with 1, 3 and 6 messages a packet and at every frame alignment. | ubiquitous | not stated | T | V-UVM-MOLD | stale | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/itch_ouch.md#2-behaviour-in-detail) |
| B110-F-BOOK | SHALL | Message-type counters, malformed and skipped messages, unwatched locates, missing/duplicate/overflowing orders, ladder overflow and over-execution counters, the candidate count and the per-instrument inexact flags equal the reference model's, including the edge cases of an empty book, a full ladder, a table-index collision and a replace. | ubiquitous | not stated | T | V-UVM-BOOK | stale | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/itch_ouch.md#2-behaviour-in-detail) |
| B110-F-RISK | SHALL | Not armed, kill switch, untrusted or gap-halted, inexact book, quantity, position limit per instrument, price band and missing bid refuse a candidate exactly as the reference does; the position and the order number advance only for an accepted candidate. | ubiquitous | not stated | T | V-UVM-RISK | stale | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/itch_ouch.md#2-behaviour-in-detail) |
| B110-F-UDP | SHALL | Destination MAC (unicast or the group's multicast address), EtherType, IPv4 version and header length, fragments, protocol, destination address and port, UDP length against the IP length, and the IPv4 header checksum; EN = 0 drops everything. | ubiquitous | not stated | T | V-UVM-UDP | stale | written in verif/testplan.yaml (designs/b96_kr260_10g/rm_gp_itch/docs/itch_integration.md#2-the-path-block-by-block) |
| B110-S-STRICT | SHALL | With STRICT set (the default, owner decision 31) no order leaves with a good FCS when the frame that carried its message has a bad FCS, or when that frame's verdict is not yet known at the order's last word; such an order leaves with a wrong FCS. Cut-through is a documented option with a measured window. | event (condition last) | not stated | T | V-UVM-STRICT, V-UVM-SVA | stale | written in verif/testplan.yaml (designs/b96_kr260_10g/rm_gp_itch/docs/itch_integration.md#4-the-late-frame-check-and-what-happens-to-an-order-on-a-bad-frame) |
| B110-F-SEQ-POISON | SHALL | The TCP sequence number of an order is the loaded number plus 59 for every segment that left with a good FCS; a frame poisoned (wrong FCS) by the multiplexer, because its trigger frame was bad or unverified, does not advance it. | ubiquitous | not stated | T | V-UVM-SEQ | stale | written in verif/testplan.yaml (designs/b96_kr260_10g/rm_gp_itch/docs/itch_integration.md#5-registers-and-what-a-user-could-guess-wrong) |
| B110-V-COVERAGE | SHALL | Every bin of the bench's coverage plan (message types, messages a packet, Mold events, header drops, book edge cases, risk refusals, order outcomes, bad-FCS crosses, frame alignments, backpressure) is hit by the recorded regression. | ubiquitous | not stated | T | V-UVM-COV | stale | written in verif/testplan.yaml (designs/b96_kr260_10g/rm_gp_itch/verif/uvm/README.md#functional-coverage) |
| B110-V-MUTATION | SHALL | A blind mutation sweep (mutants made from the RTL text and a seed only, equivalent mutants decided by a formal miter) scores at least 90 % even if every undecided mutant counted as a survivor. | unwanted (condition last) | not stated | T | V-UVM-MUT | fail | written in verif/testplan.yaml (designs/b96_kr260_10g/rm_gp_itch/verif/uvm/README.md#mutation-score) |
| B110-S-QTY | SHALL | A level size that would pass 2^32 - 1 saturates and makes the instrument inexact (counted as lvovf); an Add of zero shares is never entered; an order price (candidate price plus offset) that passes 2^32 - 1 is refused as band; no ladder level or order-table entry is ever written live with zero size (brief 188, bounded proof from reset). | ubiquitous | not stated | A, T | V-FORMAL-BOOK-QTY, V-SIM-QTY | stale | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/itch_ouch.md#14-observation-and-counters) |
| B110-S-BANDREF | SHALL | With the software reference selected, the band is measured from the price software wrote and the book's bid is not consulted; a reference never loaded, or older than the age limit in core clocks, refuses every candidate as rej_band (brief 188). | ubiquitous | not stated | T | V-SIM-BANDREF | stale | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/itch_ouch.md#13-configuration-static) |
| B110-F-HOLDOFF | SHALL | With a hold-off of N clocks, the next candidate of the same instrument inside N clocks is refused and counted as rej_busy, one after it is accepted, another instrument is unaffected, and speculation is not started during a hold-off (brief 188). | state (condition last) | not stated | T | V-SIM-BANDREF | stale | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/itch_ouch.md#13-configuration-static) |
| B110-F-NOTIONAL | SHALL | With NOTIONAL_MODE 1 an order whose price times quantity passes the limit is refused as rej_size; with mode 2 a table filled by software from the limit gives verdicts equal to the model's, never admits an order the multiply would refuse, and both add no clock between the book update and the first order word (brief 188). | ubiquitous | not stated | T | V-SIM-NOTIONAL | stale | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/itch_ouch.md#13-configuration-static) |
| B110-S-LIMITS-ATOMIC | SHALL | The risk limits are staged; a write fills a holding register and the live set changes only on COMMIT, in one clock, so the core never runs on a mix of old and new limits (brief 188, whole core in xsim). | ubiquitous | not stated | T | V-XSIM-LIMITS | stale | written in verif/testplan.yaml (designs/b96_kr260_10g/rm_gp_itch/docs/itch_integration.md#5-registers-and-what-a-user-could-guess-wrong) |
| B110-F-PARSE-INPLACE | SHALL | With PARSE_INPLACE 1 the decoder, built from eight copies with the start byte fixed, gives the events, counters and latency of the shifting decoder; each of the nine decoded types, a skipped type, a wrong length, a bad side and a zero share count are exercised in each of the eight byte lanes a message can start in (brief 191). | ubiquitous | not stated | T | V-SIM-PARSE-INPLACE | partially_verified | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/itch_ouch.md#4-parameters) |
| B110-F-REJECT-BITS | SHALL | The checks are evaluated side by side; vd_rej shows every failing check (all of them, not only the first), and the verdict record vd_v comes the same number of clocks after the last byte of the candidate for an accept, each single reject and several rejects, with and without speculation (brief 191). | ubiquitous | not stated | T | V-SIM-REJECT-BITS | partially_verified | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/itch_ouch.md#15-per-check-reject-bits-brief-191) |
| B110-F-FEED-ARB | SHALL | With DUAL_FEED 1 and both feeds complete the parser sees each packet once; a packet lost on one feed is filled from the other (when its header is in before the next packet's); a packet lost on both is a real gap; heartbeats, another session, runts, overlap and bad frames are handled as the datasheet states; the arbiter adds a fixed 4 clocks (brief 191). | ubiquitous | not stated | T | V-SIM-FEED-ARB | partially_verified | written in verif/testplan.yaml (designs/b110_itch_ouch/docs/feed_arb.md) |
<!-- /filled:requirements -->

## Rationale

<!-- filled:rationale -->
| ID | Why it is a requirement |
|---|---|
| B110-F-ORDER-BYTES | An order is the one thing the design sends to an exchange, so any wrong byte in the Ethernet, IPv4, TCP, SoupBinTCP or OUCH fields makes the order invalid or sends the wrong instruction. A frame with a bad frame check sequence is deliberately corrupted so that the receiving MAC drops it, which is why it must never count as an order. |
| B110-F-MOLD | The market-data feed arrives in MoldUDP64 packets, and a lost, repeated or overlapping packet changes what the book sees. Counting each case exactly as the reference does keeps the path's view of the feed checkable and stops a gap or a foreign session from being taken as clean data. |
| B110-F-BOOK | The order book is built from the ITCH messages, so a miscounted skipped, missing or overflowing message leaves the book wrong without any visible sign. The inexact flags and the candidate count must match the reference so that a decision is never made on a book that the design itself knows is incomplete. |
| B110-F-RISK | The pre-trade checks are what stop an order from leaving when the design is not armed, the kill switch is set, the book is inexact or a limit would be broken. Refusing on the first failing check, counting it once, and moving the position and order number only for an accepted candidate keeps the limits and the audit counters truthful. |
| B110-F-UDP | Only frames that are well-formed UDP for the configured group and port should reach the Mold parser. Dropping on the first failing header check, and counting each drop, stops stray or malformed traffic from being parsed as market data and shows why a frame was refused. |
| B110-S-STRICT | Speculative or cut-through start lets an order leave before the frame that carried its trigger has passed its frame check, so a bad frame could cause a real order. STRICT closes that window by poisoning such orders, at the price that orders whose trigger is far from the packet end are also poisoned; the integration page leaves the choice of mode to the owner. |
| B110-F-SEQ-POISON | A poisoned frame is dropped by the receiver's MAC, so the TCP stack never sees it. If it still used up a sequence number, the next real order would carry a number the peer never expected and the connection would see a gap. |
| B110-V-COVERAGE | A passing regression only shows what the stimulus reached. A coverage plan that names the message types, Mold events, header drops, book edge cases, risk refusals, bad-FCS crosses, alignments and backpressure makes the unexercised cases visible instead of assumed. |
| B110-V-MUTATION | A bench can pass while checking little. Seeding blind one-line faults into the RTL and requiring most of them to be caught tests the bench itself, and counting undecided mutants as survivors keeps the score from being flattered. |
| B110-S-QTY | A quantity or price that wraps past 2^32 - 1 reads as a small number and passes the checks it should fail; the design's notes say that level sizes and order prices used to wrap this way. Saturating, marking the instrument inexact, and refusing zero-size entries means an overflow shows up as a refusal and not as a wrong book. |
| B110-S-BANDREF | The notes say that a strategy that mis-reads its own feed also mis-sets its own limit when the band reference is its own best bid, which makes that the weaker choice. A reference written by software from another source is independent of the feed, and refusing a stale one stops an old price from being trusted. |
| B110-F-HOLDOFF | After an order is accepted for an instrument, a burst of further candidates for it could send repeated orders in quick succession. A short per-instrument refusal window limits that without affecting other instruments, and no speculation during it avoids starting an order that would be refused. |
| B110-F-NOTIONAL | A limit on price times quantity guards against a single order that is too large in value even when its price and its size each pass. The table form must never be weaker than the multiply and must add no clock, otherwise the cheaper variant would either admit orders it should refuse or slow the path. |
| B110-S-LIMITS-ATOMIC | The integration page says the limits are staged and applied on COMMIT so that the core never sees half of a write. Without it, a write sequence that stops early, or a core clock that samples mid-update, could run the core on a mixed set of old and new limits. |
| B110-F-PARSE-INPLACE | Parsing a message where it lies avoids the clocks spent shifting it to byte 0, but it is a different structure from the shifting decoder. Requiring the same events, counters and latency in every start lane shows the faster form changes nothing but timing. |
| B110-F-REJECT-BITS | Showing every failing check, not only the first, tells an operator why a candidate was refused. Equal clocks for accept and reject keep the decision time independent of the outcome, so the verdict time reveals nothing and the latency figure holds for every case. |
| B110-F-FEED-ARB | The feed arbiter's page says exchanges send every MoldUDP64 packet on two multicast feeds, A and B. Taking the first copy and filling a gap from the other feed gives the parser one clean sequence, so a packet lost on one feed is not seen as a real gap. |
<!-- /filled:rationale -->

## Defaults and confirmations

<!-- filled:defaults -->
No resolved questions are recorded.
<!-- /filled:defaults -->

## Interface contract

<!-- filled:interface -->
No interface is recorded in the specification.
<!-- /filled:interface -->

## Change record

<!-- filled:changes -->
No change after a spec return is recorded.
<!-- /filled:changes -->

## Assumptions and open questions

<!-- prose:assumptions -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:assumptions -->

## Records

<!-- filled:records -->
| File | SHA-256 | What it is |
|---|---|---|
| verif/testplan.yaml | 65bfff7784e60136 | the test plan |
| verified.json | 1473c71d180c2503 | the evidence roll-up |
<!-- /filled:records -->
