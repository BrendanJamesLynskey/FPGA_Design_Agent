// b295_nexys_hot_top.sv: Nexys A7-100T board harness for the hot timing-margin sweep (brief 295): brief 294's harness (b294_nexys_margin_top) with an
// on-chip heater, a second MMCM with a fixed output for it, and the heater's control register (m5_regs, m5_heat_ctl, m5_heater).
// Nexys A7-100T board harness for the timing-margin sweep (brief 294). The board clock feeds the test shell (UART,
// 115200 baud); an MMCM makes the test clock for one circuit (m4_core) and is reconfigured at run time over its DRP by m5_regs, so one bitstream
// serves a whole sweep. The generics set the circuit (BLOCK 2: 128-bit adder, BLOCK 0: adc_histogram), its length and the build's own MMCM
// setting (test clock = 100 MHz * M / (D * O)), which is also what the tool times. DESIGN_ID is "B295".

module b295_nexys_hot_top #(
    parameter int          CLKS_PER_BIT   = 868,        // 115200 baud at 100 MHz
    parameter int          TIMEOUT_CYCLES = 100_000,    // 1 ms
    parameter int          BLOCK          = 2,          // 2 128-bit adder, 0 adc_histogram
    parameter int          IMPL_SEL       = 0,          // adc: 0 dist_ram, 1 bram
    parameter int          NCYC           = 1 << 22,
    parameter int          MMCM_M         = 10,         // CLKFBOUT_MULT_F of the build; VCO = 100 MHz * M / D must be 600 to 1200 MHz
    parameter int          MMCM_D         = 1,          // DIVCLK_DIVIDE
    parameter int          MMCM_O         = 4,          // CLKOUT0_DIVIDE
    parameter int          HEAT_BANKS     = 16,         // heater banks (m5_regs and m5_heat_ctl are written for 16)
    parameter int          HEAT_BITS      = 2048,       // flip-flops per bank
    parameter logic [31:0] BUILD_STAMP    = 32'h0
) (
    input  logic CLK100MHZ,
    input  logic CPU_RESETN,
    input  logic UART_TXD_IN,     // host -> FPGA
    output logic UART_RXD_OUT     // FPGA -> host
);
    logic clk, rst;
    logic clk_t, locked;

    BUFG u_bg_sys (.I(CLK100MHZ), .O(clk));    // explicit: with the 16 heater clock buffers placed, Vivado left the 100 MHz board clock on fabric routing (amendment 3)
    reset_sync u_rst (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

    // ---- the test clock: an MMCM with its DRP port
    logic        fb, c0, mmcm_rst, mmcm_den, mmcm_dwe, mmcm_drdy;
    logic [6:0]  mmcm_daddr;
    logic [15:0] mmcm_di, mmcm_do;
    MMCME2_ADV #(.CLKIN1_PERIOD(10.0), .CLKFBOUT_MULT_F(MMCM_M * 1.0), .DIVCLK_DIVIDE(MMCM_D),
                 .CLKOUT0_DIVIDE_F(MMCM_O * 1.0)) u_mmcm (
        .CLKIN1(CLK100MHZ), .CLKIN2(1'b0), .CLKINSEL(1'b1), .CLKFBIN(fb), .CLKFBOUT(fb), .CLKOUT0(c0), .LOCKED(locked),
        .RST(mmcm_rst), .PWRDWN(1'b0),
        .DCLK(clk), .DADDR(mmcm_daddr), .DEN(mmcm_den), .DWE(mmcm_dwe), .DI(mmcm_di), .DO(mmcm_do), .DRDY(mmcm_drdy),
        .PSCLK(1'b0), .PSEN(1'b0), .PSINCDEC(1'b0), .PSDONE(),
        .CLKFBOUTB(), .CLKFBSTOPPED(), .CLKINSTOPPED(), .CLKOUT0B(), .CLKOUT1(), .CLKOUT1B(), .CLKOUT2(), .CLKOUT2B(), .CLKOUT3(),
        .CLKOUT3B(), .CLKOUT4(), .CLKOUT5(), .CLKOUT6());
    BUFG u_bg (.I(c0), .O(clk_t));

    // the test domain's reset: asserted by the button or while the MMCM is not locked, released synchronously to clk_t
    // (each asynchronous input through its own synchroniser with no logic before it, then combined in a flop)
    logic rst_t, rst_t_btn, rst_t_lk;
    reset_sync u_rst_t_btn (.clk(clk_t), .rst_n_async(CPU_RESETN), .rst(rst_t_btn));
    reset_sync u_rst_t_lk  (.clk(clk_t), .rst_n_async(locked), .rst(rst_t_lk));
    always_ff @(posedge clk_t) rst_t <= rst_t_btn || rst_t_lk;

    // ---- shell and registers
    logic [6:0]  win_addr;
    logic        win_wr, win_rd;
    logic [31:0] win_wdata, win_rdata;
    fpga_shell #(.CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES), .DESIGN_ID(32'h4232_3935),
                 .BUILD_STAMP(BUILD_STAMP)) u_shell (
        .clk(clk), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd), .win_wdata(win_wdata), .win_rdata(win_rdata));

    logic         go_t, gate_t, fclr_t, done;
    logic [31:0]  sig;
    logic [23:0]  nfold, fcnt, errcnt;
    logic [127:0] errmask;
    logic [HEAT_BANKS-1:0] heat_en;
    m5_regs #(.BLOCK(BLOCK), .IMPL_SEL(IMPL_SEL), .NCYC(NCYC), .BUILD_D(MMCM_D), .BUILD_M(MMCM_M), .BUILD_O(MMCM_O),
              .NB(HEAT_BANKS), .HW(HEAT_BITS)) u_regs (
        .clk(clk), .rst(rst), .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd), .win_wdata(win_wdata),
        .win_rdata(win_rdata), .locked(locked),
        .mmcm_rst(mmcm_rst), .mmcm_daddr(mmcm_daddr), .mmcm_den(mmcm_den), .mmcm_dwe(mmcm_dwe), .mmcm_di(mmcm_di),
        .mmcm_do(mmcm_do), .mmcm_drdy(mmcm_drdy),
        .clk_t(clk_t), .go_t(go_t), .gate_t(gate_t), .fclr_t(fclr_t),
        .done(done), .sig(sig), .nfold(nfold), .fcnt(fcnt), .errcnt(errcnt), .errmask(errmask), .heat_en(heat_en));

    m4_core #(.BLOCK(BLOCK), .IMPL_SEL(IMPL_SEL), .NCYC(NCYC)) u_core (
        .clk(clk_t), .rst(rst_t), .go(go_t), .done(done), .sig(sig), .nfold(nfold), .gate(gate_t), .fclr(fclr_t), .fcnt(fcnt),
        .errcnt(errcnt), .errmask(errmask));

    // ---- the heater: a fixed 400 MHz clock (VCO 800 MHz) from a second MMCM, the bank enables crossed into it, registered, and the banks
    logic fbh, ch0, locked_h;
    MMCME2_ADV #(.CLKIN1_PERIOD(10.0), .CLKFBOUT_MULT_F(8.0), .DIVCLK_DIVIDE(1), .CLKOUT0_DIVIDE_F(2.0)) u_mmcm_h (
        .CLKIN1(CLK100MHZ), .CLKIN2(1'b0), .CLKINSEL(1'b1), .CLKFBIN(fbh), .CLKFBOUT(fbh), .CLKOUT0(ch0), .LOCKED(locked_h),
        .RST(1'b0), .PWRDWN(1'b0),
        .DCLK(clk), .DADDR(7'd0), .DEN(1'b0), .DWE(1'b0), .DI(16'd0), .DO(), .DRDY(),
        .PSCLK(1'b0), .PSEN(1'b0), .PSINCDEC(1'b0), .PSDONE(),
        .CLKFBOUTB(), .CLKFBSTOPPED(), .CLKINSTOPPED(), .CLKOUT0B(), .CLKOUT1(), .CLKOUT1B(), .CLKOUT2(), .CLKOUT2B(), .CLKOUT3(),
        .CLKOUT3B(), .CLKOUT4(), .CLKOUT5(), .CLKOUT6());
    logic [HEAT_BANKS-1:0] heat_en_h_s, heat_en_h;
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(HEAT_BANKS)) u_heat_x (
        .src_clk(clk), .src_in(heat_en), .dest_clk(ch0), .dest_out(heat_en_h_s));
    logic locked_hs;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_heat_lk (.src_clk(1'b0), .src_in(locked_h), .dest_clk(ch0), .dest_out(locked_hs));
    always_ff @(posedge ch0) heat_en_h <= locked_hs ? heat_en_h_s : '0;
    m5_heater #(.NB(HEAT_BANKS), .W(HEAT_BITS)) u_heater (.clk_h(ch0), .en_h(heat_en_h));
endmodule
