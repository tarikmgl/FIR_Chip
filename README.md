# 8-tap Serial FIR Filter

An 8-tap FIR filter with run-time loadable coefficients, designed for [Tiny Tapeout](https://tinytapeout.com) on GlobalFoundries 180 nm. A single 8×8 multiplier processes the taps one per clock cycle, which keeps the design within one tile.

$$y[n] = \mathrm{sat}_8\left( \left\lfloor \frac{1}{128} \sum_{i=0}^{7} c_i \cdot x[n-i] \right\rfloor \right)$$

Samples, coefficients and the output are 8-bit signed Q1.7 fixed point.

| | |
| --- | --- |
| Top module | `tt_um_tarikmgl_fir` |
| Size | 1×1 tile |
| Clock | 20 MHz |
| Latency | ≤ 13 clock cycles per sample |

The full description, interface timing and bring-up steps are in the datasheet: [docs/info.md](docs/info.md).

## Pinout

| Pin | Direction | Signal |
| --- | --- | --- |
| `ui[7:0]` | in | `data_in`: sample or coefficient |
| `uo[7:0]` | out | `y_out`: filter output |
| `uio[2:0]` | in | `coef_addr`: coefficient index (0–7) |
| `uio[3]` | in | `coef_we`: write `data_in` to `c[coef_addr]` |
| `uio[4]` | in | `sample_valid`: process `data_in` as a new sample |
| `uio[5]` | out | `out_valid`: one-cycle pulse when `y_out` updates |
| `uio[6]` | out | `busy` |
| `uio[7]` | out | `sat_flag`: last result saturated |

Strobes act on their rising edge. After reset the filter is in pass-through mode, so sending `100` without loading coefficients returns `99`.

## Running the tests

Requires Icarus Verilog, Python 3 and cocotb.

```bash
pip install -r test/requirements.txt
./run_tests.sh        # all module and pin-level tests
cd test && make -B    # Tiny Tapeout test flow (also used for gate-level simulation)
```

## License

[Apache-2.0](LICENSE)
