"""Acceptance tests of `knit_feeder`, written from the customer's request alone. The computer and the machine are modelled here; what is expected comes from
`golden`, not from any design. Every test needs at least one finished order, so a design that does nothing passes none."""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

BIT = 1000                                                                  # ns, 1,000,000 baud
ROW = 24


def now():
    return get_sim_time("ns")


def order(kind, count, check=None):
    return [0x3C, kind, count, (kind ^ count) if check is None else check]


def golden(orders):
    """(stitches, replies): stitches are (kind, row_end); replies are (status, rows, number of stitches taken when the order is finished)."""
    st, rep, rows = [], [], 0
    for _, kind, count, check in orders:
        status = 2 if check != kind ^ count else 1 if kind > 7 or not 1 <= count <= 200 else 0
        if status == 0:
            for _ in range(count):
                end = (len(st) + 1) % ROW == 0
                rows += end
                st.append((kind, int(end)))
        rep.append((status, rows % 256, len(st)))
    return st, rep


class Bench:
    def __init__(self, dut, ack_delay=lambda: 0, bit=BIT):
        self.dut, self.ack_delay, self.bit = dut, ack_delay, bit
        self.stitches, self.taken_at, self.offered_at, self.replies, self.faults = [], [], [], [], []
        self.low_widths, self.in_reset, self.held, self.wait_seen, self.last_bit_end = [], True, False, False, 0

    async def start(self):
        d = self.dut
        d.rst_n.value, d.rx.value, d.stitch_ack.value = 0, 1, 0
        cocotb.start_soon(Clock(d.clk, 10, unit="ns").start())
        await Timer(503, unit="ns")
        self.levels_in_reset()
        self.began = now()
        d.rst_n.value = 1
        await Timer(1000, unit="ns")
        self.in_reset = False
        self.tasks = [cocotb.start_soon(c) for c in (self.machine(), self.steady(), self.listen())]

    def levels_in_reset(self):
        assert str(self.dut.stitch_req.value) == "0", f"stitch_req is {self.dut.stitch_req.value} in reset"
        assert str(self.dut.tx.value) == "1", f"tx is {self.dut.tx.value} in reset"

    async def reset(self):
        self.in_reset = True
        for t in self.tasks:
            t.cancel()
        self.dut.rst_n.value, self.dut.rx.value, self.dut.stitch_ack.value = 0, 1, 0
        await Timer(507, unit="ns")
        self.levels_in_reset()
        self.stitches, self.taken_at, self.offered_at, self.replies = [], [], [], []
        self.dut.rst_n.value = 1
        await Timer(1000, unit="ns")
        self.in_reset = False
        self.tasks = [cocotb.start_soon(c) for c in (self.machine(), self.steady(), self.listen())]

    # the machine
    async def machine(self):
        d = self.dut
        while True:
            if str(d.stitch_req.value) != "1":
                await RisingEdge(d.stitch_req)
            await ReadOnly()
            if str(d.stitch_req.value) != "1":
                continue
            self.offered_at.append(now())
            self.stitches.append((int(d.stitch_kind.value), int(d.row_end.value)))
            wait = self.ack_delay()
            await Timer(7 + wait, unit="ns")
            while self.held:
                await Timer(1000, unit="ns")
            if str(d.stitch_req.value) != "1":
                self.faults.append(f"stitch_req fell before the machine had taken stitch {len(self.stitches)}")
            d.stitch_ack.value = 1
            self.taken_at.append(now())
            await ReadOnly()
            if str(d.stitch_req.value) == "1":
                await FallingEdge(d.stitch_req)
            await Timer(3 + self.ack_delay(), unit="ns")
            if str(d.stitch_req.value) == "1":
                self.faults.append(f"stitch_req rose again while stitch_ack was high, after stitch {len(self.stitches)}")
            d.stitch_ack.value = 0
            await ReadOnly()
            await Timer(1, unit="ns")

    async def steady(self):
        """stitch_kind and row_end do not change while stitch_req is high."""
        d = self.dut
        shown = None
        while True:
            await First(d.stitch_req.value_change, d.stitch_kind.value_change, d.row_end.value_change)
            await ReadOnly()
            cur = (str(d.stitch_kind.value), str(d.row_end.value)) if str(d.stitch_req.value) == "1" else None
            if cur and shown and cur != shown:
                self.faults.append(f"the offered stitch changed from {shown} to {cur} while stitch_req was high")
            if shown and not cur and not self.in_reset and str(d.stitch_ack.value) == "0":
                self.faults.append(f"stitch_req fell before the machine had taken stitch {len(self.stitches)}")
            shown = cur
            await Timer(1, unit="ns")

    # the computer
    async def byte(self, b):
        for v in [0, *[(b >> i) & 1 for i in range(8)], 1]:
            self.dut.rx.value = v
            await Timer(self.bit, unit="ns")
        self.last_bit_end = now()

    async def send(self, data):
        """Bytes without a gap. After wait_out goes high: the byte in progress, one more, then nothing until it is low."""
        extra = False
        for b in data:
            if str(self.dut.wait_out.value) == "1":
                self.wait_seen = True
                if extra:
                    t0 = now()
                    while str(self.dut.wait_out.value) == "1":
                        await Timer(200, unit="ns")
                        assert self.held or now() - t0 < 10_000_000, "wait_out stays high"
                    extra = False
                else:
                    extra = True
            else:
                extra = False
            await self.byte(b)

    async def listen(self):
        d, frame = self.dut, []
        while True:
            await FallingEdge(d.tx)
            t0 = now()
            if not frame:
                self.tasks.append(cocotb.start_soon(self.low_width(t0)))
            await Timer(BIT // 2, unit="ns")
            v = 0
            for i in range(8):
                await Timer(BIT, unit="ns")
                v |= int(d.tx.value) << i
            await Timer(BIT, unit="ns")
            if str(d.tx.value) != "1":
                self.faults.append("a reply byte has no stop bit")
            frame.append((v, t0))
            if len(frame) == 4:
                (h, t), (s, _), (r, _), (c, _) = frame
                if h != 0x3E or c != s ^ r:
                    self.faults.append(f"bad reply frame {[hex(x) for x, _ in frame]}")
                self.replies.append((s, r, t))
                frame = []

    async def low_width(self, t0):
        await RisingEdge(self.dut.tx)
        self.low_widths.append(now() - t0)                                 # 0x3E: start bit and one zero, two bits low

    async def finish(self, orders, limit_us):
        want_st, want_rep = golden(orders)
        t_end = now() + limit_us * 1000
        seen, quiet = None, now()
        while len(self.replies) < len(want_rep) and now() < t_end and now() - quiet < 400_000:     # 0.4 ms with nothing to wait for and nothing coming: it will not come
            await Timer(5000, unit="ns")
            if (len(self.stitches), len(self.replies)) != seen:
                seen, quiet = (len(self.stitches), len(self.replies)), now()
        await Timer(60000, unit="ns")                                      # anything that comes too much shows here
        assert not self.faults, self.faults[:3]
        assert self.stitches == want_st, first_difference("stitch", self.stitches, want_st)
        got = [(s, r) for s, r, _ in self.replies]
        assert got == [(s, r) for s, r, _ in want_rep], first_difference("reply", got, [(s, r) for s, r, _ in want_rep])
        for i, ((_, _, t), (s, _, n)) in enumerate(zip(self.replies, want_rep)):
            if s == 0:
                assert t >= self.taken_at[n - 1], f"reply {i} started {self.taken_at[n - 1] - t} ns before the last stitch of its order was taken"
        assert all(abs(w - 2 * BIT) <= 0.01 * 2 * BIT + 1 for w in self.low_widths), f"tx bit time is off: {self.low_widths[:3]} ns for two bits"
        assert str(self.dut.wait_out.value) == "0", "wait_out is still high with every order finished"
        assert want_rep, "the test sent no order"


def first_difference(what, got, want):
    i = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
    return f"{what} {i}: got {got[i:i + 1]}, want {want[i:i + 1]} ({len(got)} came, {len(want)} due)"


async def play(dut, orders, limit_us=20000, data=None, **kw):
    b = Bench(dut, **kw)
    await b.start()
    await b.send(data if data is not None else [x for o in orders for x in o])
    await b.finish(orders, limit_us)
    return b


@cocotb.test()
async def one_order(dut):
    await play(dut, [order(3, 17)])


@cocotb.test()
async def rows_run_on_across_orders(dut):
    await play(dut, [order(1, 23), order(2, 1), order(3, 1), order(4, 24), order(5, 48), order(0, 22), order(7, 1), order(6, 5)])


@cocotb.test()
async def smallest_and_largest_orders(dut):
    b = await play(dut, [order(7, 200), order(0, 1), order(5, 200), order(0, 199)])
    assert len(b.stitches) == 600


@cocotb.test()
async def refused_orders(dut):
    await play(dut, [order(2, 30), order(2, 0), order(3, 201), order(4, 255), order(8, 5), order(0x83, 10), order(255, 200), order(1, 20, 0x00), order(9, 0, 0x55),
                     order(6, 201, 201 ^ 6 ^ 1), order(5, 4), order(1, 0x3C), order(0x3C, 1), order(3, 11)])


@cocotb.test()
async def other_bytes_between_orders_are_ignored(dut):
    a, b, c = order(1, 5), order(6, 26), order(0x3C, 0x3C)
    await play(dut, [a, b, c, a], data=[0x00, 0xFF, 0x3E, *a, 0x3D, 0x7C, *b, 0x01, 0x02, *c, 0x00, *a])


@cocotb.test()
async def the_computer_may_pause_inside_an_order(dut):
    b = Bench(dut)
    await b.start()
    orders = [order(4, 9), order(2, 16)]
    for x in [x for o in orders for x in o]:
        await b.byte(x)
        await Timer(150_000, unit="ns")
    await b.finish(orders, 5000)


@cocotb.test()
async def nothing_is_lost_in_a_long_stop(dut):
    """The machine stops for 4.2 ms in the middle of an order while the computer has 100 more orders to send, and takes every byte it is allowed to send."""
    rnd = random.Random(455)
    orders = [order(rnd.randrange(8), rnd.choice([1, 2, 3, 24, 25])) for _ in range(100)]
    b = Bench(dut)
    await b.start()
    sender = cocotb.start_soon(b.send([x for o in orders for x in o]))
    while len(b.stitches) < 5:
        await Timer(1000, unit="ns")
        assert now() < b.began + 2_000_000, "no stitch came"
    b.held = True
    await Timer(4_200_000, unit="ns")
    b.held = False
    await sender
    await b.finish(orders, 20000)


@cocotb.test()
async def slow_and_uneven_machine(dut):
    rnd = random.Random(7)
    orders = [order(rnd.randrange(8), rnd.randrange(1, 40)) if rnd.random() < 0.8 else order(rnd.randrange(16), rnd.randrange(256), rnd.randrange(256)) for _ in range(25)]
    await play(dut, orders, 40000, ack_delay=lambda: rnd.choice([0, 13, 40, 333, 2500]))


@cocotb.test()
async def row_count_belongs_to_its_order(dut):
    """Orders of whole rows wait behind a stopped machine; then the machine is far faster than the reply line."""
    orders = [order(1, 24), order(2, 24), order(3, 24), order(9, 9), order(4, 48), order(5, 1), order(6, 47), order(7, 24), order(1, 2, 0)] * 3
    b = Bench(dut)
    b.held = True
    await b.start()
    sender = cocotb.start_soon(b.send([x for o in orders for x in o]))
    for _ in range(3):
        b.held = True
        await Timer(700_000, unit="ns")
        b.held = False
        await Timer(60_000, unit="ns")
    await sender
    await b.finish(orders, 20000)


@cocotb.test()
async def row_count_wraps_at_256(dut):
    await play(dut, [order(i % 8, 192) for i in range(33)], 40000)


@cocotb.test()
async def reset_forgets_everything(dut):
    b = Bench(dut)
    await b.start()
    first = [order(1, 30), order(2, 30), order(3, 7)]
    sender = cocotb.start_soon(b.send([x for o in first for x in o]))
    while len(b.stitches) < 40:
        await Timer(1000, unit="ns")
        assert now() < b.began + 2_000_000, "no stitch came"
    b.held = True
    await Timer(100_003, unit="ns")                                       # a stitch is on offer and an order waits
    sender.cancel()
    await b.reset()
    b.held = False
    await Timer(100_000, unit="ns")
    assert not b.stitches and not b.replies, "something from before the reset came out after it"
    after = [order(4, 24), order(5, 3)]
    await b.send([x for o in after for x in o])
    await b.finish(after, 5000)
    # and again in the middle of an order and of a reply
    await b.send([0x3C, 5, 9, 12, 0x3C, 6])
    await b.reset()
    await b.send([x for o in after for x in o])
    await b.finish(after, 5000)


@cocotb.test()
async def quick_when_nothing_waits(dut):
    b = await play(dut, [order(2, 100)])
    late = b.offered_at[0] - b.last_bit_end
    assert late <= 5000, f"the first stitch came {late} ns after the order"
    gap = max(y - x for x, y in zip(b.offered_at, b.offered_at[1:]))
    assert gap <= 1000, f"{gap} ns between two stitches with a machine that answers at once"


@cocotb.test()
async def computer_clock_one_percent_off(dut):
    orders = [order(k, c) for k, c in ((5, 170), (2, 85), (7, 1), (0, 128), (3, 24))]
    await play(dut, orders, bit=990)
    await Timer(1000, unit="ns")


@cocotb.test()
async def computer_clock_one_percent_slow(dut):
    orders = [order(k, c) for k, c in ((5, 170), (2, 85), (7, 1), (0, 128), (3, 24))]
    await play(dut, orders, bit=1010)
