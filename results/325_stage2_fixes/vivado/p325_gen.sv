// Brief 325: a BUFG_GT (and its IBUFDS_GTE4) in a labelled generate block of the top, as 324's p5 r3 wrote them. One probe of the names Vivado gives them.
module p325_gen (input logic clk, input logic gt_p, input logic gt_n, input logic d, output logic q);
    logic gt_ref, clk_rd;
    generate
        if (1) begin : u_clk_rd_buf
            IBUFDS_GTE4 u_ibuf (.I(gt_p), .IB(gt_n), .O(gt_ref), .CEB(1'b0), .ODIV2());
            BUFG_GT u_bufg_gt (.I(gt_ref), .O(clk_rd), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000));
        end
    endgenerate
    always_ff @(posedge clk_rd) q <= d;
endmodule
