class Model:
    def __init__(self, WIDTH=8, DEPTH=8, AF_LEVEL=6):
        self.WIDTH = WIDTH
        self.DEPTH = DEPTH
        self.AF_LEVEL = AF_LEVEL
        self._in = {"rst": 0, "wr_en": 0, "wr_data": 0, "rd_en": 0}
        self.reset()

    def reset(self):
        self._mem = [0] * self.DEPTH
        self._wp = 0
        self._rp = 0
        self._count = 0
        self._af = 0

    def _out(self):
        empty = int(self._count == 0)
        # rd_data undefined while empty; model shows 0 then
        rd = 0 if empty else self._mem[self._rp]
        return {
            "rd_data": rd,
            "full": int(self._count == self.DEPTH),
            "empty": empty,
            "almost_full": self._af,
            "count": self._count,
        }

    def step(self, inputs=None):
        if inputs:
            for k, v in inputs.items():
                if k in self._in:
                    self._in[k] = int(v)
        i = self._in
        if i["rst"]:
            self.reset()
            return self._out()
        full = self._count == self.DEPTH
        empty = self._count == 0
        wr = bool(i["wr_en"]) and not full    # full ignores write even with rd_en
        rd = bool(i["rd_en"]) and not empty   # empty ignores read even with wr_en
        if wr:
            self._mem[self._wp] = i["wr_data"] & ((1 << self.WIDTH) - 1)
            self._wp = (self._wp + 1) % self.DEPTH
        if rd:
            self._rp = (self._rp + 1) % self.DEPTH
        self._count += int(wr) - int(rd)
        self._af = int(self._count >= self.AF_LEVEL)
        return self._out()

    def read_reg(self, offset):
        return 0  # no addressable registers

    def write_reg(self, offset, value):
        pass
