"""Reference model of the serial console, written from spec.yaml: a UART receiver at 115200 baud, the command set and the
heartbeat counter. Scripted-run content (brief 337B3): written by the executor, not by a model."""

CLKS_PER_BIT = 868
BANNER = b"MBVCON 1.0 SELFTEST PASS\r\n"
HEX = "0123456789abcdefABCDEF"


class Model:
    def __init__(self, HEARTBEAT_CYCLES=50_000_000):
        self.period = int(HEARTBEAT_CYCLES)
        self.reset()

    def reset(self):
        self.clock, self.led, self.hb = 0, 0, 0
        self.line, self.too_long, self.sent = bytearray(), False, bytearray(BANNER)
        self.rx_wait, self.rx_bits = 0, []

    def step(self, inputs=None):
        rxd = (inputs or {}).get("UART_TXD_IN", 1)
        self.clock += 1
        if self.clock % self.period == 0:
            self.hb ^= 1
        if self.rx_wait == 0 and not self.rx_bits and not rxd:
            self.rx_wait, self.rx_bits = CLKS_PER_BIT + CLKS_PER_BIT // 2, [0]
        elif self.rx_bits:
            self.rx_wait -= 1
            if self.rx_wait == 0:
                if len(self.rx_bits) <= 8:
                    self.rx_bits.append(rxd)
                    self.rx_wait = CLKS_PER_BIT
                else:
                    self._byte(sum(b << i for i, b in enumerate(self.rx_bits[1:9])))
                    self.rx_bits = []
        return {"LED": self.led, "LED16_G": self.hb, "UART_RXD_OUT": 1}

    def _byte(self, c):
        if c == 0x0A:
            return
        if c != 0x0D:
            if len(self.line) < 64:
                self.line.append(c)
            else:
                self.too_long = True
            return
        line, long_, self.line, self.too_long = self.line.decode("latin-1"), self.too_long, bytearray(), False
        reply = "ERR LEN" if long_ else (self._command(line) if line else None)
        if reply is not None:
            self.sent += reply.encode("latin-1") + b"\r\n"

    def _command(self, s):
        if s == "T":
            return "T=%d" % (self.clock // 100_000)
        if s == "S":
            return "S=PASS"
        if s == "L":
            return "L=%04X" % self.led
        if s.startswith("L "):
            arg = s[2:]
            if 1 <= len(arg) <= 4 and all(c in HEX for c in arg):
                self.led = int(arg, 16)
                return "OK"
            return "ERR ARG"
        if s == "E" or s == "E ":
            return "ERR ARG"
        if s.startswith("E "):
            return "E=" + s[2:]
        return "ERR CMD"
