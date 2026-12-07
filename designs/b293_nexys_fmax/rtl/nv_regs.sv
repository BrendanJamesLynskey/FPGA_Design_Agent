// nv_regs.sv: the harness's registers in the test shell's window (offsets from 0x80), on the 100 MHz board clock, and the
// crossings to and from the test clock (brief 293). Levels cross through xpm_cdc_single; the result words (signature, word
// count, edge count) cross as one quasi-static array through xpm_cdc_array_single and are read only after `done` or after
// the frequency measurement ended, when they have not changed for far longer than the two synchroniser clocks.
//
//   0x00 CTRL    W: [0] go (level: the test runs while it is 1; write 0 to arm the next start), [1] start a frequency measurement
//                R: [0] go, [1] frequency measurement running
//   0x01 STATUS  R: [0] done (test clock domain, synchronised), [1] MMCM locked (synchronised), [2] frequency measurement running
//   0x02 SIG     R: the signature (valid when done)
//   0x03 NFOLD   R: [23:0] words folded into the signature (valid when done)
//   0x04 FCNT    R: [23:0] test-clock edges counted during the last measurement (100000 board clocks = 1 ms), so kHz
//   0x05 CFG0    R: [31:24] BLOCK, [23:16] IMPL_SEL, [15:8] MMCM multiplier, [7:0] MMCM output divider
//   0x06 CFG1    R: expected test clock in kHz (from the multiplier and divider)
//   0x07 CFG2    R: NCYC
//   other        R: 0

module nv_regs #(
    parameter int BLOCK    = 0,
    parameter int IMPL_SEL = 0,
    parameter int MMCM_M   = 9,
    parameter int MMCM_O   = 5,
    parameter int NCYC     = 1 << 21
) (
    input  logic        clk,           // board clock, 100 MHz
    input  logic        rst,
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    input  logic [31:0] win_wdata,
    output logic [31:0] win_rdata,
    input  logic        locked,        // from the MMCM (asynchronous to clk)
    // test clock side
    input  logic        clk_t,
    output logic        go_t,
    output logic        gate_t,
    output logic        fclr_t,
    input  logic        done,          // clk_t domain
    input  logic [31:0] sig,
    input  logic [23:0] nfold,
    input  logic [23:0] fcnt
);
    localparam int GATE_CLKS = 100_000;                          // 1 ms of the 100 MHz board clock
    localparam int KHZ       = (100_000 * MMCM_M) / MMCM_O;      // 100 MHz * M / O, in kHz (DIVCLK_DIVIDE is 1)

    logic go, fstart, fbusy, gate, fclr;
    logic [1:0]  fst;
    logic [16:0] fcount;

    always_ff @(posedge clk) begin
        if (rst) begin
            go <= 1'b0; fbusy <= 1'b0; gate <= 1'b0; fclr <= 1'b0; fst <= 2'd0; fcount <= '0;
        end else begin
            if (win_wr && win_addr == 7'h00) begin
                go <= win_wdata[0];
                if (win_wdata[1] && !fbusy) begin fbusy <= 1'b1; fst <= 2'd1; fcount <= '0; fclr <= 1'b1; end
            end
            if (fbusy) begin
                fcount <= fcount + 17'd1;
                case (fst)
                    2'd1: if (fcount == 17'd31) begin fst <= 2'd2; fcount <= '0; fclr <= 1'b0; gate <= 1'b1; end
                    2'd2: if (fcount == 17'(GATE_CLKS - 1)) begin fst <= 2'd3; fcount <= '0; gate <= 1'b0; end
                    default: if (fcount == 17'd31) begin fst <= 2'd0; fbusy <= 1'b0; end   // let the count settle across
                endcase
            end
        end
    end

    logic done_s, locked_s;
    logic [31:0] sig_s;
    logic [23:0] nfold_s, fcnt_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SRC_INPUT_REG(0), .SIM_ASSERT_CHK(1)) u_go    (.src_clk(clk), .src_in(go),     .dest_clk(clk_t), .dest_out(go_t));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SRC_INPUT_REG(0), .SIM_ASSERT_CHK(1)) u_gate  (.src_clk(clk), .src_in(gate),   .dest_clk(clk_t), .dest_out(gate_t));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SRC_INPUT_REG(0), .SIM_ASSERT_CHK(1)) u_fclr  (.src_clk(clk), .src_in(fclr),   .dest_clk(clk_t), .dest_out(fclr_t));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SRC_INPUT_REG(0), .SIM_ASSERT_CHK(1)) u_done  (.src_clk(clk_t), .src_in(done),  .dest_clk(clk), .dest_out(done_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SRC_INPUT_REG(0), .SIM_ASSERT_CHK(1)) u_lock  (.src_clk(1'b0), .src_in(locked), .dest_clk(clk), .dest_out(locked_s));
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .SRC_INPUT_REG(0), .WIDTH(80), .SIM_ASSERT_CHK(1)) u_res (
        .src_clk(clk_t), .src_in({fcnt, nfold, sig}), .dest_clk(clk), .dest_out({fcnt_s, nfold_s, sig_s}));

    always_ff @(posedge clk) begin
        if (rst) win_rdata <= '0;
        else if (win_rd) begin
            case (win_addr)
                7'h00:   win_rdata <= {30'd0, fbusy, go};
                7'h01:   win_rdata <= {29'd0, fbusy, locked_s, done_s};
                7'h02:   win_rdata <= sig_s;
                7'h03:   win_rdata <= {8'd0, nfold_s};
                7'h04:   win_rdata <= {8'd0, fcnt_s};
                7'h05:   win_rdata <= {8'(BLOCK), 8'(IMPL_SEL), 8'(MMCM_M), 8'(MMCM_O)};
                7'h06:   win_rdata <= 32'(KHZ);
                7'h07:   win_rdata <= 32'(NCYC);
                default: win_rdata <= '0;
            endcase
        end
    end
endmodule
