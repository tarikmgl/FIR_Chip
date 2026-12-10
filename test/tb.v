`default_nettype none
`timescale 1ns / 1ps

/* Tiny Tapeout testbench: wraps the top module and exposes its pins as
   tb.* signals. The cocotb tests (test_top.py) drive and check only the pins,
   so the same tests run unchanged for both RTL and gate-level (GL_TEST) builds.
*/
module tb ();

  // Dump the signals to a FST file. You can view it with gtkwave or surfer.
  initial begin
    $dumpfile("tb.fst");
    $dumpvars(0, tb);
    #1;
  end

  // Wire up the inputs and outputs:
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;
`ifdef GL_TEST
  wire VPWR = 1'b1;
  wire VGND = 1'b0;
`endif

  tt_um_tarikmgl_fir user_project (

      // Include power ports for the Gate Level test:
`ifdef GL_TEST
      .VPWR(VPWR),
      .VGND(VGND),
`endif

      .ui_in  (ui_in),    // data_in
      .uo_out (uo_out),   // y_out
      .uio_in (uio_in),   // coef_addr, coef_we, sample_valid
      .uio_out(uio_out),  // out_valid, busy, sat_flag
      .uio_oe (uio_oe),   // 1110_0000
      .ena    (ena),      // unused
      .clk    (clk),      // clock
      .rst_n  (rst_n)     // synchronous, active-low reset
  );

endmodule
