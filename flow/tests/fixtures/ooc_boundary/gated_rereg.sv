// Brief 274 fixture (b): as (a), and the output is re-registered on the free-running clock, so no gated-to-ungated path leaves the block.
module gated_rereg (
    input  logic        clk,
    input  logic        en,
    input  logic [15:0] a,
    input  logic [15:0] b,
    output logic [15:0] y
);
    logic        en_q;
    logic [15:0] a_q, b_q, s_q, g_q;
    logic        gclk;
    always_ff @(posedge clk) begin
        en_q <= en;
        a_q  <= a;
        b_q  <= b;
        s_q  <= a_q + b_q;
        y    <= g_q;
    end
    BUFGCE u_gate (.I(clk), .CE(en_q), .O(gclk));
    always_ff @(posedge gclk) g_q <= s_q;
endmodule
