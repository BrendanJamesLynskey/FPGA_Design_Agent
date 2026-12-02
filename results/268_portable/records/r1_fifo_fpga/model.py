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

    def _outputs(self):
        n = len(self.q)
        return {
            # rd_data undefined while empty; model returns 0 then
            "rd_data": self.q[0] if n else 0,
            "full": int(n == self.DEPTH),
            "empty": int(n == 0),
            "almost_full": self.af,
            "count": n,
        }

    def step(self, inputs=None):
        if inputs:
            for k, v in inputs.items():
                if k in self.inp:
                    self.inp[k] = int(v)
        i = self.inp
        mask = (1 << self.WIDTH) - 1
        if i["rst"]:
            # Reading chosen: reset wins over wr_en/rd_en in the same clock
            self.q = []
        else:
            n = len(self.q)
            can_w = i["wr_en"] and n < self.DEPTH
            can_r = i["rd_en"] and n > 0
            # Decisions use pre-edge full/empty, so empty+wr+rd -> write only,
            # full+wr+rd -> read only.
            if can_r:
                self.q.pop(0)
            if can_w:
                self.q.append(i["wr_data"] & mask)
        self.af = int(len(self.q) >= self.AF_LEVEL)
        return self._outputs()

    def read_reg(self, offset):
        return 0

    def write_reg(self, offset, value):
        pass
