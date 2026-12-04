// Brief 274 fixture (a): the output register is on a BUFGCE-gated clock. The gate is open when en_q is high.
module gated_out (
    input  logic        clk,
    input  logic        en,
    input  logic [15:0] a,
    input  logic [15:0] b,
    output logic [15:0] y
);
    logic        en_q;
    logic [15:0] a_q, b_q, s_q;
    logic        gclk;
    always_ff @(posedge clk) begin
        en_q <= en;
        a_q  <= a;
        b_q  <= b;
        s_q  <= a_q + b_q;
    end
    BUFGCE u_gate (.I(clk), .CE(en_q), .O(gclk));
    always_ff @(posedge gclk) y <= s_q;
endmodule
