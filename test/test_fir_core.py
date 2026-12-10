"""cocotb tests for fir_core.

Run:  python3 test_fir_core.py [source.v]
"""

import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

N_TAPS = 8
CLK_NS = 20
RESET_COEFS = [127] + [0] * (N_TAPS - 1)


# Golden model
class FirModel:
    def __init__(self):
        self.reset()

    def reset(self):
        self.x = [0] * N_TAPS
        self.c = list(RESET_COEFS)

    def write_coef(self, addr, val):
        self.c[addr] = val

    def process(self, s):
        self.x = [s] + self.x[:-1]
        acc = sum(c * xi for c, xi in zip(self.c, self.x))
        y = acc >> 7
        sat = y > 127 or y < -128
        return max(-128, min(127, y)), sat


# Helpers: inputs change on the falling edge, the DUT samples on the rising edge
async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    dut.data_in.value = 0
    dut.coef_addr.value = 0
    dut.coef_wr.value = 0
    dut.sample_start.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    return FirModel()


async def write_coef(dut, model, addr, val):
    await FallingEdge(dut.clk)
    dut.data_in.value = val & 0xFF
    dut.coef_addr.value = addr
    dut.coef_wr.value = 1
    await FallingEdge(dut.clk)
    dut.coef_wr.value = 0
    if model is not None:
        model.write_coef(addr, val)


async def load_coefs(dut, model, coefs):
    for a, v in enumerate(coefs):
        await write_coef(dut, model, a, v)


async def wait_result(dut, timeout=50):
    """Wait for out_valid; return (y, sat, cycles waited)."""
    for n in range(1, timeout + 1):
        await FallingEdge(dut.clk)
        if int(dut.out_valid.value):
            return dut.y_out.value.to_signed(), int(dut.sat_flag.value), n
    raise AssertionError(f"no out_valid within {timeout} cycles")


async def process(dut, s):
    """Send one sample and return (y, sat)."""
    await FallingEdge(dut.clk)
    dut.data_in.value = s & 0xFF
    dut.sample_start.value = 1
    await FallingEdge(dut.clk)
    dut.sample_start.value = 0
    y, sat, _ = await wait_result(dut)
    return y, sat


async def check_stream(dut, model, samples, label=""):
    for k, s in enumerate(samples):
        y, sat = await process(dut, s)
        ey, esat = model.process(s)
        assert (y, sat) == (ey, int(esat)), (
            f"{label} sample #{k} (x={s}): RTL y={y} sat={sat}, "
            f"model y={ey} sat={int(esat)}, coefs={model.c}"
        )


# Directed tests
@cocotb.test()
async def t01_passthrough(dut):
    """Pass-through after reset: 100->99, -100->-100, 127->126, -128->-127."""
    model = await setup(dut)
    expected = [99, -100, 126, -127]
    for s, e in zip([100, -100, 127, -128], expected):
        y, sat = await process(dut, s)
        assert y == e and sat == 0, f"x={s}: y={y} sat={sat}, expected {e}"
        model.process(s)


@cocotb.test()
async def t02_impulse(dut):
    """Impulse response: -128 then zeros gives -c[0] .. -c[7]."""
    model = await setup(dut)
    coefs = [10, -20, 30, -40, 50, -60, 70, -80]
    await load_coefs(dut, model, coefs)
    outs = []
    for s in [-128] + [0] * 7:
        y, _ = await process(dut, s)
        outs.append(y)
    assert outs == [-c for c in coefs], f"impulse response {outs}, expected {[-c for c in coefs]}"


@cocotb.test()
async def t03_address_decode(dut):
    """Coefficients written in reverse order still land on the right taps."""
    model = await setup(dut)
    coefs = [1, 2, 4, 8, 16, 32, 64, -1]
    for a in reversed(range(N_TAPS)):
        await write_coef(dut, model, a, coefs[a])
    outs = []
    for s in [-128] + [0] * 7:
        y, _ = await process(dut, s)
        outs.append(y)
    assert outs == [-c for c in coefs], f"impulse response {outs}"


@cocotb.test()
async def t04_positive_saturation(dut):
    """All c = -128, all x = -128: 0x7F, sat_flag = 1."""
    model = await setup(dut)
    await load_coefs(dut, model, [-128] * N_TAPS)
    y = sat = None
    for _ in range(N_TAPS):
        y, sat = await process(dut, -128)
    assert (y, sat) == (127, 1), f"y={y} sat={sat}"


@cocotb.test()
async def t05_negative_saturation(dut):
    """All c = 127, all x = -128: 0x80, sat_flag = 1."""
    model = await setup(dut)
    await load_coefs(dut, model, [127] * N_TAPS)
    y = sat = None
    for _ in range(N_TAPS):
        y, sat = await process(dut, -128)
    assert (y, sat) == (-128, 1), f"y={y} sat={sat}"


@cocotb.test()
async def t06_minus_one_squared(dut):
    """-1 x -1 = +1 saturates to 127."""
    model = await setup(dut)
    await write_coef(dut, model, 0, -128)
    y, sat = await process(dut, -128)
    assert (y, sat) == (127, 1), f"y={y} sat={sat}"


@cocotb.test()
async def t07_sample_while_busy(dut):
    """A sample_start while busy is ignored."""
    model = await setup(dut)
    await FallingEdge(dut.clk)
    dut.data_in.value = 50
    dut.sample_start.value = 1
    await FallingEdge(dut.clk)
    dut.sample_start.value = 0
    await ClockCycles(dut.clk, 4)          # middle of MAC
    await FallingEdge(dut.clk)
    assert int(dut.busy.value) == 1, "busy is not high"
    dut.data_in.value = 99 & 0xFF
    dut.sample_start.value = 1             # must be ignored
    await FallingEdge(dut.clk)
    dut.sample_start.value = 0
    dut.data_in.value = 50
    y, sat, _ = await wait_result(dut)
    ey, esat = model.process(50)
    assert (y, sat) == (ey, int(esat)), f"y={y}, expected {ey}"
    # no second out_valid
    for _ in range(30):
        await FallingEdge(dut.clk)
        assert int(dut.out_valid.value) == 0, "ignored sample was processed"
    # 99 must not have entered the delay line
    await check_stream(dut, model, [10], "after busy")


@cocotb.test()
async def t08_coef_write_while_busy(dut):
    """A coefficient write during MAC applies from the next result on."""
    model = await setup(dut)
    await FallingEdge(dut.clk)
    dut.data_in.value = 40
    dut.sample_start.value = 1
    await FallingEdge(dut.clk)
    dut.sample_start.value = 0
    await ClockCycles(dut.clk, 3)
    await write_coef(dut, None, 1, 64)   # during MAC
    await wait_result(dut)               # may mix old and new coefficients; not checked
    model.process(40)
    model.write_coef(1, 64)
    await check_stream(dut, model, [20, -30, 5], "after write while busy")


@cocotb.test()
async def t09_out_valid_and_hold(dut):
    """out_valid lasts one cycle; y_out holds until the next result."""
    model = await setup(dut)
    y, _ = await process(dut, 64)
    for _ in range(20):
        await FallingEdge(dut.clk)
        assert int(dut.out_valid.value) == 0, "out_valid longer than one cycle"
        assert dut.y_out.value.to_signed() == y, "y_out changed"


@cocotb.test()
async def t10_reset_mid_computation(dut):
    """Reset during MAC returns to pass-through mode."""
    model = await setup(dut)
    await load_coefs(dut, model, [5] * N_TAPS)
    await FallingEdge(dut.clk)
    dut.data_in.value = 100
    dut.sample_start.value = 1
    await FallingEdge(dut.clk)
    dut.sample_start.value = 0
    await ClockCycles(dut.clk, 4)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 2)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    assert int(dut.busy.value) == 0 and int(dut.out_valid.value) == 0
    y, sat = await process(dut, 100)
    assert (y, sat) == (99, 0), f"no pass-through after reset: y={y}"


@cocotb.test()
async def t11_latency(dut):
    """10 clock edges from the edge that samples sample_start to out_valid."""
    await setup(dut)
    await FallingEdge(dut.clk)
    dut.data_in.value = 1
    dut.sample_start.value = 1
    await RisingEdge(dut.clk)            # sample_start is sampled on this edge
    edges = 0
    await FallingEdge(dut.clk)
    dut.sample_start.value = 0
    while True:
        await RisingEdge(dut.clk)
        edges += 1
        await FallingEdge(dut.clk)
        if int(dut.out_valid.value):
            break
        assert edges < 40
    assert edges == 10, f"latency {edges} edges, expected 10"


# Random test
@cocotb.test()
async def t12_random(dut):
    """Random coefficients and 2000 samples, biased towards edge values."""
    random.seed(2026)
    model = await setup(dut)

    def rnd():
        return random.choice([-128, -1, 0, 1, 127]) if random.random() < 0.25 \
            else random.randint(-128, 127)

    for block in range(10):
        await load_coefs(dut, model, [rnd() for _ in range(N_TAPS)])
        await check_stream(dut, model, [rnd() for _ in range(200)], f"block {block}")


def run(src):
    from cocotb_tools.runner import get_runner

    here = Path(__file__).resolve().parent
    runner = get_runner("icarus")
    build = here / "sim_build" / "fir_core"
    runner.build(sources=[src], hdl_toplevel="fir_core", build_dir=build,
                 always=True, timescale=("1ns", "1ps"))
    results = runner.test(hdl_toplevel="fir_core", test_module="test_fir_core",
                          test_dir=here, build_dir=build)
    exit_on_failure(results)


def exit_on_failure(results_xml):
    """Exit non-zero if any test failed (the cocotb runner does not, outside pytest)."""
    from cocotb_tools.check_results import get_results

    n_tests, n_failed = get_results(results_xml)
    if n_tests == 0 or n_failed:
        sys.exit(f"FAILED: {n_failed}/{n_tests} tests")


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else here.parent / "src" / "fir_core.v")
