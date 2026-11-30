// ts_cross: a time value crossing from the time-of-day (PTP) clock domain into a fast datapath domain (brief 252; Edwards 2026 ch. 5.8 and ch. 14, written from scratch).
//
// The datapath never reads the other domain's counter. It owns a FREE-RUNNING time counter in its own clock (acc, advanced by INC every clock), and the time domain
// sends a time value now and then through a request/acknowledge handshake; the datapath loads it, plus the transit time it expects, into the counter. Between
// updates the counter runs on the datapath clock, so a timestamp costs no crossing and no latency on the fast path.
//
// Contract (read DATASHEET.md before use):
//   * src_time is the time at the source clock edge that accepts src_update, in the unit set by INC (a time_unit per datapath clock = INC / 2^F). It is read at that edge
//     only, so it may be any counter value; it is NOT crossed bit by bit.
//   * src_update is one source clock wide and is ignored while src_busy (a request is in flight until the acknowledge returns).
//   * time_o steps at an update: it can step forwards or BACKWARDS by the accumulated error. Do not subtract two stamps that were taken in different epochs
//     (epoch counts updates); the accuracy bound is in DATASHEET.md.
//   * No reset input (reset model: reprogram): every register loads its initial value at configuration, both domains together.
// The crossings: req and ack are toggles through ASYNC_REG chains (a level crossing); data is a multi-bit bus read by the destination only when the request
// has arrived (STAGES >= 2 destination clocks after it changed), a handshake. Constraints: constraints/ts_cross.tcl.
module ts_cross #(
    parameter int              W      = 64,            // bits of the time value, in time units (8 to 64)
    parameter int              F      = 16,            // fractional bits of the per-clock increment (0 to 24)
    parameter longint unsigned INC    = 406720388,     // time units per destination clock x 2^F (default: 6206.0606 ps x 2^16, the 161.1328125 MHz user clock, unit ps)
    parameter int              STAGES = 2,             // synchroniser stages for the request, in destination clocks (2 to 4)
    parameter int              ASTAGES = 2             // synchroniser stages for the acknowledge, in source clocks (2 to 4)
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
    end

    // ---------------------------------------------------------------- source side: sample, toggle, wait for the acknowledge
    (* TS_CROSS = "data" *)   logic [W-1:0] data = '0;      // held from the request until the next one: read by the destination only after the request has crossed
    (* TS_CROSS = "toggle" *) logic         req  = 1'b0;
    (* ASYNC_REG = "TRUE" *)  logic [ASTAGES-1:0] ak = '0;
    logic ack_s;                      // the acknowledge, in the source domain
    logic ack_d = 1'b0;               // destination side's acknowledge toggle (set below)
    logic busy = 1'b0;
    always_ff @(posedge src_clk) ak <= {ak[ASTAGES-2:0], ack_d};
    assign ack_s = ak[ASTAGES-1];
    always_ff @(posedge src_clk) begin
        if (!busy) begin
            if (src_update) begin data <= src_time; req <= ~req; busy <= 1'b1; end
        end else if (ack_s == req) busy <= 1'b0;
    end
    assign src_busy = busy;

    // ---------------------------------------------------------------- destination side
    (* ASYNC_REG = "TRUE" *) logic [STAGES-1:0] rq = '0;
    always_ff @(posedge dst_clk) rq <= {rq[STAGES-2:0], req};
    logic rq_q = 1'b0;
    logic new_req;
    assign new_req = rq[STAGES-1] ^ rq_q;

    // transit time the load adds: (STAGES + 1) destination clocks, the middle of the window (STAGES, STAGES + 2] that the request takes from the source edge to the load edge
    // (one clock more than the nominal (STAGES, STAGES + 1] for a first stage that resolves late)
    localparam int AW = W + F;
    localparam logic [AW-1:0] LAT = AW'(STAGES + 1) * AW'(INC);
    logic [AW-1:0] acc = '0;
    logic [15:0]   ep = 16'd0;
    logic          vld = 1'b0, up = 1'b0;
    always_ff @(posedge dst_clk) begin
        rq_q <= rq[STAGES-1];
        up   <= new_req;
        if (new_req) begin
            acc   <= (AW'(data) << F) + LAT;
            ep    <= ep + 16'd1;
            vld   <= 1'b1;
            ack_d <= rq[STAGES-1];
        end else begin
            acc <= acc + AW'(INC);
        end
    end
    assign time_o = acc[F +: W];
    assign epoch  = ep;
    assign upd_p  = up;
    assign valid  = vld;
endmodule
