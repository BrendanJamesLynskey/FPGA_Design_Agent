// p7_s_uraminit_lut_b1_ooc: kept (DONT_TOUCH) registers on every port, so the timed path is register to register through the design (brief 185 convention).
module p7_s_uraminit_lut_b1_ooc (
    input  logic clk,
    input  logic in_valid,
    input  logic [71:0] in_patch,
    input  logic w_we,
    input  logic [2:0] w_addr,
    input  logic [0:0] w_data,
    output logic out_valid,
    output logic [63:0] out_acc
);
    (* dont_touch = "true" *) logic iv_q;
    (* dont_touch = "true" *) logic [71:0] ip_q;
    (* dont_touch = "true" *) logic we_q;
    (* dont_touch = "true" *) logic [2:0] wa_q;
    (* dont_touch = "true" *) logic [0:0] wd_q;
    logic ov_w;
    logic [63:0] oa_w;
    (* dont_touch = "true" *) logic ov_q;
    (* dont_touch = "true" *) logic [63:0] oa_q;
    always_ff @(posedge clk) begin
        iv_q <= in_valid; ip_q <= in_patch; ov_q <= ov_w; oa_q <= oa_w;
        we_q <= w_we; wa_q <= w_addr; wd_q <= w_data;
    end
    assign out_valid = ov_q; assign out_acc = oa_q;
    p7_s_uraminit_lut_b1 u_dut (.clk(clk), .in_valid(iv_q), .in_patch(ip_q), .w_we(we_q), .w_addr(wa_q), .w_data(wd_q), .out_valid(ov_w), .out_acc(oa_w));
endmodule
