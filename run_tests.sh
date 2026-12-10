#!/usr/bin/env bash
# Runs all tests. Requires Icarus Verilog, Python 3 and cocotb.
set -e
cd "$(dirname "$0")/test"
python3 test_sync_pulse.py
python3 test_fir_core.py
python3 test_top.py
