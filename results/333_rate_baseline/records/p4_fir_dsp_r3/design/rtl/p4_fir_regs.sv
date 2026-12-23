// clk_25 domain: register map, FIFO bookkeeping, CTRL/STATUS, LEDs.
// Reset model reprogram: registers start from their initial values (no reset pin).
// Reading chosen for two readings in the requirements:
//  - CTRL written with CLEAR and RUN together: CLEAR wins, RUN is ignored (as model.py).
//  - OUT_POP read while a CLEAR is being carried out reads 0 and pops nothing.
module p4_fir_regs (
    input  logic        clk,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] build_word,
    output logic [1:0]  led,
    // input FIFO RAM write port
    output logic        in_we,
    output logic [10:0] in_waddr,
    output logic [15:0] in_wdata,
    // output FIFO RAM read port (read latency 1)
    output logic [10:0] out_raddr,
    input  logic [15:0] out_rdata,
    // counters to clk_dp
    output logic [15:0] w_o,
    output logic [3:0]  clr_o,
    output logic [3:0]  run_o,
    output logic [15:0] pop_o,
    // counters from clk_dp (already crossed)
    input  logic [31:0] prod_seen,
    input  logic [31:0] sat_seen,
    input  logic [15:0] cons_seen,
    input  logic [3:0]  rdone_seen,
    input  logic [3:0]  ack_seen
);
    localparam logic [31:0] DESIGN_ID = 32'h20940001;   // 546570241

    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_CTRL = 12'h010,
                            A_PUSH = 12'h014, A_POP = 12'h018, A_STATUS = 12'h01C, A_SAT = 12'h020,
                            A_DONE = 12'h024;

    logic [31:0] rdata_q   = 32'd0;
    logic [31:0] scratch   = 32'd0;
    logic [15:0] w25       = 16'd0;    // input samples accepted since power-up
    logic [15:0] in_base   = 16'd0;    // w25 at the last CLEAR
    logic [15:0] cons_base = 16'd0;
    logic [31:0] done_base = 32'd0;
    logic [31:0] sat_base  = 32'd0;
    logic [31:0] out_rd    = 32'd0;    // output FIFO read position (counts like prod_seen)
    logic [15:0] pop_cnt   = 16'd0;
    logic [3:0]  clr_cnt   = 4'd0;
    logic [3:0]  run_cnt   = 4'd0;
    logic        pend      = 1'b0;     // a CLEAR is being carried out in clk_dp
    logic        run_local = 1'b0;     // a RUN was accepted while pend
    logic [23:0] hb        = 24'd0;

    wire [15:0] cons_d    = pend ? 16'd0 : (cons_seen - cons_base);
    wire [15:0] in_cnt    = (w25 - in_base) - cons_d;
    wire [31:0] done_v    = pend ? 32'd0 : (prod_seen - done_base);
    wire [31:0] sat_v     = pend ? 32'd0 : (sat_seen - sat_base);
    wire [31:0] out_cnt   = pend ? 32'd0 : (prod_seen - out_rd);
    wire        busy_v    = pend ? run_local : (run_cnt != rdone_seen);
    wire        wr_ctrl   = h_we && (h_addr == A_CTRL);
    wire        push_ok   = h_we && (h_addr == A_PUSH) && (in_cnt < 16'd1024);
    wire        pop_ok    = h_re && (h_addr == A_POP) && (out_cnt != 32'd0);

    assign h_rdata   = rdata_q;
    assign in_we     = push_ok;
    assign in_waddr  = w25[10:0];
    assign in_wdata  = h_wdata[15:0];
    assign out_raddr = out_rd[10:0];
    assign w_o       = w25;
    assign clr_o     = clr_cnt;
    assign run_o     = run_cnt;
    assign pop_o     = pop_cnt;
    assign led       = {hb[23], busy_v};

    always_ff @(posedge clk) begin
        hb <= hb + 24'd1;

        // the CLEAR in clk_dp is finished: take the new bases
        if (pend && (ack_seen == clr_cnt)) begin
            pend      <= 1'b0;
            cons_base <= cons_seen;
            done_base <= prod_seen;
            sat_base  <= sat_seen;
            out_rd    <= prod_seen;
        end

        if (push_ok) w25 <= w25 + 16'd1;
        if (pop_ok) begin
            out_rd  <= out_rd + 32'd1;
            pop_cnt <= pop_cnt + 16'd1;
        end

        if (h_we && (h_addr == A_SCRATCH)) scratch <= h_wdata;

        if (wr_ctrl) begin
            if (h_wdata[0]) begin
                clr_cnt   <= clr_cnt + 4'd1;
                in_base   <= w25;
                pend      <= 1'b1;
                run_local <= 1'b0;
            end else if (h_wdata[1] && !busy_v) begin
                run_cnt   <= run_cnt + 4'd1;
                run_local <= 1'b1;
            end
        end

        if (h_re) begin
            case (h_addr)
                A_ID:      rdata_q <= DESIGN_ID;
                A_BUILD:   rdata_q <= build_word;
                A_SCRATCH: rdata_q <= scratch;
                A_POP:     rdata_q <= (out_cnt != 32'd0) ? {16'h8000, out_rdata} : 32'd0;
                A_STATUS:  rdata_q <= {out_cnt[11:0], 4'd0, in_cnt[11:0], 3'd0, busy_v};
                A_SAT:     rdata_q <= sat_v;
                A_DONE:    rdata_q <= done_v;
                default:   rdata_q <= 32'd0;
            endcase
        end
    end
endmodule
