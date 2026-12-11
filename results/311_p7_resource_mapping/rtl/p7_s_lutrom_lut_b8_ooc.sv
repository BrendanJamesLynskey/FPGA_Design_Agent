// p7_s_lutrom_lut_b8_ooc: kept (DONT_TOUCH) registers on every port, so the timed path is register to register through the design (brief 185 convention).
module p7_s_lutrom_lut_b8_ooc (
    input  logic clk,
    input  logic in_valid,
    input  logic [575:0] in_patch,
    output logic out_valid,
    output logic [183:0] out_acc
);
    (* dont_touch = "true" *) logic iv_q;
    (* dont_touch = "true" *) logic [575:0] ip_q;
    logic ov_w;
    logic [183:0] oa_w;
    (* dont_touch = "true" *) logic ov_q;
    (* dont_touch = "true" *) logic [183:0] oa_q;
    always_ff @(posedge clk) begin
        iv_q <= in_valid; ip_q <= in_patch; ov_q <= ov_w; oa_q <= oa_w;
    end
    assign out_valid = ov_q; assign out_acc = oa_q;
    p7_s_lutrom_lut_b8 u_dut (.clk(clk), .in_valid(iv_q), .in_patch(ip_q), .out_valid(ov_w), .out_acc(oa_w));
endmodule
