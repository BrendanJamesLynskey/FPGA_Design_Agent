// Board top: JTAG register bus, power-up reset generator, clock generator and the register core.
module p4_fir_dsp_top (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        clk_mmcm;
    logic        clk_dp;
    logic        rst = 1'b1;          // held for 16 clk_25 clocks after configuration (reprogram model)
    logic [3:0]  rst_cnt = 4'd0;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    always_ff @(posedge clk_25) begin
        if (rst_cnt == 4'hF) rst <= 1'b0;
        else rst_cnt <= rst_cnt + 4'd1;
    end

    jtag_bus u_jtag (
        .clk    (clk_25),
        .rst    (rst),
        .h_we   (h_we),
        .h_re   (h_re),
        .h_addr (h_addr),
        .h_wdata(h_wdata),
        .h_rdata(h_rdata)
    );

    p4_fir_clk_gen u_clk_gen (.clk_in(clk_25), .clk_mmcm(clk_mmcm));
    BUFG u_bufg (.I(clk_mmcm), .O(clk_dp));

    p4_fir_dsp_core u_core (
        .clk           (clk_25),
        .clk_dp        (clk_dp),
        .h_we          (h_we),
        .h_re          (h_re),
        .h_addr        (h_addr),
        .h_wdata       (h_wdata),
        .h_rdata       (h_rdata),
        .led           (led),
        .sfp_tx_disable(sfp_tx_disable)
    );
endmodule
