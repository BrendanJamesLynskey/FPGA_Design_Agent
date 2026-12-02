class Model:
    def __init__(self, WIDTH=8, DEPTH=8, AF_LEVEL=6):
        self.WIDTH = WIDTH
        self.DEPTH = DEPTH
        self.AF_LEVEL = AF_LEVEL
        self._in = {"rst": 0, "wr_en": 0, "wr_data": 0, "rd_en": 0}
        self.reset()

    def reset(self):
        self.mem = [0] * self.DEPTH
        self.rp = 0
        self.wp = 0
        self.cnt = 0
        self.af = 0
        self._in = {"rst": 0, "wr_en": 0, "wr_data": 0, "rd_en": 0}

    def _out(self):
        # rd_data while empty: storage content at read pointer (undefined by spec)
        return {
            "rd_data": self.mem[self.rp],
            "full": int(self.cnt == self.DEPTH),
            "empty": int(self.cnt == 0),
            "almost_full": self.af,
            "count": self.cnt,
        }

    def step(self, inputs=None):
        if inputs:
            for k, v in inputs.items():
                if k in self._in:
                    self._in[k] = int(v)
        i = self._in
        if i["rst"]:
            self.mem = [0] * self.DEPTH
            self.rp = self.wp = self.cnt = self.af = 0
            return self._out()
        full = self.cnt == self.DEPTH
        empty = self.cnt == 0
        wr = bool(i["wr_en"]) and not full   # write while full ignored even with rd_en
        rd = bool(i["rd_en"]) and not empty  # read while empty ignored even with wr_en
        if wr:
            self.mem[self.wp] = i["wr_data"] & ((1 << self.WIDTH) - 1)
            self.wp = (self.wp + 1) % self.DEPTH
        if rd:
            self.rp = (self.rp + 1) % self.DEPTH
        self.cnt += int(wr) - int(rd)
        self.af = int(self.cnt >= self.AF_LEVEL)
        return self._out()

    def read_reg(self, offset):
        return 0

    def write_reg(self, offset, value):
        pass
