class Model:
    """Cycle-level model of async_fifo.

    Clock convention (reading chosen): one step() = one edge of each domain
    simultaneously, unless 'wr_clk' / 'rd_clk' is given in inputs as 0, in
    which case that domain does not tick this step (given as 1 -> ticks).
    Flags are registered, with 2-flop Gray pointer synchronisers.
    rd_data while empty is high is undefined; the model shows the stale slot.
    """

    def __init__(self, WIDTH=8, DEPTH=8):
        self.WIDTH = WIDTH
        self.DEPTH = DEPTH
        self._n = max(DEPTH.bit_length() - 1, 0)
        self._in = {"wr_rst": 0, "wr_en": 0, "wr_data": 0, "rd_rst": 0, "rd_en": 0}
        self.reset()

    @staticmethod
    def _g(x):
        return x ^ (x >> 1)

    def reset(self):
        self.mem = [0] * self.DEPTH
        self.wptr = 0
        self.rptr = 0
        self.rsync = [0, 0]
        self.wsync = [0, 0]
        self.full = 0
        self.empty = 1
        self._in.update({"wr_rst": 0, "wr_en": 0, "wr_data": 0, "rd_rst": 0, "rd_en": 0})

    def step(self, inputs=None):
        inputs = dict(inputs or {})
        wtick = inputs.pop("wr_clk", 1)
        rtick = inputs.pop("rd_clk", 1)
        self._in.update(inputs)
        i = self._in
        mask = (1 << (self._n + 1)) - 1
        wg, rg = self._g(self.wptr), self._g(self.rptr)
        top = 3 << (self._n - 1) if self._n >= 1 else 1
        nw = (self.wptr, self.rsync, self.full)
        nr = (self.rptr, self.wsync, self.empty)
        if wtick:
            if i["wr_rst"]:
                nw = (0, [0, 0], 0)
            else:
                p = self.wptr
                if i["wr_en"] and not self.full:
                    self.mem[p % self.DEPTH] = i["wr_data"] & ((1 << self.WIDTH) - 1)
                    p = (p + 1) & mask
                rs = [rg, self.rsync[0]]
                f = 1 if self._g(p) == (self.rsync[1] ^ top) else 0
                nw = (p, rs, f)
        if rtick:
            if i["rd_rst"]:
                nr = (0, [0, 0], 1)
            else:
                p = self.rptr
                if i["rd_en"] and not self.empty:
                    p = (p + 1) & mask
                ws = [wg, self.wsync[0]]
                e = 1 if self._g(p) == self.wsync[1] else 0
                nr = (p, ws, e)
        self.wptr, self.rsync, self.full = nw
        self.rptr, self.wsync, self.empty = nr
        return {"full": self.full, "empty": self.empty,
                "rd_data": self.mem[self.rptr % self.DEPTH]}

    def read_reg(self, offset):
        return 0

    def write_reg(self, offset, value):
        return None
