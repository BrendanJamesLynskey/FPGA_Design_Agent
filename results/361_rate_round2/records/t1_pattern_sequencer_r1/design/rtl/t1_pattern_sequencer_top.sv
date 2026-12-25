// Board top of the LED pattern sequencer (Nexys A7-100T).
module t1_pattern_sequencer_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 100_000,   // shell's own default; passed to the shell only
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 1000000,
    parameter int          TICK_CYCLES     = 100000
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNC,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    logic        rst_n_sync;
    logic        rst;
    logic        btn_sync;
    logic        press;
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;

    // CPU_RESETN: asynchronous assert, synchronous release (active-high reset inside, inverted once here)
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)) u_rst (
        .dest_arst(rst_n_sync), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN));
    assign rst = !rst_n_sync;

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_btn_sync (
        .dest_out(btn_sync), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(BTNC));

    pseq_debounce #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_btn (
        .clk(CLK100MHZ), .rst(rst), .din(btn_sync), .press(press));

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h50534551), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));

    // window data bits 31:24 are not used by any register (ENTRY bits 31:24 read 0)
    wire unused_wdata_hi = &{1'b0, win_wdata[31:24]};

    pseq_core #(.TICK_CYCLES(TICK_CYCLES)) u_seq (
        .clk(CLK100MHZ), .rst(rst), .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata[23:0]), .win_rdata(win_rdata), .press(press), .led(LED));
endmodule
