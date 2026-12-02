"""Cycle-level model of async_fifo (gray pointers, 2-flop synchronizers).

Clocking convention: step() is one simulation tick. If inputs ever carry
'wr_clk' / 'rd_clk', a domain's edge happens when that port goes 0->1.
If a clock port has never been supplied, that domain ticks on every step.
Reading chosen: flags are combinational from registered pointer state
(lagging via synchronizers); rd_data shows mem[head] (0 when empty, undefined in spec).
"""


def _g(x):
    return x ^ (x >> 1)


class Model:
    def __init__(self, WIDTH=8, DEPTH=8):
        self.WIDTH = WIDTH
        self.DEPTH = DEPTH
        self.AW = max(1, (DEPTH - 1).bit_length())
        self.reset()

    def reset(self):
        self.mem = [0] * self.DEPTH
        self.wptr = 0
        self.rptr = 0
        self.rq = [0, 0]  # rptr gray synced into wr domain
        self.wq = [0, 0]  # wptr gray synced into rd domain
        self.inp = {"wr_rst": 0, "rd_rst": 0, "wr_en": 0, "rd_en": 0, "wr_data": 0}
        self.clk = {"wr_clk": 0, "rd_clk": 0}
        self.seen = {"wr_clk": False, "rd_clk": False}

    def _full(self):
        w = _g(self.wptr)
        top = 3 << (self.AW - 1)
        return int(w == (self.rq[1] ^ top))

    def _empty(self):
        return int(_g(self.rptr) == self.wq[1])

    def _outputs(self):
        e = self._empty()
        d = 0 if e else self.mem[self.rptr % self.DEPTH]
        return {"full": self._full(), "empty": e, "rd_data": d}

    def step(self, inputs=None):
        inputs = inputs or {}
        edge = {}
        for c in ("wr_clk", "rd_clk"):
            if c in inputs:
                self.seen[c] = True
                new = int(inputs[c]) & 1
                edge[c] = (new == 1 and self.clk[c] == 0)
                self.clk[c] = new
            else:
                edge[c] = not self.seen[c]
        for k, v in inputs.items():
            if k in self.inp:
                self.inp[k] = int(v)
        i = self.inp
        full, empty = self._full(), self._empty()
        wptr, rptr = self.wptr, self.rptr
        rq, wq = list(self.rq), list(self.wq)
        mask = (1 << (self.AW + 1)) - 1
        if edge["wr_clk"]:
            if i["wr_rst"]:
                self.wptr = 0
                self.rq = [0, 0]
            else:
                if i["wr_en"] and not full:
                    self.mem[wptr % self.DEPTH] = i["wr_data"] & ((1 << self.WIDTH) - 1)
                    self.wptr = (wptr + 1) & mask
                self.rq = [_g(rptr), rq[0]]
        if edge["rd_clk"]:
            if i["rd_rst"]:
                self.rptr = 0
                self.wq = [0, 0]
            else:
                if i["rd_en"] and not empty:
                    self.rptr = (rptr + 1) & mask
                self.wq = [_g(wptr), wq[0]]
        return self._outputs()

    def read_reg(self, offset):
        return 0

    def write_reg(self, offset, value):
        pass
