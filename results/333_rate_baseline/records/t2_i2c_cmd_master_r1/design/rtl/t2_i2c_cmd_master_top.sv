// t2_i2c_cmd_master_top: byte-command I2C master on the ADT7420 bus, driven through the UART test shell.
module t2_i2c_cmd_master_top #(
    parameter int          CLKS_PER_BIT   = 868,
    parameter int          TIMEOUT_CYCLES = 100000000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0,
    parameter int          QUARTER        = 250
) (
    input  logic CLK100MHZ,
    input  logic CPU_RESETN,
    inout  wire  TMP_SCL,
    inout  wire  TMP_SDA,
    input  logic UART_TXD_IN,
    output logic UART_RXD_OUT
);
    // ---- reset: asserts at once, releases synchronised to CLK100MHZ; active high inside ----
    logic rst_n_sync, rst;
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst_sync (
        .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN), .dest_arst(rst_n_sync));
    assign rst = ~rst_n_sync;

    // ---- asynchronous input synchronisers ----
    logic scl_in, sda_in, uart_rx_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sync_scl (
        .src_clk(CLK100MHZ), .src_in(TMP_SCL), .dest_clk(CLK100MHZ), .dest_out(scl_in));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sync_sda (
        .src_clk(CLK100MHZ), .src_in(TMP_SDA), .dest_clk(CLK100MHZ), .dest_out(sda_in));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_sync_rx (
        .src_clk(CLK100MHZ), .src_in(UART_TXD_IN), .dest_clk(CLK100MHZ), .dest_out(uart_rx_s));

    // ---- test shell and register window ----
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h4932434D), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(uart_rx_s), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    logic       cmd_valid, cmd_nack, busy, nack, owned;
    logic [2:0] cmd_op;
    logic [7:0] cmd_data, rxdata;

    i2c_regs #(.QUARTER(QUARTER)) u_regs (
        .clk(CLK100MHZ), .rst(rst),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata),
        .cmd_valid(cmd_valid), .cmd_op(cmd_op), .cmd_data(cmd_data), .cmd_nack(cmd_nack),
        .busy(busy), .nack(nack), .owned(owned), .rxdata(rxdata));

    logic scl_low, sda_low;

    i2c_byte_engine #(.QUARTER(QUARTER)) u_engine (
        .clk(CLK100MHZ), .rst(rst),
        .cmd_valid(cmd_valid), .cmd_op(cmd_op), .cmd_data(cmd_data), .cmd_nack(cmd_nack),
        .scl_in(scl_in), .sda_in(sda_in), .scl_low(scl_low), .sda_low(sda_low),
        .busy(busy), .nack(nack), .owned(owned), .rxdata(rxdata));

    // ---- open drain: data constant 0, driven only when a low is requested, never driven high ----
    // Reading chosen for "releases at once": the drive-low requests are gated with rst_n_sync, the
    // flop output of xpm_cdc_async_rst whose assertion is asynchronous, so both lines are released
    // as soon as CPU_RESETN asserts (not one clock later). The path is a register-to-pad path and
    // takes the two-cycle setup relation of design.xdc.
    assign TMP_SCL = (scl_low && rst_n_sync) ? 1'b0 : 1'bz;
    assign TMP_SDA = (sda_low && rst_n_sync) ? 1'b0 : 1'bz;
endmodule
