# A small soft-processor console for the Nexys A7-100T (natural-language spec)

*Written as a customer would write it.*

I want a small processor system inside the FPGA on my Nexys A7-100T: a MicroBlaze V running a bare-metal program from block RAM,
a text console on the USB serial port, a millisecond timer that interrupts the processor, and the LEDs. Everything is built from
source (no hand work in a GUI), and the program is in block RAM when the bitstream loads.

## Pins and top level

Top module `mbv_console_top`, with exactly these ports (the board's usual names):

| Port | Direction | Use |
|---|---|---|
| `CLK100MHZ` | in | the 100 MHz board clock |
| `CPU_RESETN` | in | the reset button, active low, asynchronous |
| `UART_TXD_IN` | in | serial data from the PC |
| `UART_RXD_OUT` | out | serial data to the PC |
| `LED[15:0]` | out | the sixteen LEDs |
| `LED16_G` | out | the heartbeat (the green of the first RGB LED) |

Please do not use SW0 or any other switch (SW0 is broken on my board).

The top module has one parameter, `HEARTBEAT_MS`: the heartbeat output changes state every `HEARTBEAT_MS` milliseconds. Its
default should give a slow, visible blink. My tests set it to a small number.

## Serial port

115200 baud, 8 data bits, no parity, 1 stop bit, no flow control. The port idles high, also while the reset button is held.

## Lines

- I end a command line with CR (0x0D). LF (0x0A) is ignored wherever it arrives.
- Every reply is one line ending CR LF.
- A line may be at most 64 characters, not counting the CR.
- A reply starts within 10 ms of the CR when nothing else is waiting.
- I may send the next commands without waiting for a reply. Characters that arrive while the design is busy or replying are
  kept and handled in order; nothing is lost while no more than 128 characters are waiting.

## After reset

The program runs a self-test (a RAM pattern, the timer is running, a register reads back what was written) and then sends one
line:

    MBVCON 1.0 SELFTEST PASS

or `MBVCON 1.0 SELFTEST FAIL`. It arrives within 10 ms of the release of reset. Nothing else is sent until I send a command.

The reset button may be pressed at any time, including in the middle of a command or a reply. A half-typed line is forgotten,
the uptime starts again from zero and the design behaves as after power-up.

## Commands

The command letter is upper case.

| I send | Reply | Meaning |
|---|---|---|
| `T` | `T=<ms>` | whole milliseconds since reset was released, decimal, no leading zeros |
| `L <hex>` | `OK` | set the sixteen LEDs to the hexadecimal value |
| `L` | `L=<hhhh>` | read the LEDs: four upper-case hex digits |
| `E <text>` | `E=<text>` | echo the text (everything after the one space) |
| `S` | `S=PASS` or `S=FAIL` | report the self-test |

Errors, each one line, after which the console carries on:

| Reply | When |
|---|---|
| `ERR CMD` | the line is not a command I listed |
| `ERR ARG` | a command with a bad argument |
| `ERR LEN` | the line was longer than 64 characters (one reply for the whole line, however long) |

## Time

- The uptime follows the board clock: a reading is within 2 ms of the true time since reset was released.
- The millisecond is counted from the board clock exactly (100,000 clocks), with no error that builds up. With the console idle and
  `HEARTBEAT_MS` = 1, twelve heartbeat intervals add up to 12 ms within 0.15 microseconds, and no single interval is off by more
  than 2.
- The heartbeat is driven by the timer interrupt: a console that is busy with a command does not stop it, and moves no
  change by more than 5 microseconds.
