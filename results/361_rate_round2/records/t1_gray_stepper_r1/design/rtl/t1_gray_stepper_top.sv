// t1_gray_stepper_top.sv: board top of the Gray-code stepper.
module t1_gray_stepper_top #(
    parameter int          CLKS_PER_BIT    = 868,
    parameter int          TIMEOUT_CYCLES  = 1000000,
    parameter logic [31:0] BUILD_STAMP     = 32'h0,
    parameter int          DEBOUNCE_CYCLES = 1000000,
    parameter int          TICK_CYCLES     = 100000
) (
    input  logic        CLK100MHZ,
    input  logic        CPU_RESETN,
    input  logic        BTNU,
    input  logic [15:0] SW,
    output logic [15:0] LED,
    input  logic        UART_TXD_IN,
    output logic        UART_RXD_OUT
);
    logic        rst, btn_s, dir_s, press;
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    logic [15:0] led_core;

    // Reset enters active low; inverted once here, active high inside.
    xpm_cdc_async_rst #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst (
        .dest_arst(rst), .dest_clk(CLK100MHZ), .src_arst(~CPU_RESETN));

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_btn_sync (
        .dest_out(btn_s), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(BTNU));

    xpm_cdc_single #(.DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0)) u_dir_sync (
        .dest_out(dir_s), .dest_clk(CLK100MHZ), .src_clk(1'b0), .src_in(SW[15]));

    debounce #(.DEBOUNCE_CYCLES(DEBOUNCE_CYCLES)) u_deb (
        .clk(CLK100MHZ), .rst(rst), .level(btn_s), .press(press));

    stepper_core #(.TICK_CYCLES(TICK_CYCLES)) u_core (
        .clk(CLK100MHZ), .rst(rst), .press(press), .dir_down(dir_s),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd), .win_wdata(win_wdata),
        .win_rdata(win_rdata), .led(led_core));

    // CPU_RESETN is asynchronous: the LEDs go dark at once while rst is asserted
    // (rst asserts asynchronously; the registers clear on the next clock).
    // SW[14:0] are not used; they are ANDed with 0 on LED[14:10] so every port bit is referenced.
    assign LED = rst ? 16'd0
               : {led_core[15], led_core[14:10] & {5{1'b0 & (|SW[14:0])}}, led_core[9:0]};

    fpga_shell #(
        .CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES),
        .DESIGN_ID(32'h47524159), .BUILD_STAMP(BUILD_STAMP)
    ) u_shell (
        .clk(CLK100MHZ), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd),
        .win_wdata(win_wdata), .win_rdata(win_rdata));
endmodule
