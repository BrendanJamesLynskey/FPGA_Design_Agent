from collections import deque


def _sx(v, w):
    v &= (1 << w) - 1
    return v - (1 << w) if v >> (w - 1) else v


class Model:
    def __init__(self, C0=3, C1=-7, C2=7, C3=-3):
        self.c = (C0, C1, C2, C3)
        self.reset()

    def reset(self):
        self.hist = [0, 0, 0]  # x[n-1], x[n-2], x[n-3]
        self.pipe = deque([None, None, None], maxlen=3)  # inserted at n-1,n-2,n-3 (newest first order at right)
        self.rst = 0
        self.in_valid = 0
        self.in_data = 0

    def step(self, inputs=None):
        inputs = inputs or {}
        for k in ("rst", "in_valid", "in_data"):
            if k in inputs:
                setattr(self, k, inputs[k])
        if self.rst & 1:
            # reset has priority: sample dropped, history and in-flight cleared
            self.hist = [0, 0, 0]
            self.pipe = deque([None, None, None], maxlen=3)
            return {"out_valid": 0, "out_data": 0}
        # result inserted 3 steps ago appears now
        old = self.pipe[0]
        new = None
        if self.in_valid & 1:
            x = _sx(self.in_data, 12)
            c = self.c
            y = c[0] * x + c[1] * self.hist[0] + c[2] * self.hist[1] + c[3] * self.hist[2]
            self.hist = [x, self.hist[0], self.hist[1]]
            new = _sx(y, 26)
        self.pipe.append(new)  # drops oldest (already read)
        if old is None:
            return {"out_valid": 0, "out_data": 0}
        return {"out_valid": 1, "out_data": old}

    def read_reg(self, offset):
        return 0

    def write_reg(self, offset, value):
        pass
