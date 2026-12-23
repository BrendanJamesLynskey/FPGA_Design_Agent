// bcd_conv: iterative double-dabble. Continuously converts the 14-bit count to
// four BCD digits; bcd follows count 15 clocks after it changes.
module bcd_conv (
    input  logic        clk,
    input  logic        rst,
    input  logic [13:0] bin,
    output logic [15:0] bcd
);
    logic [29:0] sh;      // {bcd[15:0], bin[13:0]}
    logic [3:0]  it;
    logic [15:0] adj;

    always_comb begin
        adj = sh[29:14];
        for (int i = 0; i < 4; i++) begin
            if (adj[4*i +: 4] >= 4'd5) adj[4*i +: 4] = adj[4*i +: 4] + 4'd3;
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            sh  <= '0;
            it  <= 4'd0;
            bcd <= 16'd0;
        end else if (it == 4'd14) begin
            bcd <= sh[29:14];
            sh  <= {16'd0, bin};
            it  <= 4'd0;
        end else begin
            sh <= {adj, sh[13:0]} << 1;
            it <= it + 4'd1;
        end
    end
endmodule
