// Writer / register-bus domain (clk, 25 MHz): register map, PRBS-31 writer, writer-side counters,
// snapshot staging, LEDs. Everything here is on clk; the crossings are made in p5_async_fifo_core.
// Reading chosen for a read and a write in the same clock: h_rdata shows the register as it was
// before that write (a write is applied at the edge that samples h_we; a read samples at the edge
// that samples h_re).
// Reading chosen for CLEAR: after a CLEAR the writer is held off for CLEAR_HOLD clocks so that the
// reader has restarted and both pointer synchronisers have flushed; RUN written inside that window
// takes effect when the window ends (no word is written, no STALL_W counted).
module p5_wr_domain #(
    parameter logic [31:0] DESIGN_ID  = 32'h20950001,
    parameter logic [30:0] PRBS_SEED  = 31'h7FFFFFFF,
    parameter int          ADDR_WIDTH = 9
) (
    input  logic        clk,
    input  logic        rst_w,        // synchronous-release reset of this domain, active high
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    input  logic [31:0] build_word,
    // FIFO write side
    output logic                  mem_we,
    output logic [ADDR_WIDTH-1:0] mem_waddr,
    output logic [31:0]           mem_wdata,
    output logic [ADDR_WIDTH:0]   wptr,
    input  logic [ADDR_WIDTH:0]   rptr_s,     // read pointer, synchronised into clk
    // to the reader domain
    output logic        run_o,
    output logic        slow_o,
    output logic [3:0]  clr_o,                // free-running event counters (never reset)
    output logic [3:0]  inj_o,
    output logic [3:0]  snap_o,
    // from the reader domain
    input  logic        err_s,                // reader error flag, synchronised
    input  logic        hs_req,               // snapshot data of the reader arrived
    input  logic [95:0] hs_data,              // {UNDERFLOWS, DATA_ERRS, WORDS_R}
    output logic [1:0]  led
);
    localparam int PW = ADDR_WIDTH + 1;
    localparam logic [5:0] RESET_HOLD = 6'd8;
    localparam logic [5:0] CLEAR_HOLD = 6'd32;

    logic run_q, slow_q;
    logic [31:0] scratch;
    logic [3:0] clr_w = 4'd0;
    logic [3:0] inj_w = 4'd0;
    logic [3:0] snap_w = 4'd0;
    logic [5:0] busy;
    logic       full_q;
    logic [31:0] cnt_w, cnt_o, cnt_s;
    logic [PW-1:0] occ_max;
    logic [31:0] st_w, st_o, st_s;
    logic [PW-1:0] st_occ;
    logic [31:0] v_w, v_r, v_e, v_o, v_u, v_s;
    logic [PW-1:0] v_occ;

    logic [31:0] wword;
    logic [30:0] wnext;
    logic [30:0] wprs;
    logic [PW-1:0] occ_cur, occ_nxt, wptr_inc;
    logic go, wr_en, clear_req;

    p5_prbs31 u_prbs (.s_i(wprs), .w_o(wword), .s_o(wnext));

    assign wptr_inc  = wptr + 1'b1;
    assign occ_cur   = wptr - rptr_s;
    assign occ_nxt   = wptr_inc - rptr_s;
    assign go        = run_q && (busy == 6'd0);
    assign wr_en     = go && !full_q && !occ_cur[PW-1];
    assign clear_req = h_we && (h_addr == 12'h010) && h_wdata[2] && !run_q;  // CLEAR only while RUN is 0

    assign mem_we    = wr_en;
    assign mem_waddr = wptr[ADDR_WIDTH-1:0];
    assign mem_wdata = wword;
    assign run_o     = run_q;
    assign slow_o    = slow_q;
    assign clr_o     = clr_w;
    assign inj_o     = inj_w;
    assign snap_o    = snap_w;

    // led[0] shows RUN, led[1] the sticky error flag; both drop at once when reset asserts.
    assign led[0] = run_q && !rst_w;
    assign led[1] = ((cnt_o != 32'd0) || err_s) && !rst_w;

    always_ff @(posedge clk) begin
        if (rst_w) begin
            run_q   <= 1'b0;
            slow_q  <= 1'b0;
            scratch <= 32'd0;
            busy    <= RESET_HOLD;
            full_q  <= 1'b1;
            wptr    <= '0;
            wprs    <= PRBS_SEED;
            cnt_w   <= 32'd0;
            cnt_o   <= 32'd0;
            cnt_s   <= 32'd0;
            occ_max <= '0;
            st_w    <= 32'd0;
            st_o    <= 32'd0;
            st_s    <= 32'd0;
            st_occ  <= '0;
            v_w     <= 32'd0;
            v_r     <= 32'd0;
            v_e     <= 32'd0;
            v_o     <= 32'd0;
            v_u     <= 32'd0;
            v_s     <= 32'd0;
            v_occ   <= '0;
        end else begin
            if (busy != 6'd0) busy <= busy - 6'd1;
            full_q <= wr_en ? occ_nxt[PW-1] : occ_cur[PW-1];

            // ---- writer ----
            if (wr_en) begin
                wptr    <= wptr_inc;
                wprs    <= wnext;
                cnt_w   <= cnt_w + 32'd1;
                if (occ_nxt > occ_max) occ_max <= occ_nxt;
            end else if (go && full_q) begin
                cnt_s <= cnt_s + 32'd1;                 // held off by a full FIFO
            end else if (go && occ_cur[PW-1]) begin
                cnt_o <= cnt_o + 32'd1;                 // a write while full (never expected): not stored
            end

            // ---- register writes (take effect at the edge that samples h_we) ----
            if (h_we) begin
                case (h_addr)
                    12'h008: scratch <= h_wdata;
                    12'h010: begin
                        run_q  <= h_wdata[0];
                        slow_q <= h_wdata[1];
                        if (h_wdata[3]) inj_w <= inj_w + 4'd1;   // INJECT: pending until a word is read
                    end
                    12'h030: begin                              // SNAPSHOT
                        st_w   <= cnt_w;
                        st_o   <= cnt_o;
                        st_s   <= cnt_s;
                        st_occ <= occ_max;
                        snap_w <= snap_w + 4'd1;
                    end
                    default: ;
                endcase
            end

            // ---- snapshot arrives from the reader domain ----
            if (hs_req) begin
                v_w   <= st_w;
                v_o   <= st_o;
                v_s   <= st_s;
                v_occ <= st_occ;
                v_r   <= hs_data[31:0];
                v_e   <= hs_data[63:32];
                v_u   <= hs_data[95:64];
            end

            // ---- CLEAR (while RUN is 0): counters, PRBS, FIFO pointer restart ----
            if (clear_req) begin
                clr_w   <= clr_w + 4'd1;
                busy    <= CLEAR_HOLD;
                full_q  <= 1'b1;
                wptr    <= '0;
                wprs    <= PRBS_SEED;
                cnt_w   <= 32'd0;
                cnt_o   <= 32'd0;
                cnt_s   <= 32'd0;
                occ_max <= '0;
            end
        end
    end

    // Read port: h_rdata follows h_re and holds until the next h_re.
    always_ff @(posedge clk) begin
        if (h_re) begin
            case (h_addr)
                12'h000: h_rdata <= DESIGN_ID;
                12'h004: h_rdata <= build_word;
                12'h008: h_rdata <= scratch;
                12'h010: h_rdata <= {30'd0, slow_q, run_q};
                12'h014: h_rdata <= v_w;
                12'h018: h_rdata <= v_r;
                12'h01C: h_rdata <= v_e;
                12'h020: h_rdata <= v_o;
                12'h024: h_rdata <= v_u;
                12'h028: h_rdata <= v_s;
                12'h02C: h_rdata <= {{(32-PW){1'b0}}, v_occ};
                default: h_rdata <= 32'd0;
            endcase
        end
    end
endmodule
