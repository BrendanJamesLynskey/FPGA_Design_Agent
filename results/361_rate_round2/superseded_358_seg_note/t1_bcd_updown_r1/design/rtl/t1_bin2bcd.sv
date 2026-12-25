// Continuous sequential binary -> 4-digit BCD (double dabble), one pass of 15 clocks.
// bcd follows bin within 16 clocks of a change; it is always a complete result.
module t1_bin2bcd (
    input  logic        clk,
    input  logic        rst,
    input  logic [13:0] bin,
    output logic [15:0] bcd
);
    logic [29:0] sh;
    logic [3:0]  cnt;

    logic [15:0] adj;
    logic [29:0] nxt;

    always_comb begin
        for (int i = 0; i < 4; i++) begin
            adj[i*4 +: 4] = (sh[14 + i*4 +: 4] >= 4'd5) ? (sh[14 + i*4 +: 4] + 4'd3)
                                                       : sh[14 + i*4 +: 4];
        end
        nxt = {adj, sh[13:0]} << 1;
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            sh  <= '0;
            cnt <= '0;
            bcd <= '0;
        end else if (cnt == 4'd0) begin
            sh  <= {16'd0, bin};
            cnt <= 4'd1;
        end else begin
            sh  <= nxt;
            if (cnt == 4'd14) begin
                cnt <= 4'd0;
                bcd <= nxt[29:14];
            end else begin
                cnt <= cnt + 4'd1;
            end
        end
    end
endmodule
