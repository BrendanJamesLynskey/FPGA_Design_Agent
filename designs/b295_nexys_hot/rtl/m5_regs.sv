// m5_regs.sv: the harness's registers (brief 294's m4_regs with the heater register added, brief 295) in the test shell's window (offsets from 0x80), on the 100 MHz board clock, the crossings to and from
// the test clock, the MMCM's DRP sequencer and the XADC (brief 294). Levels cross through xpm_cdc_single; the result words (signature, word
// count, edge count, error count and mask) cross as one quasi-static array through xpm_cdc_array_single and are read only after `done` or after
// the frequency measurement ended, when they have not changed for far longer than the two synchroniser clocks.
//
//   0x00 CTRL    W: [0] go (level: the test runs while it is 1; write 0 to arm the next start), [1] start a frequency measurement,
//                   [2] start a reconfiguration to the requested (D, M, O) (ignored while one is running)
//                R: [0] go, [1] frequency measurement running, [2] reconfiguration running
//   0x01 STATUS  R: [0] done (test clock domain, synchronised), [1] MMCM locked (synchronised), [2] frequency measurement running,
//                   [3] reconfiguration running, [4] a reconfiguration request was illegal or timed out (sticky)
//   0x02 SIG     R: the signature (valid when done)
//   0x03 NFOLD   R: [23:0] words folded into the signature (valid when done)
//   0x04 FCNT    R: [23:0] test-clock edges counted during the last measurement (100000 board clocks = 1 ms), so kHz
//   0x05 CFG0    R: [31:24] BLOCK, [23:16] IMPL_SEL
//   0x06 CUR     R: [23:16] D, [15:8] M, [7:0] O last applied to the MMCM (reset: the build's)
//   0x07 CFG2    R: NCYC
//   0x08 REQ     RW: [23:16] D, [15:8] M, [7:0] O requested (reset: the build's)
//   0x09 ERRCNT  R: [23:0] clocks in which the fast and the slow adder disagreed (valid when done; 0 for BLOCK 0)
//   0x0A..0x0D   R: ERRMASK words 0..3 (bit i of the 128-bit mask: sum bit i was ever wrong) (valid when done)
//   0x0E XTEMP   R: XADC temperature code, 0x0F XVCCINT code, 0x10 XVCCAUX code (raw, see m4_xadc.sv)
//   0x11 NRECFG  R: [15:0] completed reconfigurations
//   0x12 HEAT    W: [NB-1:0] banks to run (0 = off), [31] clear the over-temperature and keepalive latches first; every write reloads the 5 s keepalive.
//                R: [15:0] banks running now, [16] over-temperature latch (die reached 80 C), [17] keepalive timeout latch, [18] a temperature reading exists,
//                   [31:24] NB. The banks run only while the reading exists, no latch is set and the keepalive has not run out (m5_heat_ctl.sv)
//   0x13 HCFG    R: [15:0] flip-flops per bank, [31:16] 0x0295
//   other        R: 0

module m5_regs #(
    parameter int BLOCK    = 2,
    parameter int IMPL_SEL = 0,
    parameter int NCYC     = 1 << 22,
    parameter int BUILD_D  = 1,
    parameter int BUILD_M  = 10,
    parameter int BUILD_O  = 4,
    parameter int NB       = 16,
    parameter int HW       = 2048
) (
    input  logic         clk,           // board clock, 100 MHz
    input  logic         rst,
    input  logic [6:0]   win_addr,
    input  logic         win_wr,
    input  logic         win_rd,
    input  logic [31:0]  win_wdata,
    output logic [31:0]  win_rdata,
    input  logic         locked,        // from the MMCM (asynchronous to clk)
    // MMCM DRP
    output logic         mmcm_rst,
    output logic [6:0]   mmcm_daddr,
    output logic         mmcm_den,
    output logic         mmcm_dwe,
    output logic [15:0]  mmcm_di,
    input  logic [15:0]  mmcm_do,
    input  logic         mmcm_drdy,
    // test clock side
    input  logic         clk_t,
    output logic         go_t,
    output logic         gate_t,
    output logic         fclr_t,
    input  logic         done,          // clk_t domain
    input  logic [31:0]  sig,
    input  logic [23:0]  nfold,
    input  logic [23:0]  fcnt,
    input  logic [23:0]  errcnt,
    input  logic [127:0] errmask,
    // heater (board clock domain)
    output logic [NB-1:0] heat_en
);
    localparam int GATE_CLKS = 100_000;                          // 1 ms of the 100 MHz board clock

    logic go, fbusy, gate, fclr;
    logic [1:0]  fst;
    logic [16:0] fcount;
    logic [7:0]  req_d, req_m, req_o;
    logic        rstart;

    always_ff @(posedge clk) begin
        rstart <= 1'b0;
        if (rst) begin
            go <= 1'b0; fbusy <= 1'b0; gate <= 1'b0; fclr <= 1'b0; fst <= 2'd0; fcount <= '0;
            req_d <= 8'(BUILD_D); req_m <= 8'(BUILD_M); req_o <= 8'(BUILD_O);
        end else begin
            if (win_wr && win_addr == 7'h00) begin
                go <= win_wdata[0];
                if (win_wdata[1] && !fbusy) begin fbusy <= 1'b1; fst <= 2'd1; fcount <= '0; fclr <= 1'b1; end
                if (win_wdata[2]) rstart <= 1'b1;
            end
            if (win_wr && win_addr == 7'h08) begin req_d <= win_wdata[23:16]; req_m <= win_wdata[15:8]; req_o <= win_wdata[7:0]; end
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
    logic [31:0]  sig_s;
    logic [23:0]  nfold_s, fcnt_s, errcnt_s;
    logic [127:0] errmask_s;
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_go    (.src_clk(clk), .src_in(go),     .dest_clk(clk_t), .dest_out(go_t));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_gate  (.src_clk(clk), .src_in(gate),   .dest_clk(clk_t), .dest_out(gate_t));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_fclr  (.src_clk(clk), .src_in(fclr),   .dest_clk(clk_t), .dest_out(fclr_t));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_done  (.src_clk(clk_t), .src_in(done),  .dest_clk(clk), .dest_out(done_s));
    xpm_cdc_single #(.DEST_SYNC_FF(2), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0)) u_lock  (.src_clk(1'b0), .src_in(locked), .dest_clk(clk), .dest_out(locked_s));
    xpm_cdc_array_single #(.DEST_SYNC_FF(2), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(232)) u_res (
        .src_clk(clk_t), .src_in({errmask, errcnt, fcnt, nfold, sig}), .dest_clk(clk),
        .dest_out({errmask_s, errcnt_s, fcnt_s, nfold_s, sig_s}));

    // the MMCM's reconfiguration
    logic        rbusy, rbad;
    logic [7:0]  cur_d, cur_m, cur_o;
    logic [15:0] n_done;
    m4_drp_seq #(.BUILD_D(8'(BUILD_D)), .BUILD_M(8'(BUILD_M)), .BUILD_O(8'(BUILD_O))) u_drp (
        .clk(clk), .rst(rst), .start(rstart), .req_d(req_d), .req_m(req_m), .req_o(req_o), .busy(rbusy), .bad(rbad),
        .mmcm_rst(mmcm_rst), .daddr(mmcm_daddr), .den(mmcm_den), .dwe(mmcm_dwe), .di(mmcm_di), .dout(mmcm_do), .drdy(mmcm_drdy),
        .locked(locked_s), .cur_d(cur_d), .cur_m(cur_m), .cur_o(cur_o), .n_done(n_done));

    logic [15:0] x_temp, x_vint, x_vaux;
    m4_xadc u_xadc (.clk(clk), .rst(rst), .temp_raw(x_temp), .vccint_raw(x_vint), .vccaux_raw(x_vaux));

    logic [31:0] heat_st;
    m5_heat_ctl #(.NB(NB)) u_heat (.clk(clk), .rst(rst), .wr(win_wr && win_addr == 7'h12), .wdata(win_wdata), .temp_raw(x_temp),
                                    .en(heat_en), .status(heat_st));

    always_ff @(posedge clk) begin
        if (rst) win_rdata <= '0;
        else if (win_rd) begin
            case (win_addr)
                7'h00:   win_rdata <= {29'd0, rbusy, fbusy, go};
                7'h01:   win_rdata <= {27'd0, rbad, rbusy, fbusy, locked_s, done_s};
                7'h02:   win_rdata <= sig_s;
                7'h03:   win_rdata <= {8'd0, nfold_s};
                7'h04:   win_rdata <= {8'd0, fcnt_s};
                7'h05:   win_rdata <= {8'(BLOCK), 8'(IMPL_SEL), 16'd0};
                7'h06:   win_rdata <= {8'd0, cur_d, cur_m, cur_o};
                7'h07:   win_rdata <= 32'(NCYC);
                7'h08:   win_rdata <= {8'd0, req_d, req_m, req_o};
                7'h09:   win_rdata <= {8'd0, errcnt_s};
                7'h0A:   win_rdata <= errmask_s[31:0];
                7'h0B:   win_rdata <= errmask_s[63:32];
                7'h0C:   win_rdata <= errmask_s[95:64];
                7'h0D:   win_rdata <= errmask_s[127:96];
                7'h0E:   win_rdata <= {16'd0, x_temp};
                7'h0F:   win_rdata <= {16'd0, x_vint};
                7'h10:   win_rdata <= {16'd0, x_vaux};
                7'h11:   win_rdata <= {16'd0, n_done};
                7'h12:   win_rdata <= heat_st;
                7'h13:   win_rdata <= {16'h0295, 16'(HW)};
                default: win_rdata <= '0;
            endcase
        end
    end
endmodule
