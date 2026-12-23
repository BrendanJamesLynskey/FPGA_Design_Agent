/* The console firmware of the brief 337A reference design (pilots/337/mbv_console/spec.md). */
#include <stdint.h>

#include "fda_soc.h"                          /* generated from build.yaml soc: addresses, clock, interrupt numbers */

#define REG(a) (*(volatile uint32_t *)(a))
#define LED_DATA   REG(FDA_GPIO_OUT_BASE)
#define HB_DATA    REG(FDA_GPIO_OUT_BASE + 0x8u)   /* GPIO channel 2 */
#define CFG_HB_MS  REG(FDA_GPIO_IN_BASE)
#define UART_RX    REG(FDA_UART_BASE)
#define UART_TX    REG(FDA_UART_BASE + 0x4u)
#define UART_STAT  REG(FDA_UART_BASE + 0x8u)
#define UART_CTRL  REG(FDA_UART_BASE + 0xCu)
#define TMR_TCSR0  REG(FDA_TIMER_BASE)
#define TMR_TLR0   REG(FDA_TIMER_BASE + 0x4u)
#define TMR_TLR1   REG(FDA_TIMER_BASE + 0x14u)
#define INTC_ISR   REG(FDA_INTC_BASE)
#define INTC_IER   REG(FDA_INTC_BASE + 0x8u)
#define INTC_IAR   REG(FDA_INTC_BASE + 0xCu)
#define INTC_MER   REG(FDA_INTC_BASE + 0x1Cu)

#define CLKS_PER_MS (FDA_SOC_CLOCK_HZ / 1000u)
#define IRQ_TIMER (1u << FDA_IRQ_TIMER)
#define IRQ_UART  (1u << FDA_IRQ_UART)
#define LINE_MAX 64
#define RING 256u                             /* a power of two; more than the 128 characters spec.md asks for */

static volatile uint32_t ms;
static volatile uint32_t hb_count, hb_state;
static uint32_t hb_ms;
static volatile uint8_t ring[RING];
static volatile uint32_t ring_head, ring_tail;

static void __attribute__((interrupt("machine"), aligned(4))) trap(void)
{
  uint32_t pending = INTC_ISR;
  if (pending & IRQ_TIMER) {
    TMR_TCSR0 |= 1u << 8;                     /* clear the timer's interrupt flag (write 1) */
    INTC_IAR = IRQ_TIMER;
    ms++;
    if (++hb_count >= hb_ms) {
      hb_count = 0;
      hb_state ^= 1u;
      HB_DATA = hb_state;
    }
  }
  if (pending & IRQ_UART) {
    INTC_IAR = IRQ_UART;                      /* acknowledge first: a byte arriving after the drain raises a new edge */
    while (UART_STAT & 1u) {
      uint8_t c = (uint8_t)UART_RX;
      if (ring_head - ring_tail < RING) {
        ring[ring_head % RING] = c;
        ring_head++;
      }
    }
  }
}

static void put_char(char c)
{
  while (UART_STAT & 8u) { }                  /* transmit FIFO full */
  UART_TX = (uint8_t)c;
}

static void put_str(const char *s) { while (*s) put_char(*s++); }

static void put_line(const char *s) { put_str(s); put_str("\r\n"); }

static void put_dec(uint32_t v)
{
  char d[10];
  int n = 0;
  do { d[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
  while (n) put_char(d[--n]);
}

static void timer_start(void)
{
  TMR_TLR0 = CLKS_PER_MS - 2u;                /* auto reload, counting down: the period is TLR + 2 clocks */
  TMR_TCSR0 = 1u << 5;                        /* load */
  TMR_TCSR0 = (1u << 8) | (1u << 7) | (1u << 6) | (1u << 4) | (1u << 1);
}

/* --- self-test ----------------------------------------------------------------------------------------------------- */
static uint32_t scratch[256];

static int self_test(void)
{
  volatile uint32_t *m = scratch;
  static const uint32_t pat[] = {0x55555555u, 0xAAAAAAAAu, 0u};
  for (unsigned p = 0; p < 3; p++) {
    for (unsigned i = 0; i < 256; i++) m[i] = pat[p] ^ i;
    for (unsigned i = 0; i < 256; i++)
      if (m[i] != (pat[p] ^ i)) return 0;
  }
  TMR_TLR1 = 0x5AC33CA5u;                     /* a register that nothing else uses */
  if (TMR_TLR1 != 0x5AC33CA5u) return 0;
  uint32_t start = ms;
  for (uint32_t i = 0; i < 1000000u; i++)
    if (ms != start) return 1;                /* the timer runs and its interrupt arrives */
  return 0;
}

/* --- commands ------------------------------------------------------------------------------------------------------ */
static int hex_value(char c)
{
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

static void command(const char *s, int len, int passed)
{
  if (len == 1 && s[0] == 'T') {
    uint32_t now = ms;
    put_str("T=");
    put_dec(now);
    put_str("\r\n");
  } else if (len == 1 && s[0] == 'S') {
    put_line(passed ? "S=PASS" : "S=FAIL");
  } else if (len == 1 && s[0] == 'L') {
    uint32_t v = LED_DATA;
    put_str("L=");
    for (int i = 12; i >= 0; i -= 4) put_char("0123456789ABCDEF"[(v >> i) & 15u]);
    put_str("\r\n");
  } else if (len >= 2 && s[0] == 'L' && s[1] == ' ') {
    uint32_t v = 0;
    int ok = len >= 3 && len <= 6;
    for (int i = 2; ok && i < len; i++) {
      int h = hex_value(s[i]);
      if (h < 0) ok = 0;
      v = (v << 4) | (uint32_t)(h & 15);
    }
    if (ok) { LED_DATA = v; put_line("OK"); } else put_line("ERR ARG");
  } else if (len == 1 && s[0] == 'E') {
    put_line("ERR ARG");
  } else if (len >= 2 && s[0] == 'E' && s[1] == ' ') {
    if (len == 2) { put_line("ERR ARG"); return; }
    put_str("E=");
    for (int i = 2; i < len; i++) put_char(s[i]);
    put_str("\r\n");
  } else {
    put_line("ERR CMD");
  }
}

int main(void)
{
  static char line[LINE_MAX];
  int len = 0, too_long = 0;

  hb_ms = CFG_HB_MS & 0xFFFFu;
  if (hb_ms == 0) hb_ms = 500;
  UART_CTRL = 3u;                             /* empty both FIFOs */
  UART_CTRL = 1u << 4;                        /* interrupt on receive */
  INTC_IAR = ~0u;
  INTC_IER = IRQ_TIMER | IRQ_UART;
  INTC_MER = 3u;
  __asm__ volatile("csrw mtvec, %0" :: "r"(&trap));
  __asm__ volatile("csrs mie, %0" :: "r"(1u << 11));      /* machine external interrupt */
  timer_start();
  __asm__ volatile("csrsi mstatus, 8");

  int passed = self_test();
  put_line(passed ? "MBVCON 1.0 SELFTEST PASS" : "MBVCON 1.0 SELFTEST FAIL");

  for (;;) {
    if (ring_tail == ring_head) continue;
    char c = (char)ring[ring_tail % RING];
    ring_tail++;
    if (c == '\n') continue;
    if (c == '\r') {
      if (too_long) put_line("ERR LEN");
      else if (len) command(line, len, passed);
      len = 0;
      too_long = 0;
    } else if (len < LINE_MAX) {
      line[len++] = c;
    } else {
      too_long = 1;
    }
  }
}
