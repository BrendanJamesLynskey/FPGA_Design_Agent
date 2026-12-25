// Board top: GT reference clock buffer, power-on reset, supplied JTAG register bus and the register core.
module p1_clkmeter_top #(
    parameter logic [31:0] DESIGN_ID                  = 32'h20910001,
    parameter logic [31:0] GATE_LEN_DEFAULT           = 32'd156250000,
    parameter logic [31:0] GATE_LEN_MIN               = 32'd1000,
    parameter logic [31:0] LED_REF_HALF_PERIOD_CYCLES = 32'd78125000,
    parameter logic [31:0] LED_25M_HALF_PERIOD_CYCLES = 32'd12500000,
    parameter logic [4:0]  POR_HOLD_CYCLES            = 5'd16
) (
    input  logic       refclk_p,
    input  logic       refclk_n,
    input  logic       clk_25m,
    output logic [1:0] led,
    output logic       sfp_tx_disable
);
    // GT reference clock MGTREFCLK0: IBUFDS_GTE4 (ODIV2 = O with HROW_CK_SEL 00) into BUFG_GT. No GT channel.
    logic refclk_o, refclk_odiv2, clk_ref;
    IBUFDS_GTE4 #(.REFCLK_EN_TX_PATH(1'b0), .REFCLK_HROW_CK_SEL(2'b00), .REFCLK_ICNTL_RX(2'b00)) u_ibufds_gt (
        .I(refclk_p), .IB(refclk_n), .CEB(1'b0), .O(refclk_o), .ODIV2(refclk_odiv2));
    BUFG_GT u_bufg_gt (
        .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b000), .I(refclk_odiv2), .O(clk_ref));
    wire _unused_ok = &{1'b0, refclk_o};

    // power-on reset: active high for POR_HOLD_CYCLES clk_ref cycles (reset model reprogram: initial values)
    logic [4:0] por_cnt = 5'd0;
    logic       rst     = 1'b1;
    always_ff @(posedge clk_ref) begin
        if (por_cnt != POR_HOLD_CYCLES) por_cnt <= por_cnt + 5'd1;
        else rst <= 1'b0;
    end

    logic        h_we, h_re;
    logic [11:0] h_addr;
    logic [31:0] h_wdata, h_rdata;

    jtag_bus u_jtag (.clk(clk_ref), .rst(rst), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
                     .h_wdata(h_wdata), .h_rdata(h_rdata));

    p1_clkmeter_core #(
        .DESIGN_ID(DESIGN_ID), .GATE_LEN_DEFAULT(GATE_LEN_DEFAULT), .GATE_LEN_MIN(GATE_LEN_MIN),
        .LED_REF_HALF_PERIOD_CYCLES(LED_REF_HALF_PERIOD_CYCLES),
        .LED_25M_HALF_PERIOD_CYCLES(LED_25M_HALF_PERIOD_CYCLES)
    ) u_core (
        .clk(clk_ref), .rst(rst), .clk_25m(clk_25m), .h_we(h_we), .h_re(h_re), .h_addr(h_addr),
        .h_wdata(h_wdata), .h_rdata(h_rdata), .led(led), .sfp_tx_disable(sfp_tx_disable));
endmodule
