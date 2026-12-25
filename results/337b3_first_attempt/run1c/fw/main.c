#include "fda_soc.h"

typedef unsigned int u32;
typedef unsigned char u8;

#define REG(a) (*(volatile u32 *)(a))

#define LED_DATA   REG(FDA_GPIO_OUT_BASE + 0x0)
#define LED2_DATA  REG(FDA_GPIO_OUT_BASE + 0x8)
#define HB_IN      REG(FDA_GPIO_IN_BASE + 0x0)

#define UART_RX    REG(FDA_UART_BASE + 0x0)
#define UART_TX    REG(FDA_UART_BASE + 0x4)
#define UART_STAT  REG(FDA_UART_BASE + 0x8)
#define UART_CTRL  REG(FDA_UART_BASE + 0xC)

#define INTC_ISR   REG(FDA_INTC_BASE + 0x0)
#define INTC_IER   REG(FDA_INTC_BASE + 0x8)
#define INTC_IAR   REG(FDA_INTC_BASE + 0xC)
#define INTC_MER   REG(FDA_INTC_BASE + 0x1C)

#define TCSR0      REG(FDA_TIMER_BASE + 0x0)
#define TLR0       REG(FDA_TIMER_BASE + 0x4)

#define RXBUF 128
#define MAXLINE 64

static volatile u32 ms_count;
static volatile u32 hb_count;
static u32 hb_n;
static u32 led2_state;

static volatile u8 rxbuf[RXBUF];
static volatile u32 rx_head, rx_tail;

static u32 led_shadow;
static int selftest_ok;

void irq_handler(void) __attribute__((interrupt("machine"), aligned(4)));
void irq_handler(void)
{
    u32 isr = INTC_ISR;
    if (isr & (1u << FDA_IRQ_TIMER)) {
        TCSR0 = TCSR0 | 0x100u;           /* clear T0INT */
        INTC_IAR = (1u << FDA_IRQ_TIMER);
        ms_count++;
        if (++hb_count >= hb_n) {
            hb_count = 0;
            led2_state ^= 1u;
            LED2_DATA = led2_state;
        }
    }
    if (isr & (1u << FDA_IRQ_UART)) {
        while (UART_STAT & 1u) {
            u8 c = (u8)UART_RX;
            u32 nh = (rx_head + 1) % RXBUF;
            if (nh != rx_tail) {
                rxbuf[rx_head] = c;
                rx_head = nh;
            }
        }
        INTC_IAR = (1u << FDA_IRQ_UART);
    }
}

static void putc_(char c)
{
    while (UART_STAT & 8u) { }
    UART_TX = (u32)(u8)c;
}

static void puts_(const char *s)
{
    while (*s) putc_(*s++);
}

static void reply_end(void)
{
    putc_('\r');
    putc_('\n');
}

static void reply(const char *s)
{
    puts_(s);
    reply_end();
}

static void put_dec(u32 v)
{
    char b[11];
    int n = 0;
    do {
        b[n++] = (char)('0' + v % 10u);
        v /= 10u;
    } while (v);
    while (n) putc_(b[--n]);
}

static int hexval(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static volatile u32 ram_test[16];

static int selftest(void)
{
    int ok = 1;
    u32 i;
    /* RAM pattern */
    for (i = 0; i < 16; i++) ram_test[i] = 0xA5A5A5A5u ^ (i * 0x01010101u);
    for (i = 0; i < 16; i++) if (ram_test[i] != (0xA5A5A5A5u ^ (i * 0x01010101u))) ok = 0;
    for (i = 0; i < 16; i++) ram_test[i] = 0x5A5A5A5Au ^ (i * 0x01010101u);
    for (i = 0; i < 16; i++) if (ram_test[i] != (0x5A5A5A5Au ^ (i * 0x01010101u))) ok = 0;
    /* register read-back */
    LED_DATA = 0xA5A5u;
    if ((LED_DATA & 0xFFFFu) != 0xA5A5u) ok = 0;
    LED_DATA = 0x5A5Au;
    if ((LED_DATA & 0xFFFFu) != 0x5A5Au) ok = 0;
    LED_DATA = 0;
    /* timer running */
    {
        u32 t0 = ms_count;
        u32 n = 200000;
        while (ms_count == t0 && n) n--;
        if (ms_count == t0) ok = 0;
    }
    return ok;
}

static char line[MAXLINE + 1];

static void do_line(const char *s, u32 len)
{
    char c = s[0];
    if (c == 'T') {
        if (len != 1) { reply("ERR CMD"); return; }
        puts_("T=");
        put_dec(ms_count);
        reply_end();
    } else if (c == 'S') {
        if (len != 1) { reply("ERR CMD"); return; }
        reply(selftest_ok ? "S=PASS" : "S=FAIL");
    } else if (c == 'L') {
        if (len == 1) {
            static const char hx[] = "0123456789ABCDEF";
            int i;
            puts_("L=");
            for (i = 12; i >= 0; i -= 4) putc_(hx[(led_shadow >> i) & 0xFu]);
            reply_end();
            return;
        }
        if (s[1] != ' ') { reply("ERR CMD"); return; }
        {
            u32 n = len - 2, v = 0, i;
            if (n < 1 || n > 4) { reply("ERR ARG"); return; }
            for (i = 0; i < n; i++) {
                int h = hexval(s[2 + i]);
                if (h < 0) { reply("ERR ARG"); return; }
                v = (v << 4) | (u32)h;
            }
            led_shadow = v;
            LED_DATA = v;
            reply("OK");
        }
    } else if (c == 'E') {
        u32 i;
        if (len == 1 || (len == 2 && s[1] == ' ')) { reply("ERR ARG"); return; }
        if (s[1] != ' ') { reply("ERR CMD"); return; }
        puts_("E=");
        for (i = 2; i < len; i++) putc_(s[i]);
        reply_end();
    } else {
        reply("ERR CMD");
    }
}

int main(void)
{
    u32 len = 0;
    int over = 0;

    ms_count = 0;
    hb_count = 0;
    led2_state = 0;
    led_shadow = 0;
    rx_head = rx_tail = 0;
    LED_DATA = 0;
    LED2_DATA = 0;
    hb_n = HB_IN & 0xFFFFu;
    if (hb_n == 0) hb_n = 1;

    UART_CTRL = 0x3u;     /* reset FIFOs */
    UART_CTRL = 0x10u;    /* enable interrupt */

    /* timer: down-count, auto reload, period = TLR + 2 cycles */
    TLR0 = (FDA_SOC_CLOCK_HZ / 1000u) - 2u;
    TCSR0 = 0x20u | 0x2u | 0x10u;                 /* load */
    INTC_IAR = 0x3u;
    INTC_IER = (1u << FDA_IRQ_TIMER) | (1u << FDA_IRQ_UART);
    INTC_MER = 0x3u;

    {
        void (*h)(void) = irq_handler;
        __asm__ volatile("csrw mtvec, %0" :: "r"(h));
    }
    __asm__ volatile("csrs mie, %0" :: "r"(1u << 11));
    TCSR0 = 0x40u | 0x80u | 0x10u | 0x2u | 0x100u; /* enable */
    __asm__ volatile("csrs mstatus, %0" :: "r"(8u));

    selftest_ok = selftest();
    reply(selftest_ok ? "MBVCON 1.0 SELFTEST PASS" : "MBVCON 1.0 SELFTEST FAIL");

    for (;;) {
        u8 c;
        if (rx_tail == rx_head) continue;
        c = rxbuf[rx_tail];
        rx_tail = (rx_tail + 1) % RXBUF;
        if (c == '\n') continue;
        if (c == '\r') {
            if (over) reply("ERR LEN");
            else if (len > 0) { line[len] = 0; do_line(line, len); }
            len = 0;
            over = 0;
            continue;
        }
        if (over) continue;
        if (len >= MAXLINE) { over = 1; continue; }
        line[len++] = (char)c;
    }
}
