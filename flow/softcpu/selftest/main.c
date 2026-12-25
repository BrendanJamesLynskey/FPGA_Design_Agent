/* The maintainers' known-good program (brief 337B2): run on a design's own hardware to ask whether the board wiring works without the
   design's program. It puts a pattern on the outputs, sends "ST", and answers each received byte with the same byte and a new pattern.
   Polling only: no interrupt, no timer. */
#include <stdint.h>
#include "fda_soc.h"

#define REG(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define GPIO_OUT   REG(FDA_GPIO_OUT_BASE + 0x0u)
#define UART_RX    REG(FDA_UART_BASE + 0x0u)
#define UART_TX    REG(FDA_UART_BASE + 0x4u)
#define UART_STAT  REG(FDA_UART_BASE + 0x8u)
#define UART_CTRL  REG(FDA_UART_BASE + 0xCu)

static void put(uint32_t c)
{
    while (UART_STAT & 0x08u) { }
    UART_TX = c;
}

int main(void)
{
    UART_CTRL = 0x03u;
    GPIO_OUT = 0xA5C3u;
#if FDA_GPIO2_OUT_BITS
    REG(FDA_GPIO_OUT_BASE + 0x8u) = 1u;
#endif
    put('S');
    put('T');
    for (;;) {
        if (UART_STAT & 0x01u) {
            uint32_t c = UART_RX & 0xFFu;
            GPIO_OUT = 0x1234u ^ c;
            put(c);
        }
    }
}
