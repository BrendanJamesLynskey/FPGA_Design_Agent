class Model:
    def __init__(self, DESIGN_ID=546504705, CRC_POLY=79764919, CRC_INIT=4294967295,
                 CRC_XOR_OUT=4294967295, BYTES_PER_CLOCK=4, RST_HOLD_CYCLES=8,
                 HEARTBEAT_HALF_PERIOD_CYCLES=78125000):
        self.DESIGN_ID = DESIGN_ID
        self.CRC_POLY = CRC_POLY
        self.CRC_INIT = CRC_INIT
        self.CRC_XOR_OUT = CRC_XOR_OUT
        self.BYTES_PER_CLOCK = BYTES_PER_CLOCK
        self.RST_HOLD_CYCLES = RST_HOLD_CYCLES
        self.HALF = HEARTBEAT_HALF_PERIOD_CYCLES
        rp = 0
        for i in range(32):
            if (CRC_POLY >> i) & 1:
                rp |= 1 << (31 - i)
        self._rpoly = rp
        self.reset()

    def reset(self):
        self.crc = self.CRC_INIT          # raw state; read shows crc ^ XOR_OUT
        self.crc_read_zero = True         # reset value of CRC register reads 0
        self.scratch = 0
        self.tail = 0
        self.byte_count = 0
        self.busy = 0
        self.hb_cnt = 0
        self.hb = 0
        self.rdata = 0
        self.inp = {"h_we": 0, "h_re": 0, "h_addr": 0, "h_wdata": 0}

    def _push(self, word, n):
        c = self.crc
        for i in range(n):
            c ^= (word >> (8 * i)) & 0xFF
            for _ in range(8):
                c = (c >> 1) ^ self._rpoly if c & 1 else c >> 1
        self.crc = c & 0xFFFFFFFF
        self.crc_read_zero = False
        self.byte_count = (self.byte_count + n) & 0xFFFFFFFF
        if n >= 1:
            self.busy = (self.busy + 1) & 0xFFFFFFFF

    def _read(self, off):
        off &= 0xFFF
        if off == 0:
            return self.DESIGN_ID & 0xFFFFFFFF
        if off == 4:
            return 0
        if off == 8:
            return self.scratch
        if off == 28:
            return self.tail
        if off == 32:
            if self.crc_read_zero:
                return 0
            return (self.crc ^ self.CRC_XOR_OUT) & 0xFFFFFFFF
        if off == 36:
            return self.byte_count
        if off == 40:
            return self.busy
        return 0  # CTRL (bit0 self-clears), PUSH4, PUSH_N, unmapped

    def read_reg(self, offset):
        return self._read(offset)

    def write_reg(self, offset, value):
        off = offset & 0xFFF
        value &= 0xFFFFFFFF
        if off == 8:
            self.scratch = value
        elif off == 16:
            if value & 1:
                self.crc = 0xFFFFFFFF
                self.crc_read_zero = False
                self.byte_count = 0
                self.busy = 0
        elif off == 20:
            self._push(value, 4)
        elif off == 24:
            self._push(value, self.tail)
        elif off == 28:
            self.tail = value & 3

    def step(self, inputs=None):
        if inputs:
            for k, v in inputs.items():
                if k in self.inp:
                    self.inp[k] = v
        i = self.inp
        # Reading: h_rdata shows the pre-edge register value in the same step
        # (1 clk, within the allowed 2). Write-then-read order: a write in an
        # earlier step is already visible. (h_we and h_re never together.)
        if i["h_re"]:
            self.rdata = self._read(i["h_addr"])
        if i["h_we"]:
            self.write_reg(i["h_addr"], i["h_wdata"])
        self.hb_cnt += 1
        if self.hb_cnt >= self.HALF:
            self.hb_cnt = 0
            self.hb ^= 1
        return {
            "led": (self.hb & 1) | ((1 if self.busy else 0) << 1),
            "sfp_tx_disable": 1,
            "h_rdata": self.rdata,
        }
