"""Cycle-level reference model of p5_async_fifo_soak.

One step() = one clk_25 (writer/register) cycle. The reader domain runs
156.25/25 = 6.25 gt_refclk clocks per step (pattern 6,6,6,7).
Assumptions: PRBS word bit i = i-th generated bit (LSB first), Fibonacci
x^31+x^28+1; CLEAR (RUN=0) also flushes the FIFO; h_rdata is registered
(shows the register one clock after h_re edge, i.e. in the step with h_re).
"""
from collections import deque

M32 = 0xFFFFFFFF


class Model:
    def __init__(self, FIFO_DEPTH=512, DATA_WIDTH=32, PRBS_SEED=2147483647,
                 SLOW_READ_DIV=8, DESIGN_ID=546635777,
                 LED_TOGGLE_WORDS_LOG2=20, INJECT_BIT=0, SNAPSHOT_COUNTERS=7):
        self.depth = FIFO_DEPTH
        self.width = DATA_WIDTH
        self.seed = PRBS_SEED
        self.div = SLOW_READ_DIV
        self.id = DESIGN_ID
        self.log2 = LED_TOGGLE_WORDS_LOG2
        self.inj_bit = INJECT_BIT
        self.inputs = {}
        self.reset()

    # ---- helpers
    def _prbs(self, s):
        w = 0
        for i in range(self.width):
            nb = ((s >> 30) ^ (s >> 27)) & 1
            s = ((s << 1) | nb) & 0x7FFFFFFF
            w |= nb << i
        return s, w

    def reset(self):
        self.run = 0
        self.slow = 0
        self.scratch = 0
        self.inject_pend = 0
        self.pending = None
        self.rdata = 0
        self.snap = [0] * 7
        self.inputs = {}
        self._clear_state()
        self.cnt = 0

    def _clear_state(self):
        self.c = {k: 0 for k in ("ww", "wr", "err", "ovf", "unf", "stall", "occ")}
        self.wseq = self.seed
        self.rseq = self.seed
        self.fifo = deque()
        self.wcount = 0
        self.rcount = 0
        self.w_to_r = [0, 0]  # write pointer as seen by reader (2 flop)
        self.r_to_w = [0, 0]  # read pointer as seen by writer
        self.slowcnt = 0

    def _regs(self):
        return [self.c["ww"], self.c["wr"], self.c["err"], self.c["ovf"],
                self.c["unf"], self.c["stall"], self.c["occ"]]

    def read_reg(self, offset):
        o = offset & 0xFFF
        if o == 0:
            return self.id & M32
        if o == 8:
            return self.scratch
        if o == 16:
            return self.run | (self.slow << 1)
        if 20 <= o <= 44 and o % 4 == 0:
            return self.snap[(o - 20) // 4]
        return 0

    def write_reg(self, offset, value):
        o = offset & 0xFFF
        value &= M32
        if o == 8:
            self.scratch = value
        elif o == 16:
            old_run = self.run
            self.run = value & 1
            self.slow = (value >> 1) & 1
            if (value & 4) and not old_run:
                self._clear_state()
            if (value & 8) and not self.inject_pend:
                self.inject_pend = 1
        elif o == 48:
            self.snap = [x & M32 for x in self._regs()]

    def _writer(self):
        self.r_to_w = [self.rcount, self.r_to_w[0]]
        seen_r = self.r_to_w[1]
        occ = self.wcount - seen_r
        if not self.run:
            return
        if occ >= self.depth:
            self.c["stall"] = (self.c["stall"] + 1) & M32
            return
        self.wseq, w = self._prbs(self.wseq)
        self.fifo.append(w)
        self.wcount += 1
        self.c["ww"] = (self.c["ww"] + 1) & M32
        occ = self.wcount - seen_r
        if occ > self.c["occ"]:
            self.c["occ"] = occ

    def _reader_clk(self):
        self.w_to_r = [self.wcount, self.w_to_r[0]]
        seen_w = self.w_to_r[1]
        if not self.run:
            return
        if self.slow:
            self.slowcnt = (self.slowcnt + 1) % self.div
            if self.slowcnt != 1 % self.div and self.div > 1:
                return
        if seen_w == self.rcount or not self.fifo:
            return
        d = self.fifo.popleft()
        self.rcount += 1
        if self.inject_pend:
            d ^= 1 << self.inj_bit
            self.inject_pend = 0
        self.rseq, exp = self._prbs(self.rseq)
        if d != exp:
            self.c["err"] = (self.c["err"] + 1) & M32
        self.c["wr"] = (self.c["wr"] + 1) & M32

    def step(self, inputs=None):
        if inputs:
            self.inputs.update(inputs)
        i = self.inputs
        if self.pending is not None:  # write takes effect clock after h_we
            self.write_reg(*self.pending)
            self.pending = None
        self.pending = None
        if i.get("rst", 0):
            self.reset()
            self.inputs = dict(i)
        else:
            self._writer()
            n = 7 if self.cnt % 4 == 3 else 6
            self.cnt += 1
            for _ in range(n):
                self._reader_clk()
            if i.get("h_we", 0):
                self.pending = (i.get("h_addr", 0), i.get("h_wdata", 0))
            if i.get("h_re", 0):
                self.rdata = self.read_reg(i.get("h_addr", 0))
        # one-shot strobes
        self.inputs["h_we"] = 0
        self.inputs["h_re"] = 0
        led1 = (self.c["ww"] >> self.log2) & 1
        return {"led": self.run | (led1 << 1), "sfp_tx_disable": 1,
                "h_rdata": self.rdata}
