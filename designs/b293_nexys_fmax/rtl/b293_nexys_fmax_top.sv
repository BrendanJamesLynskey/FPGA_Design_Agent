// b293_nexys_fmax_top.sv: Nexys A7-100T board harness for the IP-library Fmax validation (brief 293). The board clock feeds
// the test shell (UART, 115200 baud); an MMCM makes the test clock for one library block and its stimulus (nv_core); the
// registers and the crossings are nv_regs. One build per row and clock: the generics set the block, its variant and the
// MMCM's multiplier and divider (test clock = 100 MHz * MMCM_M / MMCM_O, DIVCLK_DIVIDE 1). DESIGN_ID is "B293".

module b293_nexys_fmax_top #(
    parameter int          CLKS_PER_BIT   = 868,        // 115200 baud at 100 MHz
    parameter int          TIMEOUT_CYCLES = 100_000,    // 1 ms
    parameter int          BLOCK          = 0,          // 0 adc_histogram, 1 ipv4_udp_tx
    parameter int          IMPL_SEL       = 0,          // adc: 0 dist_ram, 1 bram; udp_tx: 0 bram, 1 lutram
    parameter int          MAX_PAYLOAD    = 1472,       // udp_tx buffer size
    parameter int          NCYC           = 1 << 21,
    parameter int          MMCM_M         = 9,          // CLKFBOUT_MULT_F; VCO = 100 MHz * M must be 600 to 1200 MHz
    parameter int          MMCM_O         = 5,          // CLKOUT0_DIVIDE_F
    parameter logic [31:0] BUILD_STAMP    = 32'h0
) (
    input  logic CLK100MHZ,
    input  logic CPU_RESETN,
    input  logic UART_TXD_IN,     // host -> FPGA
    output logic UART_RXD_OUT     // FPGA -> host
);
    logic clk, rst;
    logic clk_t, locked;

    assign clk = CLK100MHZ;
    reset_sync u_rst (.clk(clk), .rst_n_async(CPU_RESETN), .rst(rst));

    // ---- the test clock
    logic fb, c0;
    MMCME2_BASE #(.CLKIN1_PERIOD(10.0), .CLKFBOUT_MULT_F(MMCM_M * 1.0), .DIVCLK_DIVIDE(1),
                  .CLKOUT0_DIVIDE_F(MMCM_O * 1.0)) u_mmcm (
        .CLKIN1(CLK100MHZ), .CLKFBIN(fb), .CLKFBOUT(fb), .CLKOUT0(c0), .LOCKED(locked), .RST(1'b0), .PWRDWN(1'b0),
        .CLKFBOUTB(), .CLKOUT0B(), .CLKOUT1(), .CLKOUT1B(), .CLKOUT2(), .CLKOUT2B(), .CLKOUT3(), .CLKOUT3B(),
        .CLKOUT4(), .CLKOUT5(), .CLKOUT6());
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
    fpga_shell #(.CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES), .DESIGN_ID(32'h4232_3933),
                 .BUILD_STAMP(BUILD_STAMP)) u_shell (
        .clk(clk), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd), .win_wdata(win_wdata), .win_rdata(win_rdata));

    logic        go_t, gate_t, fclr_t, done;
    logic [31:0] sig;
    logic [23:0] nfold, fcnt;
    nv_regs #(.BLOCK(BLOCK), .IMPL_SEL(IMPL_SEL), .MMCM_M(MMCM_M), .MMCM_O(MMCM_O), .NCYC(NCYC)) u_regs (
        .clk(clk), .rst(rst), .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd), .win_wdata(win_wdata),
        .win_rdata(win_rdata), .locked(locked), .clk_t(clk_t), .go_t(go_t), .gate_t(gate_t), .fclr_t(fclr_t),
        .done(done), .sig(sig), .nfold(nfold), .fcnt(fcnt));

    nv_core #(.BLOCK(BLOCK), .IMPL_SEL(IMPL_SEL), .MAX_PAYLOAD(MAX_PAYLOAD), .NCYC(NCYC)) u_core (
        .clk(clk_t), .rst(rst_t), .go(go_t), .done(done), .sig(sig), .nfold(nfold), .gate(gate_t), .fclr(fclr_t), .fcnt(fcnt));
endmodule
