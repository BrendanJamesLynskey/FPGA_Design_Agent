// Thin top: MMCM, reset generator, USR_ACCESSE2, jtag_bus, core.
module p3_crc_engine_top #(
    parameter logic [31:0] DESIGN_ID = 32'd546504705,
    parameter int TAIL_LEN_BITS = 2,
    parameter int HEARTBEAT_DIV_BITS = 26,
    parameter int RESET_HOLD_CYCLES = 16
) (
    input  logic       clk_25,
    output logic [1:0] led,
    output logic       sfp_tx_disable,
    // Spec-declared core-side ports, kept on the top (FDA-CON-8). The clock and the
    // register bus are generated internally (MMCM, jtag_bus), so these inputs are unused;
    // h_rdata mirrors the core.
    /* verilator lint_off UNUSEDSIGNAL */
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    input  logic [31:0] build_word,
    /* verilator lint_on UNUSEDSIGNAL */
    output logic [31:0] h_rdata
);
    logic clk_mmcm, clk_fb, clk_g, locked, locked_s;

    // 25 MHz x 50 = 1250 MHz VCO, /8 = 156.25 MHz
    MMCME4_BASE #(.CLKIN1_PERIOD(40.0), .DIVCLK_DIVIDE(1), .CLKFBOUT_MULT_F(50.0), .CLKOUT0_DIVIDE_F(8.0)) u_mmcm (
        .CLKIN1(clk_25), .CLKFBIN(clk_fb), .RST(1'b0), .PWRDWN(1'b0),
        .CLKOUT0(clk_mmcm), .CLKFBOUT(clk_fb), .LOCKED(locked));
    BUFG u_bufg (.I(clk_mmcm), .O(clk_g));

    xpm_cdc_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_lock (
        .src_clk(clk_25), .src_in(locked), .dest_clk(clk_g), .dest_out(locked_s));

    // Reset generator: rst_g high until locked, then RESET_HOLD_CYCLES clocks.
    logic rst_g = 1'b1;
    logic [$clog2(RESET_HOLD_CYCLES+1)-1:0] hold = '0;
    always_ff @(posedge clk_g) begin
        if (!locked_s) begin
            hold  <= '0;
            rst_g <= 1'b1;
        end else if (hold == RESET_HOLD_CYCLES[$clog2(RESET_HOLD_CYCLES+1)-1:0]) begin
            rst_g <= 1'b0;
        end else begin
            hold <= hold + 1'b1;
        end
    end

    logic [31:0] usr_word;
    /* verilator lint_off PINCONNECTEMPTY */
    USR_ACCESSE2 u_usr (.DATA(usr_word), .DATAVALID(), .CFGCLK());
    /* verilator lint_on PINCONNECTEMPTY */

    logic        b_we, b_re;
    logic [11:0] b_addr;
    logic [31:0] b_wdata, b_rdata;
    jtag_bus u_jtag (.clk(clk_g), .rst(rst_g), .h_we(b_we), .h_re(b_re), .h_addr(b_addr),
                     .h_wdata(b_wdata), .h_rdata(b_rdata));

    logic [1:0] core_led;
    p3_crc_engine_core #(.DESIGN_ID(DESIGN_ID), .TAIL_LEN_BITS(TAIL_LEN_BITS),
                         .HEARTBEAT_DIV_BITS(HEARTBEAT_DIV_BITS)) u_core (
        .clk(clk_g), .rst(rst_g), .h_we(b_we), .h_re(b_re), .h_addr(b_addr), .h_wdata(b_wdata),
        .h_rdata(b_rdata), .build_word(usr_word), .led(core_led), .sfp_tx_disable(sfp_tx_disable));

    assign h_rdata = b_rdata;
    assign led = {locked_s, core_led[0]};

    /* verilator lint_off UNUSEDSIGNAL */
    logic unused_ok;
    assign unused_ok = core_led[1];
    /* verilator lint_on UNUSEDSIGNAL */
endmodule
