// ts_cross: a time value crossing from the time-of-day (PTP) clock domain into a fast datapath domain (brief 252; Edwards 2026 ch. 5.8 and ch. 14, written from scratch).
//
// The datapath never reads the other domain's counter. It owns a FREE-RUNNING time counter in its own clock (acc, advanced by INC every clock), and the time domain
// sends a time value now and then through AMD's xpm_cdc_handshake; the datapath loads it, plus the transit time it expects, into the counter. Between updates the
// counter runs on the datapath clock, so a timestamp costs no crossing and no latency on the fast path.
// The data crossing is AMD's macro (UG949 recommends the XPM CDC macros; the flow applies the macro's own constraints, flow/xpm_cdc.tcl), so the block has no
// constraints of its own and report_cdc has nothing to say about it.
//
// Contract (read DATASHEET.md before use):
//   * src_time is the time at the source clock edge that accepts src_update, in the unit set by INC and SRC_INC. The block adds SRC_INC (the time of one source clock) to it
//     because the macro takes the data one source clock after the request. src_time is read at that edge only, so it may be any counter value.
//   * src_update is one source clock wide and is ignored while src_busy.
//   * time_o steps at an update: it can step forwards or BACKWARDS by the accumulated error. Do not subtract two stamps that were taken in different epochs
//     (epoch counts updates); the accuracy bound is in DATASHEET.md.
//   * No reset input (reset model: reprogram): every register loads its initial value at configuration, both domains together.
module ts_cross #(
    parameter int              W       = 64,            // bits of the time value, in time units (8 to 64)
    parameter int              F       = 16,            // fractional bits of the per-clock increment (0 to 24)
    parameter longint unsigned INC     = 406720388,     // time units per destination clock x 2^F (default: 6206.0606 ps x 2^16, the 161.1328125 MHz user clock, unit ps)
    parameter longint unsigned SRC_INC = 10000,         // time units per source clock (default: 10000 ps, a 100 MHz source clock)
    parameter int              STAGES  = 2,             // xpm_cdc_handshake DEST_SYNC_FF: synchroniser stages for the request, in destination clocks (2 to 4)
    parameter int              ASTAGES = 2              // xpm_cdc_handshake SRC_SYNC_FF: synchroniser stages for the acknowledge, in source clocks (2 to 4)
) (
    // source (time-of-day) domain
    input  logic         src_clk,
    input  logic [W-1:0] src_time,    // the time at the edge that accepts src_update
    input  logic         src_update,  // request an update (one source clock; ignored while src_busy)
    output logic         src_busy,    // a request is in flight
    // destination (fast datapath) domain
    input  logic         dst_clk,
    output logic [W-1:0] time_o,      // the destination's time; registered
    output logic [15:0]  epoch,       // counts updates (wraps); a stamp pair is comparable only inside one epoch
    output logic         upd_p,       // one destination clock: time_o has just stepped
    output logic         valid        // at least one update has been loaded
);
    initial begin
        if (W < 8 || W > 64)           $error("ts_cross: W %0d is outside 8..64", W);
        if (F < 0 || F > 24)           $error("ts_cross: F %0d is outside 0..24", F);
        if (STAGES < 2 || STAGES > 4)  $error("ts_cross: STAGES %0d is outside 2..4", STAGES);
        if (ASTAGES < 2 || ASTAGES > 4) $error("ts_cross: ASTAGES %0d is outside 2..4", ASTAGES);
        if (INC == 0)                  $error("ts_cross: INC is zero");
        if (SRC_INC == 0)              $error("ts_cross: SRC_INC is zero");
    end

    // ---------------------------------------------------------------- source side: sample, send, wait for the acknowledge, release
    logic [W-1:0] hold = '0;          // the value the macro takes: stable from the request until the acknowledge has come and gone
    logic         send = 1'b0;
    logic         rcv;
    always_ff @(posedge src_clk) begin
        if (!send && !rcv) begin
            if (src_update) begin hold <= src_time + W'(SRC_INC); send <= 1'b1; end
        end else if (send && rcv) begin
            send <= 1'b0;                                     // acknowledged: drop the request, then wait for rcv to fall
        end
    end
    assign src_busy = send | rcv;

    // ---------------------------------------------------------------- AMD's handshake macro
    logic [W-1:0] dout;
    logic         dreq;
    logic         dack = 1'b0;
    xpm_cdc_handshake #(.DEST_EXT_HSK(1), .DEST_SYNC_FF(STAGES), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_SYNC_FF(ASTAGES), .WIDTH(W)) u_hs (
        .src_clk(src_clk), .src_in(hold), .src_send(send), .src_rcv(rcv),
        .dest_clk(dst_clk), .dest_out(dout), .dest_req(dreq), .dest_ack(dack));

    // ---------------------------------------------------------------- destination side: the free-running counter and the load
    // The macro's data is valid with dest_req, which comes (STAGES + 1) to (STAGES + 2) destination clocks after the macro takes the data (one more when the first
    // stage resolves late). The load happens on the clock after dest_req rises, so the value is (STAGES + 2) periods old on average: that is what the load adds,
    // the middle of the window (STAGES + 1, STAGES + 3].
    localparam int AW = W + F;
    localparam logic [AW-1:0] LAT = AW'(STAGES + 2) * AW'(INC);
    logic [AW-1:0] acc = '0;
    logic [15:0]   ep = 16'd0;
    logic          vld = 1'b0, up = 1'b0, dreq_q = 1'b0;
    logic          new_req;
    assign new_req = dreq & ~dreq_q;
    always_ff @(posedge dst_clk) begin
        dreq_q <= dreq;
        dack   <= dreq;                                       // follows the request, and falls after it (the macro's protocol with DEST_EXT_HSK = 1)
        up     <= new_req;
        if (new_req) begin
            acc <= (AW'(dout) << F) + LAT;
            ep  <= ep + 16'd1;
            vld <= 1'b1;
        end else begin
            acc <= acc + AW'(INC);
        end
    end
    assign time_o = acc[F +: W];
    assign epoch  = ep;
    assign upd_p  = up;
    assign valid  = vld;
endmodule
