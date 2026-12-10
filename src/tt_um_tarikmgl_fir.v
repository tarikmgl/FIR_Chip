`default_nettype none

// Tiny Tapeout top level: pin mapping only. The strobes are synchronized
// with sync_pulse; the filter itself is in fir_core.

module tt_um_tarikmgl_fir (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (1 = output)
    input  wire       ena,      // always 1 when the design is powered
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

    // Inputs
    wire signed [7:0] data_in      = ui_in;
    wire        [2:0] coef_addr    = uio_in[2:0];
    wire              coef_we_raw  = uio_in[3];
    wire              sample_raw   = uio_in[4];

    // Strobes
    wire coef_wr;
    wire sample_start;

    sync_pulse u_sync_coef (
        .clk      (clk),
        .rst_n    (rst_n),
        .async_in (coef_we_raw),
        .pulse    (coef_wr)
    );

    sync_pulse u_sync_sample (
        .clk      (clk),
        .rst_n    (rst_n),
        .async_in (sample_raw),
        .pulse    (sample_start)
    );

    // Filter
    wire signed [7:0] y_out;
    wire              out_valid;
    wire              busy;
    wire              sat_flag;

    fir_core #(
        .N_TAPS (8),
        .DW     (8),
        .FRAC   (7)
    ) u_core (
        .clk          (clk),
        .rst_n        (rst_n),
        .data_in      (data_in),
        .coef_addr    (coef_addr),
        .coef_wr      (coef_wr),
        .sample_start (sample_start),
        .y_out        (y_out),
        .out_valid    (out_valid),
        .busy         (busy),
        .sat_flag     (sat_flag)
    );

    // Outputs
    assign uo_out  = y_out;
    assign uio_out = {sat_flag, busy, out_valid, 5'b0_0000};
    assign uio_oe  = 8'b1110_0000;   // uio[7:5] outputs, uio[4:0] inputs

    // Unused inputs
    wire _unused = &{ena, uio_in[7:5], 1'b0};

endmodule

`default_nettype wire
