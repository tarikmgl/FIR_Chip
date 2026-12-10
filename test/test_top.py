"""Pin-level cocotb tests for tt_um_tarikmgl_fir (also used by test/Makefile).

Run:  python3 test_top.py
"""

import random
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer

from test_fir_core import FirModel, exit_on_failure

CLK_NS = 20
STROBE_HIGH = 6   # minimum strobe high time, cycles
STROBE_LOW = 3    # minimum strobe low time, cycles


def bit(sig, n):
    return (int(sig.value) >> n) & 1


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)
    return FirModel()


async def strobe(dut, data, uio_bit, addr=0, high=STROBE_HIGH, low=STROBE_LOW, offset_ns=7):
    """Set data/address, then a strobe not aligned to the clock."""
    await RisingEdge(dut.clk)
    await Timer(offset_ns, unit="ns")
    dut.ui_in.value = data & 0xFF
    dut.uio_in.value = addr & 0x7
    await Timer(3, unit="ns")
    dut.uio_in.value = (addr & 0x7) | (1 << uio_bit)
    await Timer(high * CLK_NS, unit="ns")
    dut.uio_in.value = addr & 0x7
    await Timer(low * CLK_NS, unit="ns")


async def write_coef(dut, model, addr, val, **kw):
    await strobe(dut, val, 3, addr, **kw)
    model.write_coef(addr, val)


async def send_sample(dut, s, **kw):
    """Send a sample, wait for out_valid (uio[5]) and return (y, sat)."""
    result = {}

    async def watch():
        while True:
            await FallingEdge(dut.clk)
            if bit(dut.uio_out, 5):
                result["y"] = dut.uo_out.value.to_signed()
                result["sat"] = bit(dut.uio_out, 7)
                return

    w = cocotb.start_soon(watch())
    await strobe(dut, s, 4, **kw)
    for _ in range(40):
        if "y" in result:
            break
        await FallingEdge(dut.clk)
    w.cancel() if not w.done() else None
    assert "y" in result, "no out_valid"
    return result["y"], result["sat"]


@cocotb.test()
async def t01_pin_directions(dut):
    """uio_oe = 1110_0000 and all outputs 0 after reset."""
    await setup(dut)
    assert int(dut.uio_oe.value) == 0b1110_0000, f"uio_oe = {int(dut.uio_oe.value):08b}"
    assert int(dut.uo_out.value) == 0
    assert int(dut.uio_out.value) == 0


@cocotb.test()
async def t02_passthrough_pins(dut):
    """Pass-through after reset: 100 -> 99."""
    model = await setup(dut)
    for s, e in [(100, 99), (-100, -100), (127, 126), (-128, -127)]:
        y, sat = await send_sample(dut, s)
        model.process(s)
        assert (y, sat) == (e, 0), f"x={s}: y={y}, expected {e}"


@cocotb.test()
async def t03_coef_write_pins(dut):
    """c[0] = 0.5: 100 -> 50."""
    model = await setup(dut)
    await write_coef(dut, model, 0, 64)
    y, _ = await send_sample(dut, 100)
    assert y == 50, f"y={y}, expected 50"


@cocotb.test()
async def t04_latency_pins(dut):
    """At most 13 clock edges from the strobe pin to out_valid."""
    await setup(dut)
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")          # worst case: just after an edge
    dut.ui_in.value = 10
    dut.uio_in.value = 1 << 4
    edges = 0
    while True:
        await RisingEdge(dut.clk)
        edges += 1
        await FallingEdge(dut.clk)
        if bit(dut.uio_out, 5):
            break
        assert edges < 40
    dut.uio_in.value = 0
    assert edges == 13, f"latency {edges} edges, expected 13"


@cocotb.test()
async def t05_busy_pin(dut):
    """busy is high while processing and low at out_valid."""
    await setup(dut)
    seen_busy = False
    task = cocotb.start_soon(send_sample(dut, 5))
    while not task.done():
        await FallingEdge(dut.clk)
        if bit(dut.uio_out, 6):
            seen_busy = True
        if bit(dut.uio_out, 5):
            assert bit(dut.uio_out, 6) == 0, "busy still high at out_valid"
    assert seen_busy, "busy never went high"


@cocotb.test()
async def t06_saturation_flag_pin(dut):
    """sat_flag (uio[7]) for -1 x -1."""
    model = await setup(dut)
    await write_coef(dut, model, 0, -128)
    y, sat = await send_sample(dut, -128)
    assert (y, sat) == (127, 1), f"y={y} sat={sat}"


@cocotb.test()
async def t07_random_async(dut):
    """Random coefficients, 300 samples, random strobe phase and length."""
    random.seed(11)
    model = await setup(dut)

    def kw():
        return dict(high=random.randint(STROBE_HIGH, 20),
                    low=random.randint(STROBE_LOW, 10),
                    offset_ns=random.randint(1, CLK_NS - 5))

    for block in range(3):
        for a in range(8):
            await write_coef(dut, model, a, random.randint(-128, 127), **kw())
        for k in range(100):
            s = random.randint(-128, 127)
            y, sat = await send_sample(dut, s, **kw())
            ey, esat = model.process(s)
            assert (y, sat) == (ey, int(esat)), (
                f"block {block} sample {k} x={s}: RTL {y}/{sat}, model {ey}/{int(esat)}")


def run():
    from cocotb_tools.runner import get_runner

    here = Path(__file__).resolve().parent
    src = here.parent / "src"
    runner = get_runner("icarus")
    build = here / "sim_build" / "top"
    runner.build(
        sources=[src / "sync_pulse.v", src / "fir_core.v", src / "tt_um_tarikmgl_fir.v"],
        hdl_toplevel="tt_um_tarikmgl_fir",
        build_dir=build, always=True, timescale=("1ns", "1ps"),
    )
    results = runner.test(hdl_toplevel="tt_um_tarikmgl_fir", test_module="test_top",
                          test_dir=here, build_dir=build)
    exit_on_failure(results)


if __name__ == "__main__":
    run()
