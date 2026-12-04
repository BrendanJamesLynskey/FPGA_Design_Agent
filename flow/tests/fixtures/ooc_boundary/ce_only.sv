// Brief 274 fixture (c): the same function with clock enables only, no clock gating.
module ce_only (
    input  logic        clk,
    input  logic        en,
    input  logic [15:0] a,
    input  logic [15:0] b,
    output logic [15:0] y
);
    logic        en_q;
    logic [15:0] a_q, b_q, s_q;
    always_ff @(posedge clk) begin
        en_q <= en;
        a_q  <= a;
        b_q  <= b;
        s_q  <= a_q + b_q;
        if (en_q) y <= s_q;
    end
endmodule
