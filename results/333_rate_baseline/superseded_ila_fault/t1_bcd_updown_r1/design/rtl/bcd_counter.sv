// Count 0..9999 modulo 10000 with step, wrap count, shell writes and a registered BCD split.
// Readings chosen: BTNU and BTND press pulses in the same clock cancel (neither acts); a shell
// write in the same clock as a press wins; a COUNT write leaves WRAPS unchanged.
module bcd_counter (
    input  logic        clk,
    input  logic        rst,          // synchronous, active high
    input  logic        press_up,
    input  logic        press_dn,
    input  logic [3:0]  step,         // 1, 2, 5 or 10, sampled with the press
    input  logic        wr_count,     // shell write to COUNT
    input  logic [31:0] wr_value,
    input  logic        wr_wraps,     // shell write to WRAPS (any value clears)
    output logic [13:0] count,
    output logic [7:0]  wraps,
    output logic [15:0] bcd
);
    logic [14:0] sum;
    logic [13:0] dif;        // count + 10000 - step, kept to 14 bits (used only when it is < 10000)
    logic        up_only, dn_only;

    assign sum     = {1'b0, count} + {11'b0, step};
    assign dif     = 14'({1'b0, count} + 15'd10000 - {11'b0, step});
    assign up_only = press_up & ~press_dn;
    assign dn_only = press_dn & ~press_up;

    always_ff @(posedge clk) begin
        if (rst) begin
            count <= '0;
            wraps <= '0;
        end else begin
            if (wr_wraps) begin
                wraps <= '0;
            end
            if (wr_count) begin
                if (wr_value < 32'd10000) count <= wr_value[13:0];
            end else if (up_only) begin
                if (sum >= 15'd10000) begin
                    count <= 14'(sum - 15'd10000);
                    if (!wr_wraps) wraps <= wraps + 8'd1;
                end else begin
                    count <= sum[13:0];
                end
            end else if (dn_only) begin
                if ({1'b0, count} < {11'b0, step}) begin
                    count <= dif;
                    if (!wr_wraps) wraps <= wraps + 8'd1;
                end else begin
                    count <= 14'(count - {10'b0, step});
                end
            end
        end
    end

    // binary to BCD in two register stages (BCD follows count within 2 clocks)
    logic [3:0]  th_q;
    logic [9:0]  r1_q;
    logic [3:0]  hu, te, un;
    logic [6:0]  r2;

    assign r2 = 7'(r1_q % 10'd100);
    assign hu = 4'(r1_q / 10'd100);
    assign te = 4'(r2 / 7'd10);
    assign un = 4'(r2 % 7'd10);

    always_ff @(posedge clk) begin
        if (rst) begin
            th_q <= '0;
            r1_q <= '0;
            bcd  <= '0;
        end else begin
            th_q <= 4'(count / 14'd1000);
            r1_q <= 10'(count % 14'd1000);
            bcd  <= {th_q, hu, te, un};
        end
    end
endmodule
