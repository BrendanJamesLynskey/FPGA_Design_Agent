`default_nettype none
// Registered increment stream: library pipeline registers at both ends, the increment between them.
module rstream (
    input  wire        clk,
    input  wire        rst,
    input  wire        in_valid,
    output wire        in_ready,
    input  wire [7:0]  in_data,
    output wire        out_valid,
    input  wire        out_ready,
    output wire [15:0] out_data
);
    wire       a_valid, a_ready;
    wire [7:0] a_data;

    pipe_reg #(.W(8), .N(1)) u_in (
        .aclk(clk), .aresetn(~rst),
        .s_axis_tdata(in_data), .s_axis_tvalid(in_valid), .s_axis_tready(in_ready),
        .s_axis_tlast(1'b0), .s_axis_tkeep(1'b1), .s_axis_tuser(1'b0),
        .m_axis_tdata(a_data), .m_axis_tvalid(a_valid), .m_axis_tready(a_ready),
        .m_axis_tlast(), .m_axis_tkeep(), .m_axis_tuser());

    wire [15:0] sum = {8'h00, a_data} + 16'd1;

    pipe_reg #(.W(16), .N(1)) u_out (
        .aclk(clk), .aresetn(~rst),
        .s_axis_tdata(sum), .s_axis_tvalid(a_valid), .s_axis_tready(a_ready),
        .s_axis_tlast(1'b0), .s_axis_tkeep(2'b11), .s_axis_tuser(1'b0),
        .m_axis_tdata(out_data), .m_axis_tvalid(out_valid), .m_axis_tready(out_ready),
        .m_axis_tlast(), .m_axis_tkeep(), .m_axis_tuser());
endmodule

`default_nettype wire
