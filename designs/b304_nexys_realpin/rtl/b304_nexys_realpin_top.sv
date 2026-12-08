// b304_nexys_realpin_top.sv: Nexys A7-100T board harness for a registered boundary through a real pin (brief 304). The board clock feeds the test shell (UART,
// 115200 baud); an MMCM makes the test clock for the pad loop (m6_core) and is reconfigured at run time over its DRP port by m6_regs, so one bitstream serves a
// whole sweep. One unused Pmod pin (JA1, pin C17, LVCMOS33) is driven by the output buffer of an IOBUF with its tristate input tied low and read back through the
// same buffer's input: fabric -> output buffer -> pad -> input buffer -> fabric. Nothing else drives the pad and no switch is read. The generics set the register
// placement at the pad (IMPL_SEL 0 fabric registers, 1 registers packed into the pad's logic), the length and the build's own MMCM setting (test clock =
// 100 MHz * M / (D * O)), which is also what the tool times. The pad's drive strength and slew rate are set in the build's constraints. DESIGN_ID is "B304".

module b304_nexys_realpin_top #(
    parameter int          CLKS_PER_BIT   = 868,        // 115200 baud at 100 MHz
    parameter int          TIMEOUT_CYCLES = 100_000,    // 1 ms
    parameter int          BLOCK          = 5,          // 5: the pad loop (as reported by the register map)
    parameter int          IMPL_SEL       = 0,          // 0 fabric registers at the pad, 1 registers packed into the pad logic (IOB TRUE)
    parameter int          NCYC           = 1 << 20,
    parameter int          MMCM_M         = 10,         // CLKFBOUT_MULT_F of the build; VCO = 100 MHz * M / D must be 600 to 1200 MHz
    parameter int          MMCM_D         = 1,          // DIVCLK_DIVIDE
    parameter int          MMCM_O         = 5,          // CLKOUT0_DIVIDE
    parameter logic [31:0] BUILD_STAMP    = 32'h0
) (
    input  logic CLK100MHZ,
    input  logic CPU_RESETN,
    input  logic UART_TXD_IN,     // host -> FPGA
    output logic UART_RXD_OUT,    // FPGA -> host
    inout  wire  JA1              // Pmod JA pin 1 (C17), not populated: the loop's pad
);
    logic clk, rst;
    logic clk_t, locked;

    assign clk = CLK100MHZ;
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
    fpga_shell #(.CLKS_PER_BIT(CLKS_PER_BIT), .TIMEOUT_CYCLES(TIMEOUT_CYCLES), .DESIGN_ID(32'h4233_3034),
                 .BUILD_STAMP(BUILD_STAMP)) u_shell (
        .clk(clk), .rst(rst), .uart_rx(UART_TXD_IN), .uart_tx(UART_RXD_OUT),
        .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd), .win_wdata(win_wdata), .win_rdata(win_rdata));

    logic         go_t, gate_t, fclr_t, done;
    logic [31:0]  sig;
    logic [23:0]  nfold, fcnt, errcnt;
    logic [127:0] errmask;
    m6_regs #(.BLOCK(BLOCK), .IMPL_SEL(IMPL_SEL), .NCYC(NCYC), .BUILD_D(MMCM_D), .BUILD_M(MMCM_M), .BUILD_O(MMCM_O)) u_regs (
        .clk(clk), .rst(rst), .win_addr(win_addr), .win_wr(win_wr), .win_rd(win_rd), .win_wdata(win_wdata),
        .win_rdata(win_rdata), .locked(locked),
        .mmcm_rst(mmcm_rst), .mmcm_daddr(mmcm_daddr), .mmcm_den(mmcm_den), .mmcm_dwe(mmcm_dwe), .mmcm_di(mmcm_di),
        .mmcm_do(mmcm_do), .mmcm_drdy(mmcm_drdy),
        .clk_t(clk_t), .go_t(go_t), .gate_t(gate_t), .fclr_t(fclr_t),
        .done(done), .sig(sig), .nfold(nfold), .fcnt(fcnt), .errcnt(errcnt), .errmask(errmask));

    logic pad_o, pad_i;
    m6_core #(.BLOCK(BLOCK), .IMPL_SEL(IMPL_SEL), .NCYC(NCYC)) u_core (
        .clk(clk_t), .rst(rst_t), .go(go_t), .done(done), .sig(sig), .nfold(nfold), .gate(gate_t), .fclr(fclr_t), .fcnt(fcnt),
        .errcnt(errcnt), .errmask(errmask), .pad_o(pad_o), .pad_i(pad_i));

    // the pad: the output buffer always drives (T low), the input buffer reads the pad
    IOBUF u_pad (.I(pad_o), .O(pad_i), .IO(JA1), .T(1'b0));
endmodule
