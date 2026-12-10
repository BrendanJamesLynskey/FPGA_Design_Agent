// m4_drp_seq.sv: sets an MMCME2's output frequency at run time through its DRP (the sequence of AMD XAPP888, written here from the
// register map of UG472): hold RST, read-modify-write the registers below with the values for the requested (M, D, O), release RST and
// wait for LOCKED. 100 MHz * M / D is the VCO (600 to 1200 MHz) and the CLKOUT0 frequency is the VCO / O. Integer divides only, 50 % duty,
// no phase offset. The lock and filter values per M are m4_mmcm_tab.sv (generated); the divide-count fields are computed here.
//
//   index  DRP address  keeps (bits of the old value)  new bits
//     0    0x28         none                            0xFFFF (power register, as the wizard's own sequence writes it)
//     1    0x08         0x1000                          CLKOUT0 reg 1: {3'b0 phase mux, 1'b0, high[5:0], low[5:0]}
//     2    0x09         0x8000                          CLKOUT0 reg 2: {mx 2'b0, edge, no_count, delay 6'b0}
//     3    0x14         0x1000                          CLKFBOUT reg 1 (the same fields for M)
//     4    0x15         0x8000                          CLKFBOUT reg 2
//     5    0x16         0xC000                          DIVCLK: {edge, no_count, high[5:0], low[5:0]} for D
//     6    0x18         0xFC00                          lock: {6'b0, LockCnt[9:0]}
//     7    0x19         0x8000                          lock: {1'b0, LockFBDly[4:0], UnlockCnt[9:0]}
//     8    0x1A         0x8000                          lock: {1'b0, LockRefDly[4:0], LockSatHigh[9:0]}
//     9    0x4E         0x66FF                          filter bits 9, 8:7, 6
//    10    0x4F         0x666F                          filter bits 5, 4:3, 2:1, 0
//
// Divide d (1 to 64): high = d / 2 and low = d - high (for d = 1 both 1), edge = d odd (not for d = 1), no_count = (d == 1). This is the
// header's `mmcm_pll_count_calc` for 50 % duty, which the test bench compares with it for every d.

module m4_drp_seq #(
    parameter int         NIDX    = 11,
    parameter logic [7:0] BUILD_D = 8'd1,       // the build's own MMCM setting (the reset value of cur_*)
    parameter logic [7:0] BUILD_M = 8'd10,
    parameter logic [7:0] BUILD_O = 8'd4
) (
    input  logic        clk,            // DCLK (the 100 MHz board clock)
    input  logic        rst,
    input  logic        start,          // one-clock pulse; ignored while busy
    input  logic [7:0]  req_d, req_m, req_o,
    output logic        busy,
    output logic        bad,            // sticky: a request outside the legal ranges, or a DRP/lock time-out
    output logic        mmcm_rst,
    output logic [6:0]  daddr,
    output logic        den, dwe,
    output logic [15:0] di,
    input  logic [15:0] dout,
    input  logic        drdy,
    input  logic        locked,         // already synchronised to clk
    output logic [7:0]  cur_d, cur_m, cur_o,   // the setting last applied (reset: the build's)
    output logic [15:0] n_done          // completed reconfigurations
);
    function automatic logic [15:0] reg1(input logic [7:0] d);
        logic [5:0] hi, lo;
        begin
            hi = (d == 8'd1) ? 6'd1 : 6'(d >> 1);
            lo = (d == 8'd1) ? 6'd1 : 6'(d - 8'(d >> 1));
            reg1 = {4'b0000, hi, lo};
        end
    endfunction
    function automatic logic [15:0] reg2(input logic [7:0] d);
        reg2 = {8'h00, (d != 8'd1) && d[0], d == 8'd1, 6'b000000};
    endfunction

    typedef enum logic [3:0] {S_IDLE, S_HOLD, S_RD, S_RDW, S_WR, S_WRW, S_REL, S_LOCK} st_t;
    st_t         st;
    logic [3:0]  idx;
    logic [7:0]  l_d, l_m, l_o;
    logic [15:0] rdv;
    logic [9:0]  wcnt;
    logic [20:0] lcnt;

    // addr, keep, new bits of entry i for the latched (d, m, o)
    logic [6:0]  e_addr;
    logic [15:0] e_keep, e_val;
    logic [49:0] lf;
    m4_mmcm_tab u_tab (.m(l_m[6:0]), .lf(lf));
    logic [15:0] r1o, r2o, r1m, r2m, r1d, r2d;
    assign r1o = reg1(l_o);  assign r2o = reg2(l_o);
    assign r1m = reg1(l_m);  assign r2m = reg2(l_m);
    assign r1d = reg1(l_d);  assign r2d = reg2(l_d);
    always_comb begin
        e_addr = 7'h28; e_keep = 16'h0000; e_val = 16'hFFFF;
        case (idx)
            4'd1:  begin e_addr = 7'h08; e_keep = 16'h1000; e_val = r1o; end
            4'd2:  begin e_addr = 7'h09; e_keep = 16'h8000; e_val = r2o; end
            4'd3:  begin e_addr = 7'h14; e_keep = 16'h1000; e_val = r1m; end
            4'd4:  begin e_addr = 7'h15; e_keep = 16'h8000; e_val = r2m; end
            4'd5:  begin e_addr = 7'h16; e_keep = 16'hC000; e_val = {2'b00, r2d[7:6], r1d[11:0]}; end
            4'd6:  begin e_addr = 7'h18; e_keep = 16'hFC00; e_val = {6'b000000, lf[39:30]}; end              // lock[29:20]
            4'd7:  begin e_addr = 7'h19; e_keep = 16'h8000; e_val = {1'b0, lf[44:40], lf[19:10]}; end
            4'd8:  begin e_addr = 7'h1A; e_keep = 16'h8000; e_val = {1'b0, lf[49:45], lf[29:20]}; end
            4'd9:  begin e_addr = 7'h4E; e_keep = 16'h66FF; e_val = {lf[9], 2'b00, lf[8:7], 2'b00, lf[6], 8'h00}; end
            4'd10: begin e_addr = 7'h4F; e_keep = 16'h666F; e_val = {lf[5], 2'b00, lf[4:3], 2'b00, lf[2:1], 2'b00, lf[0], 4'h0}; end
            default: ;
        endcase
    end

    wire req_ok = (req_d >= 8'd1) && (req_d <= 8'd10) && (req_m >= 8'd6) && (req_m <= 8'd64) && (req_o >= 8'd1) && (req_o <= 8'd63)
                  && ((16'(req_m) * 16'd100) >= (16'(req_d) * 16'd600)) && ((16'(req_m) * 16'd100) <= (16'(req_d) * 16'd1200));

    always_ff @(posedge clk) begin
        den <= 1'b0; dwe <= 1'b0;
        if (rst) begin
            st <= S_IDLE; busy <= 1'b0; bad <= 1'b0; mmcm_rst <= 1'b0; idx <= '0; daddr <= '0; di <= '0; rdv <= '0;
            cur_d <= BUILD_D; cur_m <= BUILD_M; cur_o <= BUILD_O; n_done <= '0; wcnt <= '0; lcnt <= '0;
            l_d <= BUILD_D; l_m <= BUILD_M; l_o <= BUILD_O;
        end else begin
            case (st)
                S_IDLE: if (start) begin
                    if (req_ok) begin
                        l_d <= req_d; l_m <= req_m; l_o <= req_o; mmcm_rst <= 1'b1; busy <= 1'b1; wcnt <= '0; st <= S_HOLD;
                    end else bad <= 1'b1;
                end
                S_HOLD: begin
                    wcnt <= wcnt + 10'd1;
                    if (wcnt == 10'd63) begin idx <= '0; st <= S_RD; end
                end
                S_RD:  begin daddr <= e_addr; den <= 1'b1; wcnt <= '0; st <= S_RDW; end
                S_RDW: begin
                    wcnt <= wcnt + 10'd1;
                    if (drdy) begin rdv <= dout; st <= S_WR; end
                    else if (wcnt[8]) begin bad <= 1'b1; st <= S_REL; end
                end
                S_WR:  begin di <= (rdv & e_keep) | e_val; den <= 1'b1; dwe <= 1'b1; wcnt <= '0; st <= S_WRW; end
                S_WRW: begin
                    wcnt <= wcnt + 10'd1;
                    if (drdy) begin
                        if (idx == 4'(NIDX - 1)) st <= S_REL; else begin idx <= idx + 4'd1; st <= S_RD; end
                    end else if (wcnt[8]) begin bad <= 1'b1; st <= S_REL; end
                end
                S_REL: begin mmcm_rst <= 1'b0; lcnt <= '0; st <= S_LOCK; end
                S_LOCK: begin
                    lcnt <= lcnt + 21'd1;
                    if (lcnt > 21'd32 && locked) begin
                        cur_d <= l_d; cur_m <= l_m; cur_o <= l_o; n_done <= n_done + 16'd1; busy <= 1'b0; st <= S_IDLE;
                    end else if (lcnt[20]) begin bad <= 1'b1; busy <= 1'b0; st <= S_IDLE; end
                end
                default: st <= S_IDLE;
            endcase
        end
    end
endmodule
