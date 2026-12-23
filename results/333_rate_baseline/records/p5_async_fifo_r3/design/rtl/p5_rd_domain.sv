// Reader domain (clk_rd, 156.25 MHz): pops the FIFO, checks the PRBS-31 copy, reader-side counters,
// snapshot capture. Everything here is on clk_rd; the crossings are made in p5_async_fifo_core.
module p5_rd_domain #(
    parameter logic [30:0] PRBS_SEED = 31'h7FFFFFFF,
    parameter int          SLOW_READ_PERIOD_CYCLES = 8,
    parameter int          ADDR_WIDTH = 9
) (
    input  logic        clk_rd,
    input  logic        rst_r,        // synchronous-release reset of this domain, active high
    // from the writer domain (already synchronised)
    input  logic        run_s,
    input  logic        slow_s,
    input  logic [3:0]  clr_s,
    input  logic [3:0]  inj_s,
    input  logic [3:0]  snap_s,
    input  logic [ADDR_WIDTH:0] wptr_s,
    // FIFO read side
    output logic                  mem_re,
    output logic [ADDR_WIDTH-1:0] mem_raddr,
    input  logic [31:0]           mem_rdata,
    output logic [ADDR_WIDTH:0]   rptr,
    // to the writer domain
    output logic        err_o,
    output logic        hs_send,
    input  logic        hs_rcv,
    output logic [95:0] hs_hold
);
    localparam int PW = ADDR_WIDTH + 1;
    localparam logic [4:0] BUSY_LOAD = 5'd16;
    localparam logic [3:0] COOL_LOAD = 4'(SLOW_READ_PERIOD_CYCLES - 1);

    logic [4:0]  busy;
    logic [3:0]  cool;
    logic        empty_q;
    logic        v1;
    logic [30:0] rprs;
    logic [31:0] cnt_r, cnt_e, cnt_u;
    logic [3:0]  clr_seen, inj_done, snap_done;
    logic [PW-1:0] rptr_inc;

    logic [31:0] rword;
    logic [30:0] rnext;
    logic        go, pop, flip, clr_pend, uf_chk, hs_idle, mism;

    p5_prbs31 u_prbs (.s_i(rprs), .w_o(rword), .s_o(rnext));

    assign rptr_inc  = rptr + 1'b1;
    assign go        = run_s && (busy == 5'd0) && (!slow_s || (cool == 4'd0));
    assign pop       = go && !empty_q;
    assign uf_chk    = pop && (rptr == wptr_s);          // a pop with the FIFO really empty (never expected)
    assign flip      = (inj_s != inj_done);              // an INJECT is pending
    assign clr_pend  = (clr_s != clr_seen);
    assign mism      = ((mem_rdata ^ {31'd0, flip}) != rword);
    assign hs_idle   = !hs_send && !hs_rcv;

    assign mem_re    = pop;
    assign mem_raddr = rptr[ADDR_WIDTH-1:0];

    always_ff @(posedge clk_rd) begin
        if (rst_r) begin
            busy      <= BUSY_LOAD;
            cool      <= 4'd0;
            empty_q   <= 1'b1;
            v1        <= 1'b0;
            rptr      <= '0;
            rprs      <= PRBS_SEED;
            cnt_r     <= 32'd0;
            cnt_e     <= 32'd0;
            cnt_u     <= 32'd0;
            err_o     <= 1'b0;
            clr_seen  <= clr_s;       // pending events of before the reset are dropped
            inj_done  <= inj_s;
            snap_done <= snap_s;
            hs_send   <= 1'b0;
            hs_hold   <= 96'd0;
        end else begin
            if (busy != 5'd0) busy <= busy - 5'd1;
            if (cool != 4'd0) cool <= cool - 4'd1;
            empty_q <= ((pop ? rptr_inc : rptr) == wptr_s);
            v1      <= pop;

            if (pop) begin
                rptr <= rptr_inc;
                if (slow_s) cool <= COOL_LOAD;       // at most one word in SLOW_READ_PERIOD_CYCLES clocks
            end

            // compare stage: the word popped in the previous clock
            if (v1) begin
                cnt_r <= cnt_r + 32'd1;
                rprs  <= rnext;
                if (flip) inj_done <= inj_done + 4'd1;   // INJECT flips bit 0 of this word, once
                if (mism) begin
                    cnt_e <= cnt_e + 32'd1;
                    err_o <= 1'b1;
                end
            end
            if (uf_chk) begin
                cnt_u <= cnt_u + 32'd1;
                err_o <= 1'b1;
            end

            // snapshot request: capture the reader counters, send them by handshake
            if (hs_send && hs_rcv) begin
                hs_send <= 1'b0;
            end else if (hs_idle && (snap_s != snap_done)) begin
                snap_done <= snap_s;
                hs_hold   <= {cnt_u, cnt_e, cnt_r};
                hs_send   <= 1'b1;
            end

            // CLEAR from the writer domain: restart the sequence, empty the FIFO
            if (clr_pend) begin
                clr_seen <= clr_s;
                busy     <= BUSY_LOAD;
                cool     <= 4'd0;
                empty_q  <= 1'b1;
                v1       <= 1'b0;
                rptr     <= '0;
                rprs     <= PRBS_SEED;
                cnt_r    <= 32'd0;
                cnt_e    <= 32'd0;
                cnt_u    <= 32'd0;
                err_o    <= 1'b0;
            end
        end
    end
endmodule
