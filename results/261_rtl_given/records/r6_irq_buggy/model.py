def _parse(v):
    if isinstance(v, int):
        return v
    s = str(v).strip().replace("_", "")
    if "'" in s:
        s = s.split("'", 1)[1]
        base = {"h": 16, "d": 10, "b": 2, "o": 8}[s[0].lower()]
        return int(s[1:], base)
    return int(s, 0)


class Model:
    def __init__(self, NUM_IRQ=4, ID_VALUE="32'hA5000001"):
        self.n = int(NUM_IRQ)
        self.m = (1 << self.n) - 1
        self.id = _parse(ID_VALUE) & 0xFFFFFFFF
        self.inp = {"rst": 0, "bus_we": 0, "bus_re": 0, "bus_addr": 0,
                    "bus_wdata": 0, "irq_in": 0}
        self.reset()

    def reset(self):
        self.ctrl = 0
        self.status = 0
        self.mask = 0

    def read_reg(self, offset):
        o = int(offset)
        if o == 0:
            return self.ctrl
        if o == 1:
            return self.status
        if o == 2:
            return self.mask
        if o == 3:
            return self.id
        return 0

    def write_reg(self, offset, value):
        o = int(offset)
        if o == 0:
            self.ctrl = value & 1
        elif o == 1:
            self.status &= ~value & self.m
        elif o == 2:
            self.mask = value & self.m

    def _outputs(self):
        i = self.inp
        rd = self.read_reg(i["bus_addr"] & 7) if i["bus_re"] else 0
        irq = 1 if (self.ctrl and (self.status & self.mask)) else 0
        return {"bus_rdata": rd, "irq_out": irq}

    def step(self, inputs=None):
        if inputs:
            self.inp.update(inputs)
        i = self.inp
        if i["rst"]:
            self.reset()
        else:
            old = self.status
            if i["bus_we"]:
                a = i["bus_addr"] & 7
                w = i["bus_wdata"] & 0xFFFFFFFF
                if a == 0:
                    self.ctrl = w & 1
                elif a == 1:
                    old = old & ~w
                elif a == 2:
                    self.mask = w & self.m
            # new event wins over clear
            self.status = (old | i["irq_in"]) & self.m
        # Reading choice: outputs sampled AFTER the edge, so a read in the same
        # cycle as a write shows post-edge register values.
        return self._outputs()
