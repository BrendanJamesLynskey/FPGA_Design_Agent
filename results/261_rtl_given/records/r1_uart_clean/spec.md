# UART receiver (uart_rx)

A receiver for a serial line carrying 8N1 frames: one start bit (low), eight data bits sent least significant bit first, one stop bit (high), no parity. The design is a block with no board pins; it is simulated on its own, with no test shell.

Top module: `uart_rx`, one clock domain (`clk`, rising edge, any frequency).

## Parameter

- `CLKS_PER_BIT` (integer, default 16, at least 4, even): clock cycles in one bit period.

## Ports

| Port | Direction | Width | Meaning |
|---|---|---|---|
| `clk` | in | 1 | clock |
| `rst` | in | 1 | synchronous reset, active high |
| `rx` | in | 1 | serial line, idles high; asynchronous to `clk` |
| `data` | out | 8 | the last good byte received |
| `valid` | out | 1 | one-clock pulse: a good byte was received and `data` holds it |
| `frame_err` | out | 1 | one-clock pulse: a frame ended with a low stop bit |

## Behaviour

1. `rx` is an asynchronous input and is synchronised to `clk` inside the block. Every timing statement below is measured from the clock edge at which the synchronised line is seen low, plus or minus two clocks for the synchroniser.
2. A frame begins when `rx` falls from high to low while the receiver is idle.
3. At the centre of the start bit (`CLKS_PER_BIT / 2` clocks after the falling edge, give or take two clocks) the receiver checks the line again. If it is high, the falling edge was a glitch: the frame is abandoned, nothing is output, and the receiver returns to idle ready for the next falling edge.
4. Each data bit is sampled at its centre: `CLKS_PER_BIT` clocks after the previous sample (give or take two clocks in total over the frame). Bit 0 is received first.
5. The stop bit is sampled at its centre. If it is high, `valid` pulses for exactly one clock and `data` takes the received byte. If it is low, `frame_err` pulses for exactly one clock, `valid` does not pulse and `data` keeps its previous value.
6. `valid` or `frame_err` pulses during the stop bit, no earlier than the centre of the stop bit minus one clock and no later than the end of the stop bit. A frame produces one pulse of one kind or none (case 3), never both.
7. After the centre of the stop bit the receiver is idle again. A start bit that follows the stop bit with no idle time between frames (back-to-back frames) is received correctly, as is one that follows after any idle time.
8. `data` is `8'h00` after reset, and stays unchanged until a good frame is received. `valid` and `frame_err` are low during and after reset until a frame ends.
9. `rst` high for at least one clock returns the receiver to idle from any state, abandoning a frame in progress.
