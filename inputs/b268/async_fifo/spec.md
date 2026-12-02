# Two-clock FIFO (async_fifo)

A first-in first-out buffer whose write side and read side run on two unrelated clocks. The design is a block with no board pins; it is simulated on its own, with no test shell.

Top module: `async_fifo`, two clock domains: the write clock `wr_clk` and the read clock `rd_clk` (both rising edge, unrelated frequencies and phases).

## Parameters

- `WIDTH` (default 8): data width in bits.
- `DEPTH` (default 8): number of entries; a power of two, at least 4.

## Ports

| Port | Direction | Width | Meaning |
|---|---|---|---|
| `wr_clk` | in | 1 | write clock |
| `wr_rst` | in | 1 | synchronous reset of the write side, active high, asserted and released in the `wr_clk` domain |
| `wr_en` | in | 1 | write request (`wr_clk` domain) |
| `wr_data` | in | `WIDTH` | data to write |
| `full` | out | 1 | `wr_clk` domain: no free entry as far as the write side knows (pessimistic: it may stay high for a few `wr_clk` cycles after a read frees an entry) |
| `rd_clk` | in | 1 | read clock |
| `rd_rst` | in | 1 | synchronous reset of the read side, active high, asserted and released in the `rd_clk` domain |
| `rd_en` | in | 1 | read request (pop, `rd_clk` domain) |
| `rd_data` | out | `WIDTH` | the oldest entry (the head) |
| `empty` | out | 1 | `rd_clk` domain: no entry available as far as the read side knows (pessimistic: it may stay high for a few `rd_clk` cycles after a write) |

## Behaviour

1. A write is accepted at a `wr_clk` edge when `wr_en` is high and `full` is low before the edge. A write when `full` is high is ignored: nothing is stored.
2. A read (pop) is accepted at a `rd_clk` edge when `rd_en` is high and `empty` is low before the edge. A read when `empty` is high is ignored.
3. Entries are read in the order they were written; no entry is lost or duplicated, whatever the clock ratio (tested from 1:5 to 5:1).
4. `rd_data` always shows the head entry (first-word-fall-through): while `empty` is low it is the oldest entry not yet read, with no `rd_clk` latency; while `empty` is high it has no defined value.
5. `full` and `empty` are never optimistic: `full` is never low when all `DEPTH` entries are occupied, and `empty` is never low when no entry is available. Both may lag the true state by a few cycles of their own clock, so the FIFO need not be able to hold `DEPTH` entries at full speed; it must hold exactly `DEPTH` entries when written until `full` and nothing is read.
6. After both resets (each at least two cycles of its own clock, released in any order): the FIFO holds no entry, `empty` is high and `full` is low within a few cycles of the later release. A reset of one side alone is not supported while the other side is running; the specification does not define its result.
7. A word is never read before it was written, and a write never overwrites an unread entry.
