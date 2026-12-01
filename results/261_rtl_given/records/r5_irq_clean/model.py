class Model:
    def __init__(self, ID_VALUE=2768240641, NUM_IRQ=4, ADDR_WIDTH=3, DATA_WIDTH=32):
        self.ID_VALUE = ID_VALUE
        self.NUM_IRQ = NUM_IRQ
        self.ADDR_WIDTH = ADDR_WIDTH
        self.DATA_WIDTH = DATA_WIDTH
        self.reset()

    def reset(self):
        self.enable = 0
        self.status = 0
        self.mask = 0
        self.inp = {"rst": 0, "bus_we": 0, "bus_re": 0, "bus_addr": 0,
                    "bus_wdata": 0, "irq_in": 0}

    def _m(self):
        return (1 << self.NUM_IRQ) - 1

    def _dm(self):
        return (1 << self.DATA_WIDTH) - 1

    def read_reg(self, offset):
        offset &= (1 << self.ADDR_WIDTH) - 1
        if offset == 0:
            return self.enable
        if offset == 1:
            return self.status
        if offset == 2:
            return self.mask
        if offset == 3:
            return self.ID_VALUE & self._dm()
        return 0

    def write_reg(self, offset, value):
        offset &= (1 << self.ADDR_WIDTH) - 1
        if offset == 0:
            self.enable = value & 1
        elif offset == 1:
            self.status &= ~value & self._m()
        elif offset == 2:
            self.mask = value & self._m()

    def _outputs(self):
        i = self.inp
        rd = self.read_reg(i["bus_addr"]) if i["bus_re"] else 0
        irq = 1 if (self.enable and (self.status & self.mask)) else 0
        return {"bus_rdata": rd, "irq_out": irq}

    def step(self, inputs=None):
        if inputs:
            for k, v in inputs.items():
                if k in self.inp:
                    self.inp[k] = int(v)
        i = self.inp
        if i["rst"]:
            self.enable = self.status = self.mask = 0
        else:
            st = self.status
            if i["bus_we"]:
                # reading uses old values; write takes effect at this edge
                a = i["bus_addr"] & ((1 << self.ADDR_WIDTH) - 1)
                if a == 0:
                    self.enable = i["bus_wdata"] & 1
                elif a == 2:
                    self.mask = i["bus_wdata"] & self._m()
                elif a == 1:
                    st &= ~i["bus_wdata"]
            # new event wins over clear
            self.status = (st | i["irq_in"]) & self._m()
        return self._outputs()
