// p4_fir_dsp_top: board top of the FIR design (KR260). Only instantiates the clock generator,
// the reset generator, jtag_bus (data/jtag_bus.sv, unchanged) and the register core.
//   clk    = BUFG of clk_25mhz (25 MHz, register bus domain)
//   clk_dp = MMCM from clk_25mhz, 25 MHz x 40 / 4 = 250 MHz (datapath domain)
//   rst / rst_dp: active high; MMCM not locked asserts them asynchronously (xpm_cdc_async_rst), release
//   is synchronous per domain and then held for 15 more clocks by a start counter.
module p4_fir_dsp_top #(
    parameter logic [31:0] DESIGN_ID = 32'h20940001
) (
    input  logic       clk_25mhz,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    logic        clk, clk_dp, clk_dp_raw, clkfb, locked;
    logic        arst, rst_clk_a, rst_dp_a, rst, rst_dp;
    logic [3:0]  cnt_c, cnt_d;
    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    BUFG u_bufg (.I(clk_25mhz), .O(clk));

    MMCME4_BASE #(
        .CLKIN1_PERIOD    (40.0),
        .CLKFBOUT_MULT_F  (40.0),
        .CLKOUT0_DIVIDE_F (4.0),
        .DIVCLK_DIVIDE    (1),
        .STARTUP_WAIT     ("FALSE")
    ) u_mmcm (
        .CLKIN1   (clk_25mhz),
        .CLKFBIN  (clkfb),
        .RST      (1'b0),
        .PWRDWN   (1'b0),
        .CLKOUT0  (clk_dp_raw),
        .CLKFBOUT (clkfb),
        .LOCKED   (locked)
    );
    BUFG u_bufg_dp (.I(clk_dp_raw), .O(clk_dp));

    assign arst = ~locked;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_clk (
        .src_arst(arst), .dest_clk(clk), .dest_arst(rst_clk_a));
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_dp (
        .src_arst(arst), .dest_clk(clk_dp), .dest_arst(rst_dp_a));

    always_ff @(posedge clk) begin
        if (rst_clk_a)           cnt_c <= 4'd0;
        else if (cnt_c != 4'hF)  cnt_c <= cnt_c + 4'd1;
        rst <= rst_clk_a | (cnt_c != 4'hF);
    end
    always_ff @(posedge clk_dp) begin
        if (rst_dp_a)            cnt_d <= 4'd0;
        else if (cnt_d != 4'hF)  cnt_d <= cnt_d + 4'd1;
        rst_dp <= rst_dp_a | (cnt_d != 4'hF);
    end

    jtag_bus u_jtag_bus (
        .clk     (clk),
        .rst     (rst),
        .h_we    (h_we),
        .h_re    (h_re),
        .h_addr  (h_addr),
        .h_wdata (h_wdata),
        .h_rdata (h_rdata)
    );

    p4_fir_dsp_core #(.DESIGN_ID(DESIGN_ID)) u_core (
        .clk            (clk),
        .rst            (rst),
        .clk_dp         (clk_dp),
        .rst_dp         (rst_dp),
        .locked         (locked),
        .h_we           (h_we),
        .h_re           (h_re),
        .h_addr         (h_addr),
        .h_wdata        (h_wdata),
        .h_rdata        (h_rdata),
        .led            (led),
        .sfp_tx_disable (sfp_tx_disable)
    );
endmodule
