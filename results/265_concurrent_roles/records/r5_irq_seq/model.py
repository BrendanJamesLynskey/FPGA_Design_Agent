class Model:
    def __init__(self, ID_VALUE=0xA5000001, NUM_IRQ=4, ADDR_WIDTH=3, DATA_WIDTH=32):
        self.ID_VALUE = ID_VALUE
        self.NUM_IRQ = NUM_IRQ
        self.ADDR_WIDTH = ADDR_WIDTH
        self.DATA_WIDTH = DATA_WIDTH
        self._dm = (1 << DATA_WIDTH) - 1
        self._im = (1 << NUM_IRQ) - 1
        self.reset()

    def reset(self):
        self.enable = 0
        self.status = 0
        self.mask = 0
        self.inp = {"rst": 0, "bus_we": 0, "bus_re": 0, "bus_addr": 0,
                    "bus_wdata": 0, "irq_in": 0}

    def _apply_write(self, addr, data):
        if addr == 0:
            self.enable = data & 1
        elif addr == 1:
            self.status &= ~(data & self._im)
        elif addr == 2:
            self.mask = data & self._im
        # ID (3) and 4..7: no effect

    def _read(self, addr):
        if addr == 0:
            return self.enable
        if addr == 1:
            return self.status
        if addr == 2:
            return self.mask
        if addr == 3:
            return self.ID_VALUE & self._dm
        return 0

    def _outputs(self):
        i = self.inp
        rdata = self._read(i["bus_addr"]) if i["bus_re"] else 0
        irq = 1 if (self.enable and (self.status & self.mask)) else 0
        return {"bus_rdata": rdata, "irq_out": irq}

    def step(self, inputs=None):
        if inputs:
            for k, v in inputs.items():
                if k in self.inp:
                    self.inp[k] = int(v)
        i = self.inp
        if i["rst"]:
            self.enable = 0
            self.status = 0
            self.mask = 0
        else:
            st = self.status
            if i["bus_we"]:
                a = i["bus_addr"]
                d = i["bus_wdata"] & self._dm
                if a == 1:
                    st &= ~(d & self._im)
                elif a == 0:
                    self.enable = d & 1
                elif a == 2:
                    self.mask = d & self._im
            # set wins over clear (new event wins)
            self.status = (st | i["irq_in"]) & self._im
        # Reading: rdata reflects post-edge registers with this cycle's bus_re/bus_addr
        return self._outputs()

    def read_reg(self, offset):
        return self._read(offset)

    def write_reg(self, offset, value):
        self._apply_write(offset, value & self._dm)
