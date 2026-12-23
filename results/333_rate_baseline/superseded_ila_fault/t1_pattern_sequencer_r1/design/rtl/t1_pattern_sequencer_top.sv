// Board top of the LED pattern sequencer (Nexys A7-100T).
module t1_pattern_sequencer_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 1000000,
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
    logic        rst_n_s;   // active low, synchronous release
    logic        rst;       // active high inside the design
    logic        btn_s;
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [23:0] win_wdata_lo;
    logic [7:0]  unused_wdata_hi;   // window data bits 31:24: no register uses them
    logic [31:0] win_rdata;

    xpm_cdc_async_rst #(
        .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(0)
    ) u_rst_sync (
        .dest_arst(rst_n_s), .dest_clk(CLK100MHZ), .src_arst(CPU_RESETN)
    );

    assign rst = ~rst_n_s;

    // SRC_INPUT_REG=1: BTNC is first captured by a plain register on CLK100MHZ (port path is the
    // flow's false path for the button); the synchroniser's own false path then covers the
    // register-to-first-stage path and is not overridden by the port-level exception.
    xpm_cdc_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(1)
    ) u_btn_sync (
        .dest_out(btn_s), .dest_clk(CLK100MHZ), .src_clk(CLK100MHZ), .src_in(BTNC)
    );

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT),
        .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h50534551),
        .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst),
        .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata({unused_wdata_hi, win_wdata_lo}), .win_rdata(win_rdata)
    );

    pseq_core #(
        .TICK_CYCLES(TICK_CYCLES), .DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)
    ) u_core (
        .clk(CLK100MHZ), .rst(rst), .btn_s(btn_s),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata_lo), .win_rdata(win_rdata), .led(LED)
    );
endmodule
