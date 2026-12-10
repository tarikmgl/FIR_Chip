`default_nettype none

// Serial FIR filter core: one multiplier, one tap per clock cycle.

module fir_core #(
    parameter N_TAPS = 8,   // number of taps
    parameter DW = 8,       // sample and coefficient width (Q1.7)
    parameter FRAC = 7      // fraction bits
)(
    input wire  clk,
    input wire rst_n,       // synchronous, active low

    input wire signed [DW-1:0]  data_in,
    input wire [$clog2(N_TAPS)-1:0] coef_addr,

    input wire coef_wr,      // write data_in to c[coef_addr]
    input wire sample_start, // process data_in as a new sample

    output reg signed [DW-1:0] y_out, // filter output, Q1.7
    output reg out_valid,             // one-cycle pulse when y_out updates
    output wire busy,                 // high while processing
    output reg sat_flag               // last result saturated
);

localparam  TAP_W = $clog2(N_TAPS);
localparam PROD_W = 2 * DW;
localparam ACC_W = PROD_W + TAP_W;

// IDLE -> SHIFT -> MAC (N_TAPS cycles) -> DONE
localparam [1:0] S_IDLE    =   2'd0,
                 S_SHIFT   =   2'd1,
                 S_MAC     =   2'd2,
                 S_DONE    =   2'd3;

reg [1:0] state;

reg signed [DW-1:0]     coef [0:N_TAPS-1];
reg signed [DW-1:0]     x    [0:N_TAPS-1]; // x[0] is the newest sample
reg signed [ACC_W-1:0]  acc;
reg        [TAP_W-1:0]  tap;
localparam [TAP_W-1:0] LAST_TAP = TAP_W'(N_TAPS - 1);

// One loop variable per always block (a shared one breaks Yosys)
integer ci;
integer xi;

// Coefficients; reset to pass-through (c[0] = 127/128)
always @(posedge clk) begin
    if (!rst_n) begin
        for (ci = 0; ci < N_TAPS; ci = ci + 1) begin
            if (ci == 0)
                coef[ci] <= MAX_POS;
            else
                coef[ci] <= {DW{1'b0}};
        end
    end else if (coef_wr) begin
        coef[coef_addr] <= data_in;
    end
end

// Product of the current tap
wire signed [DW-1:0]    cur_x = x[tap];
wire signed [DW-1:0]    cur_coef = coef[tap];
wire signed [PROD_W-1:0] prod = cur_x * cur_coef;
wire signed [ACC_W-1:0] prod_ext = {{(ACC_W - PROD_W){prod[PROD_W-1]}}, prod};

// Output: shift right by FRAC, then saturate to DW bits
localparam SHIFT_W = ACC_W - FRAC;

wire signed [SHIFT_W-1:0] acc_shifted = acc[ACC_W-1:FRAC];

wire sat_overflow = (acc_shifted[SHIFT_W-1:DW] != {(SHIFT_W - DW){acc_shifted[DW-1]}});

localparam signed [DW-1:0] MAX_POS = {1'b0, {(DW-1){1'b1}}};
localparam signed [DW-1:0] MIN_NEG = {1'b1, {(DW-1){1'b0}}};
wire signed [DW-1:0] sat_result = sat_overflow ? (acc_shifted[SHIFT_W-1] ? MIN_NEG : MAX_POS)
                                                   : acc_shifted[DW-1:0];

// Delay line, accumulator and state machine
always @(posedge clk ) begin
    if (!rst_n) begin
        state       <= S_IDLE;
        tap         <= {TAP_W{1'b0}};
        acc         <= {ACC_W{1'b0}};
        y_out       <= {DW{1'b0}};
        out_valid   <= 1'b0;
        sat_flag    <= 1'b0;
        for (xi = 0; xi < N_TAPS; xi = xi + 1) begin
            x[xi] <= {DW{1'b0}};
        end
    end else begin

        out_valid <= 1'b0;

        case (state)
            S_IDLE: begin
                if (sample_start) begin
                    state <= S_SHIFT;
                end
            end

            S_SHIFT: begin
                x[0] <= data_in;
                for (xi = 1; xi < N_TAPS; xi = xi + 1) begin
                    x[xi] <= x[xi-1];
                end
                acc     <= {ACC_W{1'b0}};
                tap     <= {TAP_W{1'b0}};
                state   <= S_MAC;
            end

            S_MAC: begin
                acc <= acc + prod_ext;
                if (tap == LAST_TAP) begin
                    state <= S_DONE;
                end else begin
                    tap <= tap + 1'b1;
                end
            end

            S_DONE: begin
                y_out     <= sat_result;
                sat_flag  <= sat_overflow;
                out_valid <= 1'b1;
                state     <= S_IDLE;
            end

            default: begin
                state <= S_IDLE;
            end
        endcase
    end
end

assign busy = (state != S_IDLE);

endmodule

`default_nettype wire
