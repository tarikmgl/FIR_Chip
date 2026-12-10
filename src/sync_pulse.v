`default_nettype none

// Synchronizes an asynchronous strobe and outputs a one-cycle pulse on its
// rising edge.

module sync_pulse (
    input wire clk,
    input wire rst_n,
    input wire async_in,
    output wire pulse
);

// Two-flop synchronizer
reg sync_ff_0;
reg sync_ff_1;

always @(posedge clk) begin
    if (!rst_n) begin
        sync_ff_0 <= 1'b0;
        sync_ff_1 <= 1'b0;
    end else begin
        sync_ff_0 <= async_in;
        sync_ff_1 <= sync_ff_0;
    end
end

// Rising-edge detector
reg sync_ff_2;

always @(posedge clk ) begin
    if (!rst_n) begin
        sync_ff_2 <= 1'b0;
    end else begin
        sync_ff_2 <=sync_ff_1;
    end
end

assign pulse = sync_ff_1 & ~sync_ff_2;

endmodule

`default_nettype wire
