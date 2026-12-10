## How it works

An 8-tap FIR filter whose coefficients can be loaded at run time:

$$y[n] = \mathrm{sat}_8\left( \left\lfloor \frac{1}{128} \sum_{i=0}^{7} c_i \cdot x[n-i] \right\rfloor \right)$$

Samples, coefficients and the output are 8-bit signed Q1.7 fixed point (value = byte / 128).

A single 8×8 multiplier processes one tap per clock cycle. The result is truncated, saturated to 8 bits and
ready at most 13 clock cycles after the strobe. After reset the filter is in pass-through mode
(`c[0]` = 127/128, other taps 0).

## How to test

`data_in` (`ui[7:0]`) carries both samples and coefficients; the strobe selects the operation. Strobes act on
their rising edge: keep them high for at least 6 clock cycles and low for at least 3, and keep `data_in` and
`coef_addr` stable while a strobe is high.

- **Write a coefficient:** value on `ui[7:0]`, index (0–7) on `uio[2:0]`, pulse `uio[3]`.
- **Process a sample:** sample on `ui[7:0]`, pulse `uio[4]`, wait for `uio[5]` (`out_valid`). The result is on
  `uo[7:0]`, the saturation flag on `uio[7]`. Send the next sample after `out_valid`.

Quick check: after reset, send `100` without loading coefficients and expect `99`. Then write `c[0] = 64` (0.5),
send `100` and expect `50`.

## External hardware

A microcontroller to drive the inputs and read the outputs.
