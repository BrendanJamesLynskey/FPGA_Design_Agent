# Feeder for a knitting machine

I have a small knitting machine and a computer that knows the pattern. I want an FPGA between them, on a Nexys A7-100T. The computer sends
short orders such as "17 stitches of kind 3"; the FPGA gives the machine one stitch at a time and tells the computer when each order is done.
The needles are far slower than the computer, and now and then they stop for a long time while I change the yarn. **No order may be lost,
repeated or taken out of turn because of that.**

One clock (`clk`, 100 MHz). Please split the work into three or four blocks that can each be tested alone.

## The connections

The top module is called `knit_feeder` and has exactly these ports.

| Port | Direction | What it is |
|---|---|---|
| `clk` | in | the board's 100 MHz clock |
| `rst_n` | in | the board's reset button, low while pressed |
| `rx` | in | serial line from the computer |
| `tx` | out | serial line to the computer |
| `wait_out` | out | high: the computer must stop sending for now |
| `stitch_req` | out | a stitch is offered to the machine |
| `stitch_kind[2:0]` | out | which kind of stitch |
| `row_end` | out | this stitch is the last one of a row |
| `stitch_ack` | in | the machine has taken the stitch |

Both serial lines run at 1,000,000 baud: a start bit, eight data bits with the lowest first, one stop bit, no parity, high when idle. The
computer's clock can be up to 1 % off.

## Orders

An order is four bytes: `0x3C`, the kind, the count, and a check byte that is the kind XOR the count.

- The kind is 0 to 7 and the count is 1 to 200. Give the machine that many stitches of that kind.
- The check byte is judged first. If it is wrong, refuse the order. If it is right but the kind or the count is out of range, refuse it too. A refused
  order gives no stitch.
- While waiting for an order, ignore any byte that is not `0x3C`. The three bytes after `0x3C` always belong to the order, whatever they are.
- Orders may follow each other without a gap.

## Asking the computer to wait

When `wait_out` goes high the computer finishes the byte it is sending, may send one more byte, and then stops, even in the middle of an
order, until `wait_out` is low again. `wait_out` must not stay high once every order received has been finished.

## The machine

The machine has its own timing; `stitch_ack` is not tied to our clock.

1. The FPGA puts `stitch_kind` and `row_end` out and raises `stitch_req`.
2. The machine raises `stitch_ack` when it has taken the stitch. That can take less than a microsecond or many minutes.
3. The FPGA lowers `stitch_req`. The machine then lowers `stitch_ack`.
4. The next stitch may be offered only after `stitch_ack` is low.

`stitch_kind` and `row_end` do not change while `stitch_req` is high. Each stitch is offered once.

A row is 24 stitches. Rows run on from one order to the next: an order may end in the middle of a row, and the next one carries on there.
`row_end` is high with every 24th stitch since reset and low with all others.

When the machine answers at once, the stitches of an order come at least one every microsecond.

## Replies

Every order gets one reply, in the order the orders came. A reply is four bytes: `0x3E`, a status, a row count, and a check byte that is
the status XOR the row count.

- Status 0: done. Status 1: refused, kind or count out of range. Status 2: refused, wrong check byte.
- The row count is the number of rows that were complete when this order was finished, counted since reset, modulo 256. Stitches of later orders
  do not count, even if the machine has already taken some of them when the reply goes out.
- The reply for a finished order starts after the machine has taken the order's last stitch, not before.

## Other points

- With nothing else going on, the first stitch is offered within 5 microseconds of the end of the order.
- Reset forgets everything: orders that wait, the place in the row and the row count. During reset `stitch_req` is low and `tx` is high.
