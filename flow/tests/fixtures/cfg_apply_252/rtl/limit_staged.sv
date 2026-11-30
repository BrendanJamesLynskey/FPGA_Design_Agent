// limit_staged: the working limit register loads from the arriving configuration value only at the start of a frame, so one frame is judged against one limit.
module limit_staged (
    input  logic        clk,
    input  logic        rst,
    input  logic        frame_start,
    input  logic [15:0] cfg_limit,
    output logic [15:0] limit_q
);
    always_ff @(posedge clk) begin
        if (rst) limit_q <= 16'd0;
        else if (frame_start) limit_q <= cfg_limit;
    end
endmodule
