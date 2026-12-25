// Decimal up/down counter 0..9999 with step, wrap counter and shell write port.
module t1_counter (
    input  logic        clk,
    input  logic        rst,        // synchronous, active high
    input  logic        up,         // accepted BTNU press (one clock)
    input  logic        down,       // accepted BTND press (one clock)
    input  logic [3:0]  step,       // 1, 2, 5 or 10
    input  logic        wr_count,   // shell write to COUNT
    input  logic [31:0] wdata,
    input  logic        wr_wraps,   // shell write to WRAPS (any value clears)
    output logic [13:0] count,
    output logic [7:0]  wraps
);
    localparam logic [14:0] MODULUS = 15'd10000;

    wire [14:0] sum  = {1'b0, count} + {11'd0, step};
    wire [14:0] diff = {1'b0, count} - {11'd0, step};     // bit 14 set when negative
    wire        up_wrap   = (sum >= MODULUS);
    wire        down_wrap = diff[14];
    wire [14:0] up_full   = up_wrap ? (sum - MODULUS) : sum;
    wire [14:0] down_full = down_wrap ? (diff + MODULUS) : diff[14:0];
    wire [13:0] up_val    = up_full[13:0];     // always < 10000
    wire [13:0] down_val  = down_full[13:0];   // always < 10000

    always_ff @(posedge clk) begin
        if (rst) begin
            count <= '0;
            wraps <= '0;
        end else begin
            // Same-clock up and down: neither acts.
            if (up && !down) begin
                count <= up_val;
                if (up_wrap) wraps <= wraps + 8'd1;
            end else if (down && !up) begin
                count <= down_val;
                if (down_wrap) wraps <= wraps + 8'd1;
            end
            // A shell write in the same clock as a press wins (write is later in the code).
            // A COUNT write leaves WRAPS unchanged (spec silent; chosen: unchanged).
            if (wr_count && (wdata <= 32'd9999)) count <= wdata[13:0];
            if (wr_wraps) wraps <= 8'd0;
        end
    end

    wire unused_ok = &{1'b0, up_full[14], down_full[14]};
endmodule
