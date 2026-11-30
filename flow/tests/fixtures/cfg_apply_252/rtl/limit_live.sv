// limit_live: the working limit register follows the arriving configuration value on every clock, so a value that arrives in the middle of a frame is used for the rest of that frame
// (brief 252's seeded fault: the limit changes mid-frame). STD-CDC-03 flags it when the crossing declares frame_boundary and this is the RTL.
module limit_live (
    input  logic        clk,
    input  logic        rst,
    input  logic        frame_start,
    input  logic [15:0] cfg_limit,
    output logic [15:0] limit_q
);
    always_ff @(posedge clk) begin
        if (rst) limit_q <= 16'd0;
        else limit_q <= cfg_limit;
    end
endmodule
