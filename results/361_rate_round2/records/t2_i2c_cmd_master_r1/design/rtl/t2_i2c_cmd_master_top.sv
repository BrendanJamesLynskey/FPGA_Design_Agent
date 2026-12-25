// Board top: byte-command I2C master on the ADT7420 bus, reached through the UART test shell.
module t2_i2c_cmd_master_top #(
    parameter int          CLKS_PER_BIT   = 868,
    // shell link only. The spec lists 0, which the shell cannot elaborate (zero-width counter);
    // 100000 (1 ms) is the shell's own default and never touches the I2C behaviour.
    parameter int          TIMEOUT_CYCLES = 100000,
    parameter logic [31:0] BUILD_STAMP    = 32'h0,
    parameter int          QUARTER        = 250       // design's own: SCL quarter period in clocks
) (
    input  logic CLK100MHZ,
    input  logic CPU_RESETN,
    input  logic UART_TXD_IN,
    output logic UART_RXD_OUT,
    inout  wire  TMP_SCL,
    inout  wire  TMP_SDA
);
    logic rst_n, rst;

    // asynchronous assert, synchronous release; active low in and out, inverted once here
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_arst(rst_n), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = ~rst_n;

    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    logic        shell_tx;

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h4932434D), .BUILD_STAMP(BUILD_STAMP)   // "I2CM"
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(shell_tx),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // The line idles high while reset is held (the shell's tx register is unknown before its first clock).
    assign UART_RXD_OUT = shell_tx | rst;

    logic        cmd_valid, busy, nack, owned, scl_lo, sda_lo, scl_in, sda_in;
    logic [16:0] cmd_data;
    logic [7:0]  rxdata;

    i2c_regs #(.QUARTER(QUARTER)) u_regs (
        .clk(CLK100MHZ), .rst(rst), .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata), .cmd_valid(cmd_valid), .cmd_data(cmd_data),
        .st_busy(busy), .st_nack(nack), .st_owned(owned), .rxdata(rxdata));

    i2c_master #(.QUARTER(QUARTER)) u_master (
        .clk(CLK100MHZ), .rst(rst), .cmd_valid(cmd_valid), .cmd_data(cmd_data),
        .scl_in(scl_in), .sda_in(sda_in), .scl_lo(scl_lo), .sda_lo(sda_lo),
        .busy(busy), .nack(nack), .owned(owned), .rxdata(rxdata));

    // Open-drain pads: drive low or release, never drive high. The reset gates the enable so a
    // reset releases both lines at once, without a clock edge.
    assign TMP_SCL = (scl_lo && !rst) ? 1'b0 : 1'bz;
    assign TMP_SDA = (sda_lo && !rst) ? 1'b0 : 1'bz;

    i2c_io u_io (
        .clk(CLK100MHZ), .scl_pad(TMP_SCL), .sda_pad(TMP_SDA), .scl_in(scl_in), .sda_in(sda_in));
endmodule
