# A design of several blocks, built from a request in one live run

A customer's request went to the agent once. It split the design into four blocks, fixed the signals between them first, wrote a test for each block, and built a whole that passes
every test the customer kept back (14 of 14, simulation only). **The flow itself did not sign the design off**: one of its own checks asked for a port the customer had ruled out, the agent
rightly refused to add it, and the run ended at its limit of five rounds.

This is one run of one design. It shows that the method works from end to end here and where it broke. It does not show that splitting the work gives better designs, or how often a run succeeds.

![One run, step by step](run_2.svg)

## Known gaps and limits

- Simulation only. No chip tools, no timing result, no board. Requirements about timing and pins were checked in the constraint file, not on a built design.
- The block tests found no fault in the design; the only thing they stopped was a block's own test. So this run says nothing about how good they are at finding faults.
- The Designer had already run the tests of the whole, and they passed, before any block test ran. It could also read the block tests before it wrote the blocks.
- All blocks were written in one call, by one Designer. Blocks were tested one after another. The interface monitors check neither data values nor order.
- The customer was a scripted stand-in with a fixed page of answers. No person reviewed the agreement or the code.
- Two live runs were made. The first ended at the interface agreement because of another fault of the flow; it is below.

## The request

A feeder between a computer and a knitting machine ([the request](example/spec.md)): orders arrive on a serial line, stitches go out one at a time to a machine that may stop for minutes, each order
gets a reply with the row count that belongs to it. The [customer's answers](example/hidden/spec.yaml) were fixed before the run; the agent could ask but not read them.

## The agreement between blocks

| Interface | From, to | Kind | Signals | Who may make the other wait |
|---|---|---|---|---|
| `serial_in` | external to order_receiver | level | `rx` | nobody |
| `received_orders` | order_receiver to order_queue | strobe | `rcv_valid`, `rcv_kind[2:0]`, `rcv_count[7:0]`, `rcv_status[1:0]` | nobody |
| `computer_wait` | order_queue to external | level | `wait_out` | nobody |
| `queued_orders` | order_queue to stitch_driver | valid_ready | `ord_valid`, `ord_ready`, `ord_kind[2:0]`, `ord_count[7:0]`, `ord_status[1:0]` | the receiving block, without a limit |
| `machine` | stitch_driver to external | level | `stitch_req`, `stitch_kind[2:0]`, `row_end`, `stitch_ack` | nobody |
| `replies` | stitch_driver to reply_sender | valid_ready | `rep_valid`, `rep_ready`, `rep_status[1:0]`, `rep_rows[7:0]` | the receiving block, without a limit |
| `reply_sent` | reply_sender to order_queue | pulse | `reply_done` | nobody |
| `serial_out` | reply_sender to external | level | `tx` | nobody |

The agreement also fixes the reset value of each signal. A program checked it and accepted it the first time, in both runs.

<details><summary>Which block answers for which requirement (57)</summary>

| Requirement | Held by | Text |
|---|---|---|
| REQ-01 | stitch_driver | A valid order with count N gives exactly N stitches. |
| REQ-02 | the whole | Stitches of accepted orders are offered in the order in which the orders were received, with no order lost or repeated, for any stitch_ack delay. |
| REQ-03 | the whole | All flip-flops of the design are clocked by clk with timing met at a 10 ns period. |
| REQ-04 | the whole | The top module knit_feeder has exactly the ports clk, rst_n, rx, tx, wait_out, stitch_req, stitch_kind[2:0], row_end, stitch_ack. |
| REQ-05 | the whole | The design below knit_feeder is split into three or four modules that each have their own simulation test. |
| REQ-06 | order_receiver | rx is decoded as 1,000,000 baud bytes of one low start bit, eight data bits lowest first, one high stop bit, no parity. |
| REQ-07 | reply_sender | tx sends bytes of one low start bit, eight data bits lowest first, one high stop bit, no parity, with 100 clk cycles per bit. |
| REQ-08 | reply_sender | tx is high whenever no reply is being sent. |
| REQ-09 | order_receiver | Orders are received without a byte error when the computer's bit time is anywhere from 1 % shorter to 1 % longer than 1 us. |
| REQ-10 | order_receiver | Orders whose start bits follow the previous stop bit with no gap are all received. |
| REQ-11 | order_receiver | An order is the four bytes 0x3C, kind, count, check, where a correct check equals kind XOR count. |
| REQ-12 | order_receiver | An order with a wrong check byte is refused with status 2, even when its kind or count is also out of range. |
| REQ-13 | order_receiver | An order with a correct check byte is refused with status 1 when its kind is above 7 or its count is 0 or above 200. |
| REQ-14 | stitch_driver | A refused order gives no stitch. |
| REQ-15 | order_receiver | A byte other than 0x3C received while waiting for an order has no effect on the stitches or replies. |
| REQ-16 | order_receiver | The three bytes after 0x3C are taken as kind, count, check for every value, including 0x3C. |
| REQ-17 | the whole | No order is lost when the computer, after wait_out rises, finishes its current byte, sends one more byte, then stops until wait_out is low. |
| REQ-18 | the whole | An order interrupted by wait_out after any of its bytes is completed correctly when its remaining bytes arrive after wait_out falls. |
| REQ-19 | order_queue | Once every completely received order is finished, wait_out is low no later than the end of the last pending reply, even when part of a further order has been received. |
| REQ-20 | stitch_driver | stitch_ack passes through two flip-flops clocked by clk before any other logic uses it. |
| REQ-21 | stitch_driver | stitch_kind carries the kind of the offered stitch from the same clk edge at which stitch_req rises, or earlier. |
| REQ-22 | stitch_driver | Outside reset, stitch_req once high stays high until stitch_ack is high, with no time limit. |
| REQ-23 | stitch_driver | stitch_req goes low within 10 clk cycles after stitch_ack goes high. |
| REQ-24 | stitch_driver | stitch_req rises only when the synchronised stitch_ack is low. |
| REQ-25 | stitch_driver | Outside reset, stitch_kind and row_end do not change while stitch_req is high. |
| REQ-26 | stitch_driver | Each stitch of an order is offered by exactly one stitch_req high period. |
| REQ-27 | stitch_driver | row_end is high with every 24th stitch counted since reset across order boundaries. |
| REQ-28 | stitch_driver | row_end is low with every stitch whose number since reset is not a multiple of 24. |
| REQ-29 | stitch_driver | Within an order, stitch_req rises at most 100 clk cycles after its previous rise when stitch_ack follows each edge of stitch_req within 10 clk cycles. |
| REQ-30 | the whole | Every received order gets exactly one reply. |
| REQ-31 | the whole | Replies are sent in the order in which the orders were received, refused orders included. |
| REQ-32 | reply_sender | A reply is the four bytes 0x3E, status, row count, check, where check equals status XOR row count. |
| REQ-33 | stitch_driver | The reply of an order whose stitches were all taken has status 0. |
| REQ-34 | stitch_driver | The row count in a reply is the number of rows complete since reset when that order was finished, modulo 256. |
| REQ-35 | the whole | Stitches of later orders taken before a reply goes out do not change the row count in that reply. |
| REQ-36 | the whole | The start bit of the reply to an accepted order begins only after stitch_ack has gone high for the order's last stitch. |
| REQ-37 | the whole | With no other order or reply pending and stitch_ack low, stitch_req rises at most 500 clk cycles after the end of the stop bit of a valid order's last byte. |
| REQ-38 | the whole | After reset no stitch or reply is given for an order received wholly or partly before the reset. |
| REQ-39 | stitch_driver | After reset the next stitch is number 1 of a row with the row count at 0. |
| REQ-40 | the whole | While rst_n is low, stitch_req is low from the 4th rising clk edge after rst_n went low. |
| REQ-41 | the whole | While rst_n is low, tx is high from the 4th rising clk edge after rst_n went low. |
| REQ-42 | stitch_driver | Every stitch of a valid order is offered with stitch_kind equal to the kind byte of that order. |
| REQ-43 | stitch_driver | row_end carries the value for the offered stitch from the same clk edge at which stitch_req rises, or earlier. |
| REQ-44 | the whole | rst_n passes through a synchroniser of two flip-flops clocked by clk before any other logic uses it. |
| REQ-45 | the whole | No flip-flop of the design uses an asynchronous set or clear. |
| REQ-46 | the whole | rx is on pin C4. |
| REQ-47 | the whole | tx is on pin D4. |
| REQ-48 | the whole | wait_out is on pin D14, which is Pmod JB pin 1. |
| REQ-49 | the whole | stitch_req is on pin C17, which is Pmod JA pin 1. |
| REQ-50 | the whole | stitch_kind bits 0, 1, 2 are on pins D18, E18, G17 in that order, which are Pmod JA pins 2, 3, 4. |
| REQ-51 | the whole | row_end is on pin D17, which is Pmod JA pin 7. |
| REQ-52 | the whole | stitch_ack is on pin E17, which is Pmod JA pin 8. |
| REQ-53 | the whole | The pins of stitch_req, stitch_kind, row_end, stitch_ack use the 3.3 V I/O standard LVCMOS33. |
| REQ-54 | the whole | When a computer that obeys wait_out sends more orders than the FPGA can hold while the machine is stopped, every order is carried out after the machine answers again. |
| REQ-55 | stitch_driver | The reply for a refused order carries the row count reached by the orders received before it. |
| REQ-56 | stitch_driver | A refused order does not change the row count. |
| REQ-57 | stitch_driver | A refused order does not change the place in the row. |

</details>

## What failed, who got it, what changed

| Round | Failure | Sent to, and why | What changed |
|---|---|---|---|
| 1 | The test of `order_receiver` had a wait without a limit; it was refused before it ran | Block test author: the fault is in the test | The wait got a limit |
| 1 to 5 | "Port `UART_CTS` is missing". The customer had said "pin D14, **not** `UART_CTS`" | Designer: a missing port is the design's | Nothing. The Designer said each time that the request allows only its nine ports |
| 2 | The repaired test was refused again. The checker took the exit of an inner, limited loop for the exit of an endless monitor | Block test author | The monitor got a limit it did not need |
| 3 to 5 | No other failure: four blocks and the whole pass, no interface rule broken | | |

The files of the design did not change after round 1. After the run, the mended check finds nothing on the same files.

## Faults of the flow, all mended with tests

| Found in | Fault | Mend |
|---|---|---|
| Live run 1 | Port names the customer fixed were refused because the board file does not know them; eight of nine, four times over | A name the request itself fixes is accepted |
| Rehearsal with scripted replies | The interface monitors judged unknown values before the first reset had come through its synchroniser | They start with the first reset |
| Live run 2 | A port the customer ruled out was asked for | A name that every mention rules out is not asked for |
| Live run 2 | A limited loop inside an endless monitor was refused | Only the monitor's own exit counts |

The last two mends came after the run and have not been met by a live model.

## What it used

| Work | Calls | Tokens | Minutes of model time |
|---|---|---|---|
| Requirements | 2 | 318,830 | 5.2 |
| Architecture and interface agreement | 1 | 368,896 | 2.9 |
| Reference model | 1 | 46,429 | 1.1 |
| Block test of `order_receiver` | 3 | 91,957 | 2.7 |
| Block test of `order_queue` | 1 | 29,264 | 1.6 |
| Block test of `stitch_driver` | 1 | 132,074 | 3.7 |
| Block test of `reply_sender` | 1 | 26,528 | 1.3 |
| Tests of the whole | 1 | 993,526 | 14.3 |
| All four blocks and the top, written in one call | 1 | 577,845 | 14.1 |
| Designer answering the false finding | 4 | 631,155 | 1.3 |
| **In all** | 16 | 3,216,504 | 48.2 |

Run 2 took 79 minutes from start to end, most of it simulation. Tokens include text read again from the cache. The writing of one block cannot be told apart from the others: it was one call.
Run 1 used 1,538,935 tokens in 6 calls and made no design, so the hidden tests had nothing to run on.

## How the hidden tests were checked before the run

The reference passes 14 of 14, an empty design 0 of 14, and each of 12 planted faults, 5 of them between blocks, is caught ([proof](example/proof.json)).

| Planted fault | Where | Tests that still pass |
|---|---|---|
| check byte not tested | inside a block | 11 of 14 |
| count 200 refused | inside a block | 13 of 14 |
| reply check byte is or | inside a block | 11 of 14 |
| row of 25 | inside a block | 1 of 14 |
| place in row kept over reset | inside a block | 1 of 14 |
| start byte inside an order restarts it | inside a block | 12 of 14 |
| computer never told to wait | between blocks | 12 of 14 |
| row count read when the reply is sent | between blocks | 11 of 14 |
| done reports dropped when reporter is full | between blocks | 12 of 14 |
| done when last stitch is offered | between blocks | 13 of 14 |
| stitch taken while the needle is busy | between blocks | 0 of 14 |
| offered again before ack falls | inside a block | 13 of 14 |

The request, tests, score and stops were fixed and hashed before each run. The tests ran once on the result ([score](run_2_score.json)).

## Reproduce

From the root of the repository, with Python, Icarus and cocotb 2. No model is called.

    python results/455_several_blocks/example/faults.py out.json work/        # the proof: reference, empty design, planted faults
    cd results/455_several_blocks && python picture.py run_2.json run_2.svg run_2_score.json run_2_notes.json

The live runs used `python -m agent run spec.md --name knit_feeder --board nexys_a7_100t --no-shell --review off --requirements loose --verif-level V2 --harness claude_code
--cc-model claude-opus-5-6 --hier on --sim-only --stop-after 2 --max-tokens 8000000 --budget-scale 3.5 --docs off`, inside a sealed folder, with the customer's answers and the hidden tests kept outside what the agent can read.
A second live run would not give the same design.

## Files

- `run_1.json`, `run_2.json`: read from the runs' own files by [record.py](record.py). `run_2_notes.json` is the one part written by hand, the plain words in the picture.
- `run_2.svg`: the picture, drawn by [picture.py](picture.py).
- `example/`: request, answers, hidden tests, reference and faults.
- How the method works: [docs/hier_method.md](../../docs/hier_method.md).
