"""cocotb tests for sync_pulse.

Run:  python3 test_sync_pulse.py
"""

import random
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer

CLK_NS = 20


class PulseCounter:
    """Samples pulse on every falling edge; counts pulses and the longest high run."""

    def __init__(self, dut):
        self.dut = dut
        self.edges = 0
        self.max_run = 0
        self._run = 0
        cocotb.start_soon(self._run_loop())

    async def _run_loop(self):
        prev = 0
        while True:
            await FallingEdge(self.dut.clk)
            v = int(self.dut.pulse.value)
            if v:
                self._run += 1
                self.max_run = max(self.max_run, self._run)
                if not prev:
                    self.edges += 1
            else:
                self._run = 0
            prev = v


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    dut.async_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 1)


async def strobe(dut, high_cycles, low_cycles, offset_ns=3):
    """Drive a strobe that is not aligned to the clock."""
    await RisingEdge(dut.clk)
    await Timer(offset_ns, unit="ns")
    dut.async_in.value = 1
    await Timer(high_cycles * CLK_NS, unit="ns")
    dut.async_in.value = 0
    await Timer(low_cycles * CLK_NS, unit="ns")


@cocotb.test()
async def test_no_pulse_after_reset(dut):
    """No pulse after reset when the input is low."""
    await setup(dut)
    pc = PulseCounter(dut)
    await ClockCycles(dut.clk, 20)
    assert pc.edges == 0, f"{pc.edges} spurious pulses after reset"


@cocotb.test()
async def test_single_strobe_single_pulse(dut):
    """One strobe gives exactly one one-cycle pulse."""
    await setup(dut)
    pc = PulseCounter(dut)
    await strobe(dut, high_cycles=6, low_cycles=10)
    assert pc.edges == 1, f"expected 1 pulse, got {pc.edges}"
    assert pc.max_run == 1, f"pulse lasted {pc.max_run} cycles, expected 1"


@cocotb.test()
async def test_long_strobe(dut):
    """A strobe held for 100 cycles still gives one pulse."""
    await setup(dut)
    pc = PulseCounter(dut)
    await strobe(dut, high_cycles=100, low_cycles=10)
    assert pc.edges == 1 and pc.max_run == 1, (
        f"long strobe: {pc.edges} pulses, longest {pc.max_run} cycles"
    )


@cocotb.test()
async def test_latency(dut):
    """Input rising just after an edge: the pulse appears after the 2nd edge."""
    await setup(dut)
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")       # just after the edge
    dut.async_in.value = 1
    # edge 1: FF0=1, edge 2: FF1=1 -> pulse=1
    await RisingEdge(dut.clk)        # edge 1
    await FallingEdge(dut.clk)
    assert int(dut.pulse.value) == 0, "pulse too early after edge 1"
    await RisingEdge(dut.clk)        # edge 2
    await FallingEdge(dut.clk)
    assert int(dut.pulse.value) == 1, "no pulse after edge 2"
    await RisingEdge(dut.clk)        # edge 3
    await FallingEdge(dut.clk)
    assert int(dut.pulse.value) == 0, "pulse longer than one cycle"
    dut.async_in.value = 0


@cocotb.test()
async def test_min_timing_burst(dut):
    """20 strobes at the minimum timing (6 cycles high, 3 low)."""
    await setup(dut)
    pc = PulseCounter(dut)
    n = 20
    for _ in range(n):
        await strobe(dut, high_cycles=6, low_cycles=3)
    await ClockCycles(dut.clk, 5)
    assert pc.edges == n, f"{n} strobes, {pc.edges} pulses"
    assert pc.max_run == 1


@cocotb.test()
async def test_random_async(dut):
    """200 strobes with random phase and length; one pulse each."""
    random.seed(1)
    await setup(dut)
    pc = PulseCounter(dut)
    n = 200
    for _ in range(n):
        await strobe(
            dut,
            high_cycles=random.randint(6, 30),
            low_cycles=random.randint(3, 15),
            offset_ns=random.randint(1, CLK_NS - 1),
        )
    await ClockCycles(dut.clk, 5)
    assert pc.edges == n, f"{n} strobes, {pc.edges} pulses"
    assert pc.max_run == 1


def test_runner():
    from cocotb_tools.runner import get_runner

    here = Path(__file__).resolve().parent
    src = here.parent / "src"
    runner = get_runner("icarus")
    runner.build(
        sources=[src / "sync_pulse.v"],
        hdl_toplevel="sync_pulse",
        build_dir=here / "sim_build" / "sync_pulse",
        always=True,
        timescale=("1ns", "1ps"),
    )
    results = runner.test(
        hdl_toplevel="sync_pulse",
        test_module="test_sync_pulse",
        test_dir=here,
        build_dir=here / "sim_build" / "sync_pulse",
    )

    # The cocotb runner exits 0 on failures outside pytest, so check here.
    from cocotb_tools.check_results import get_results

    n_tests, n_failed = get_results(results)
    if n_tests == 0 or n_failed:
        raise SystemExit(f"FAILED: {n_failed}/{n_tests} tests")


if __name__ == "__main__":
    test_runner()
