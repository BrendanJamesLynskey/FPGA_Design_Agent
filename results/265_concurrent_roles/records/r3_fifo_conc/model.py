class Model:
    def __init__(self, WIDTH=8, DEPTH=8, AF_LEVEL=6):
        self.WIDTH = WIDTH
        self.DEPTH = DEPTH
        self.AF_LEVEL = AF_LEVEL
        self.reset()

    def reset(self):
        self.q = []
        self.af = 0
        self.inp = {"rst": 0, "wr_en": 0, "wr_data": 0, "rd_en": 0}

    def _out(self):
        n = len(self.q)
        return {
            "rd_data": self.q[0] if n else 0,  # undefined when empty; model returns 0
            "full": int(n == self.DEPTH),
            "empty": int(n == 0),
            "almost_full": self.af,
            "count": n,
        }

    def step(self, inputs=None):
        if inputs:
            for k, v in inputs.items():
                self.inp[k] = int(v)
        i = self.inp
        if i["rst"]:
            self.q = []
            self.af = 0
        else:
            n = len(self.q)
            full = n == self.DEPTH
            empty = n == 0
            do_wr = i["wr_en"] and not full
            do_rd = i["rd_en"] and not empty
            if do_rd:
                self.q.pop(0)
            if do_wr:
                self.q.append(i["wr_data"] & ((1 << self.WIDTH) - 1))
            self.af = int(len(self.q) >= self.AF_LEVEL)
        return self._out()

    def read_reg(self, offset):
        return 0

    def write_reg(self, offset, value):
        pass
