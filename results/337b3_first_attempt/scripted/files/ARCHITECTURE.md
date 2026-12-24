# Serial console on the supplied soft processor

## Block diagram

```
UART_TXD_IN --> [ fda_mbv_soc: MicroBlaze V + BRAM + UART + timer + GPIO ] --> UART_RXD_OUT, LED[15:0], LED16_G
                          ^
                          +-- gpio_i = HEARTBEAT_MS (registered constant)
```

## Clock plan

One clock, CLK100MHZ at 100 MHz. CPU_RESETN is synchronised inside the supplied system.

## Pins

CLK100MHZ, CPU_RESETN, UART_TXD_IN, UART_RXD_OUT, LED[15:0], LED16_G (Nexys A7 master XDC names).

## Firmware

A C program (fw/) answers the commands, counts milliseconds from the timer interrupt and toggles the heartbeat.
