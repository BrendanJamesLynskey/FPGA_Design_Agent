// fir_engine: the clk_dp side of the FIR. Everything here is in one clock domain (clk_dp); the inputs from the
// register-bus domain arrive through Gray-counter crossings (the core instantiates them), the in/out FIFOs are
// asynchronous FIFOs instantiated by the core.
//
// Commands from the bus domain are counters, never pulses:
//   run_req_s  counts RUN requests,   run_done  counts finished runs  (at most one outstanding)
//   clr_req_s  counts CLEAR requests, clr_ack   counts finished clears
// A CLEAR also puts a marker word (bit 16 of the input FIFO word) into the input FIFO, in order with the samples:
// the clear discards every word before its marker, so samples pushed after the CLEAR survive.
// While the input FIFO is in reset (startup pulse of the register port) its markers are gone: every pending
// request is then treated as finished, and the CLEAR that the core runs when the reset ends starts afresh.
module fir_engine (
    input  logic        clk_dp,
    // input FIFO, read side (first-word-fall-through)
    input  logic [16:0] in_dout,
    input  logic        in_empty,
    input  logic        in_rd_rst_busy,
    output logic        in_rd_en,
    // output FIFO, write side
    input  logic        out_wr_rst_busy,
    output logic        out_wr_en,
    output logic [15:0] out_din,
    output logic        out_rst,
    // from the bus domain (already synchronised, binary)
    input  logic [3:0]  clr_req_s,
    input  logic [1:0]  run_req_s,
    input  logic [11:0] pop_s,
    // to the bus domain (free-running counters)
    output logic [3:0]  clr_ack,
    output logic [1:0]  run_done,
    output logic [31:0] proc_total,
    output logic [31:0] sat_total
);
    localparam logic [6:0] RST_N   = 7'd64;   // clocks the output FIFO reset is held
    localparam logic [6:0] SETTLE_N = 7'd48;  // clocks before a finish is reported (> 3 bus clocks)

    typedef enum logic [2:0] {
        S_IDLE   = 3'd0,
        S_RUN    = 3'd1,
        S_DRAIN  = 3'd2,
        S_CFLUSH = 3'd3,
        S_CRST   = 3'd4,
        S_CWAIT  = 3'd5
    } st_t;

    st_t         state = S_IDLE;
    logic        mk_pop = 1'b0;       // the marker of the oldest pending CLEAR has been popped
    logic [6:0]  cnt = '0;
    logic [11:0] issued = '0;         // samples issued since the last clear
    logic [11:0] pop_base = '0;       // pop counter value at the last clear
    logic [3:0]  clr_ack_r = '0;
    logic [1:0]  run_done_r = '0;
    logic [31:0] proc_r = '0;
    logic [31:0] sat_r = '0;
    logic        out_rst_q = 1'b0;

    logic        clr_pend;
    logic        run_pend;
    logic        room;
    logic        in_avail;
    logic        head_marker;
    logic        rd_fire;
    logic        marker_pop;
    logic        flush_pop;
    logic        dp_clr;
    logic        dp_vout;
    logic        dp_sat;
    logic signed [15:0] dp_y;

    assign clr_pend    = (clr_req_s != clr_ack_r);
    assign run_pend    = (run_req_s != run_done_r);
    // results issued but not yet popped by the host are fewer than 1024 (the host's pops reach here late: safe side)
    assign room        = ((issued - (pop_s - pop_base)) < 12'd1024);
    assign in_avail    = !in_empty && !in_rd_rst_busy;
    assign head_marker = in_dout[16];
    assign rd_fire     = (state == S_RUN) && !clr_pend && in_avail && !head_marker && room;
    assign marker_pop  = (state == S_RUN) && !clr_pend && in_avail && head_marker;
    assign flush_pop   = (state == S_CFLUSH) && in_avail;
    assign in_rd_en    = rd_fire || marker_pop || flush_pop;
    assign dp_clr      = (state == S_CFLUSH) || (state == S_CRST) || (state == S_CWAIT);
    assign out_wr_en   = dp_vout && ((state == S_RUN) || (state == S_DRAIN)) && !out_wr_rst_busy;
    assign out_din     = dp_y;
    assign out_rst     = out_rst_q;
    assign clr_ack     = clr_ack_r;
    assign run_done    = run_done_r;
    assign proc_total  = proc_r;
    assign sat_total   = sat_r;

    fir_datapath u_dp (
        .clk_dp   (clk_dp),
        .clr      (dp_clr),
        .valid_in (rd_fire),
        .x_in     (in_dout[15:0]),
        .valid_out(dp_vout),
        .y_out    (dp_y),
        .sat_out  (dp_sat)
    );

    always_ff @(posedge clk_dp) begin
        if (rd_fire) issued <= issued + 12'd1;
        if (out_wr_en) proc_r <= proc_r + 32'd1;
        if (out_wr_en && dp_sat) sat_r <= sat_r + 32'd1;

        if (in_rd_rst_busy) begin
            // input FIFO in reset: its markers are lost, so every pending request counts as finished
            state <= S_IDLE;
            mk_pop <= 1'b0;
            out_rst_q <= 1'b0;
            cnt <= '0;
            clr_ack_r <= clr_req_s;
            run_done_r <= run_req_s;
        end else begin
            case (state)
                S_IDLE: begin
                    cnt <= '0;
                    if (clr_pend) begin
                        if (mk_pop) begin
                            state <= S_CRST;
                            out_rst_q <= 1'b1;
                        end else begin
                            state <= S_CFLUSH;
                        end
                    end else if (!mk_pop && run_pend) begin
                        state <= S_RUN;
                    end
                end
                S_RUN: begin
                    if (clr_pend) begin
                        state <= S_CFLUSH;      // mk_pop is 0 here: a popped marker leaves S_RUN at once
                    end else if (marker_pop) begin
                        mk_pop <= 1'b1;
                        state <= S_IDLE;
                    end else if (!rd_fire) begin
                        // input FIFO drained or no room in the output FIFO: the run ends, BUSY is not held
                        state <= S_DRAIN;
                        cnt <= '0;
                    end
                end
                S_DRAIN: begin
                    if (clr_pend) begin
                        state <= S_CFLUSH;
                    end else if (cnt == SETTLE_N) begin
                        run_done_r <= run_req_s;
                        state <= S_IDLE;
                    end else begin
                        cnt <= cnt + 7'd1;
                    end
                end
                S_CFLUSH: begin
                    if (flush_pop && head_marker) begin
                        mk_pop <= 1'b1;
                        state <= S_CRST;
                        out_rst_q <= 1'b1;
                        cnt <= '0;
                    end
                end
                S_CRST: begin
                    if (cnt == RST_N) begin
                        out_rst_q <= 1'b0;
                        run_done_r <= run_req_s;   // an outstanding run is cancelled; reported before the ack
                        state <= S_CWAIT;
                        cnt <= '0;
                    end else begin
                        cnt <= cnt + 7'd1;
                    end
                end
                S_CWAIT: begin
                    if (out_wr_rst_busy) begin
                        cnt <= '0;
                    end else if (cnt == SETTLE_N) begin
                        clr_ack_r <= clr_ack_r + 4'd1;
                        mk_pop <= 1'b0;
                        issued <= '0;
                        pop_base <= pop_s;
                        state <= S_IDLE;
                    end else begin
                        cnt <= cnt + 7'd1;
                    end
                end
                default: state <= S_IDLE;
            endcase
        end
    end
endmodule
