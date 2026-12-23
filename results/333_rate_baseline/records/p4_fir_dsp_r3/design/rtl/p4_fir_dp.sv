// clk_dp domain: run sequencer, input-RAM read, FIR, output-RAM write and the event/progress counters.
// Everything that crosses to clk_25 leaves as a counter (gray crossing instances live in p4_fir_dsp_core).
// Reset model reprogram: registers start from their initial values.
module p4_fir_dp (
    input  logic        clk_dp,
    // from clk_25 (already crossed)
    input  logic [15:0] w_dp,       // input samples written so far
    input  logic [3:0]  clr_dp,     // CLEAR events issued
    input  logic [3:0]  run_dp,     // RUN events issued
    input  logic [15:0] pop_dp,     // output pops done
    // input RAM read port (read latency 2)
    output logic [10:0] in_raddr,
    input  logic [15:0] in_rdata,
    // output RAM write port
    output logic        out_we,
    output logic [10:0] out_waddr,
    output logic [15:0] out_wdata,
    // to clk_25 (counters)
    output logic [31:0] prod_o,     // results written (= SAMPLES_DONE source)
    output logic [31:0] sat_o,      // saturated results
    output logic [15:0] cons_o,     // input samples consumed
    output logic [3:0]  rdone_o,    // runs finished or voided
    output logic [3:0]  ack_o       // CLEAR events acknowledged
);
    localparam logic [2:0] S_IDLE = 3'd0, S_RUN = 3'd1, S_ABORT = 3'd2, S_HOLD = 3'd3, S_ACK = 3'd4, S_FIN = 3'd5;
    // settle time before a counter change is announced: longer than the skew between two gray crossings
    localparam logic [5:0] HOLD_CLKS = 6'd40;

    logic [2:0]  state = S_IDLE;
    logic [15:0] r_ptr = 16'd0;
    logic [31:0] prod = 32'd0;
    logic [31:0] sat = 32'd0;
    logic [15:0] cons = 16'd0;
    logic [3:0]  rdone = 4'd0;
    logic [3:0]  ack = 4'd0;
    logic [3:0]  clr_lat = 4'd0;
    logic [3:0]  run_lat = 4'd0;
    logic [3:0]  tgt = 4'd0;
    logic        run_pend = 1'b0;
    logic [2:0]  st_dly = 3'd0;
    logic [15:0] n_snap = 16'd0;
    logic [15:0] obase = 16'd0;
    logic [15:0] popbase = 16'd0;
    logic [15:0] outcnt_r = 16'd0;
    logic [15:0] room_r = 16'd1024;
    logic [15:0] n_r = 16'd0;
    logic [10:0] issue_left = 11'd0;
    logic [10:0] wr_left = 11'd0;
    logic [5:0]  hold = 6'd0;
    logic        v1 = 1'b0;
    logic        v2 = 1'b0;
    logic        abort_r = 1'b1;   // first clock clears the filter history

    logic        y_v;
    logic signed [15:0] y;
    logic        y_sat;

    wire clr_ev = (clr_dp != clr_lat);
    wire run_ev = (run_dp != run_lat);

    assign in_raddr  = r_ptr[10:0];
    assign out_we    = y_v && (state == S_RUN);
    assign out_waddr = prod[10:0];
    assign out_wdata = y;
    assign prod_o    = prod;
    assign sat_o     = sat;
    assign cons_o    = cons;
    assign rdone_o   = rdone;
    assign ack_o     = ack;

    p4_fir_sym u_fir (
        .clk      (clk_dp),
        .flush    (abort_r),
        .in_valid (v2),
        .in_data  (in_rdata),
        .out_valid(y_v),
        .out_data (y),
        .out_sat  (y_sat)
    );

    always_ff @(posedge clk_dp) begin
        // room pipeline: free running, read only at run start (counters are quiet then)
        outcnt_r <= (prod[15:0] - obase) - (pop_dp - popbase);
        room_r   <= 16'd1024 - outcnt_r;
        n_r      <= (n_snap < room_r) ? n_snap : room_r;

        abort_r <= 1'b0;
        v1      <= 1'b0;
        v2      <= v1;
        if (!run_pend) st_dly <= 3'd0;
        else if (st_dly != 3'd7) st_dly <= st_dly + 3'd1;

        if (clr_ev) begin
            // CLEAR (priority over RUN): stop at once, drop the input FIFO content seen so far,
            // forget the filter history, void any RUN seen
            clr_lat    <= clr_dp;
            run_lat    <= run_dp;
            tgt        <= run_dp;
            run_pend   <= 1'b0;
            r_ptr      <= w_dp;
            v1         <= 1'b0;
            v2         <= 1'b0;
            abort_r    <= 1'b1;
            issue_left <= 11'd0;
            wr_left    <= 11'd0;
            state      <= S_ABORT;
        end else begin
            if (run_ev) begin
                // sample count available at the RUN (the pushes before the RUN are already visible)
                run_lat  <= run_dp;
                n_snap   <= w_dp - r_ptr;
                run_pend <= 1'b1;
            end
            case (state)
                S_IDLE: begin
                    if (run_pend && st_dly >= 3'd5) begin
                        run_pend <= 1'b0;
                        if (n_r == 16'd0) begin
                            rdone <= rdone + 4'd1;
                        end else begin
                            issue_left <= n_r[10:0];
                            wr_left    <= n_r[10:0];
                            state      <= S_RUN;
                        end
                    end
                end
                S_RUN: begin
                    if (issue_left != 11'd0) begin
                        issue_left <= issue_left - 11'd1;
                        r_ptr      <= r_ptr + 16'd1;
                        cons       <= cons + 16'd1;
                        v1         <= 1'b1;
                    end
                    if (y_v) begin
                        prod    <= prod + 32'd1;
                        wr_left <= wr_left - 11'd1;
                        if (y_sat) sat <= sat + 32'd1;
                        if (wr_left == 11'd1) begin
                            state <= S_FIN;
                            hold  <= HOLD_CLKS;
                        end
                    end
                end
                S_FIN: begin
                    if (hold != 6'd0) hold <= hold - 6'd1;
                    else begin
                        rdone <= rdone + 4'd1;
                        state <= S_IDLE;
                    end
                end
                S_ABORT: begin
                    // runs voided by the CLEAR count as finished, one per clock
                    if (rdone != tgt) rdone <= rdone + 4'd1;
                    else begin
                        state <= S_HOLD;
                        hold  <= HOLD_CLKS;
                    end
                end
                S_HOLD: begin
                    if (hold != 6'd0) hold <= hold - 6'd1;
                    else begin
                        obase   <= prod[15:0];
                        popbase <= pop_dp;
                        state   <= S_ACK;
                    end
                end
                S_ACK: begin
                    if (ack != clr_lat) ack <= ack + 4'd1;
                    else state <= S_IDLE;
                end
                default: state <= S_IDLE;
            endcase
        end
    end
endmodule
