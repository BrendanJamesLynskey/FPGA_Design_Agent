// clk_dsp side control: takes CLEAR/RUN commands from the register side (handshake destination), reads the
// input FIFO, feeds the FIR datapath, writes the output FIFO and keeps small event counters that the
// register side reads back through Gray-coded crossings.
module p4_fir_dsp_ctl (
    input  logic        clk,
    input  logic        rst,
    // command handshake destination: {clear, run, snapshot[10:0]}
    input  logic        dest_req,
    input  logic [12:0] dest_out,
    output logic        dest_ack,
    // input FIFO (first word fall through)
    input  logic        in_empty,
    input  logic [15:0] in_dout,
    output logic        in_rd_en,
    // output FIFO
    input  logic [11:0] out_wr_count,
    input  logic        out_wr_busy,
    output logic        out_fifo_rst,
    output logic        out_wr_en,
    output logic [15:0] out_din,
    // event counters (modulo), crossed to the register side
    output logic [4:0]  cnt_pop,
    output logic [4:0]  cnt_sat,
    output logic [4:0]  cnt_out,
    output logic [3:0]  cnt_dn
);
    typedef enum logic [2:0] {S_QUIET, S_IDLE, S_START, S_RUN, S_FIN, S_CLR, S_FRST, S_DRAIN} st_t;
    st_t state;

    logic [7:0]  q_cnt;
    logic [2:0]  st_cnt;
    logic [4:0]  fin_cnt;
    logic [5:0]  fr_cnt;
    logic        taken;
    logic        ack_q;
    logic        ack_set;
    logic        run_active;
    logic        hclr;
    logic [10:0] snap;
    logic [10:0] rd_tot;
    logic [10:0] budget;
    logic [15:0] x_q;
    logic        xv_q;
    logic        y_valid;
    logic [15:0] y;
    logic        y_sat;

    logic        accept;
    logic        take;
    logic        take_clr;
    logic        issue;
    logic        drain_pop;
    logic        drained;
    logic [10:0] room;

    assign accept    = (state == S_IDLE) || (state == S_START) || (state == S_RUN) || (state == S_FIN);
    assign take      = dest_req && !taken;
    assign take_clr  = take && accept && dest_out[12];
    assign issue     = (state == S_RUN) && !in_empty && (budget != 11'd0);
    assign drain_pop = (state == S_DRAIN) && (rd_tot != snap) && !in_empty;
    assign drained   = (rd_tot == snap) && !out_wr_busy;
    assign in_rd_en  = issue || drain_pop;
    assign room      = (out_wr_count >= 12'd1024) ? 11'd0 : (11'd1024 - out_wr_count[10:0]);
    assign out_wr_en = y_valid;
    assign out_din   = y;
    assign dest_ack  = ack_q;

    // acknowledge: a command is acknowledged when it is accepted (RUN) or complete (CLEAR); commands that
    // arrive in the post-reset quiet period are acknowledged and ignored.
    always_comb begin
        ack_set = 1'b0;
        if (take && (state == S_QUIET)) ack_set = 1'b1;
        if (take && accept && !dest_out[12]) ack_set = 1'b1;
        if ((state == S_DRAIN) && drained) ack_set = 1'b1;
    end

    always_ff @(posedge clk) begin
        taken        <= dest_req;
        hclr         <= rst || (state == S_CLR);
        out_fifo_rst <= rst || (state == S_FRST);
        x_q          <= in_dout;
        xv_q         <= issue && !rst;
        if (rst) begin
            state      <= S_QUIET;
            q_cnt      <= 8'd0;
            st_cnt     <= 3'd0;
            fin_cnt    <= 5'd0;
            fr_cnt     <= 6'd0;
            ack_q      <= 1'b0;
            run_active <= 1'b0;
            snap       <= 11'd0;
            rd_tot     <= 11'd0;
            budget     <= 11'd0;
            cnt_pop    <= 5'd0;
            cnt_sat    <= 5'd0;
            cnt_out    <= 5'd0;
            cnt_dn     <= 4'd0;
        end else begin
            if (!dest_req)    ack_q <= 1'b0;
            else if (ack_set) ack_q <= 1'b1;
            if (in_rd_en) rd_tot <= rd_tot + 11'd1;
            cnt_pop <= cnt_pop + {4'd0, in_rd_en};
            cnt_out <= cnt_out + {4'd0, y_valid};
            cnt_sat <= cnt_sat + {4'd0, y_valid & y_sat};

            case (state)
                S_QUIET: begin
                    q_cnt <= q_cnt + 8'd1;
                    if (q_cnt == 8'd255) state <= S_IDLE;
                end
                S_START: begin
                    // wait for the output FIFO count to settle, then fix the room for this run
                    st_cnt <= st_cnt + 3'd1;
                    if (st_cnt == 3'd4 && !take_clr) begin
                        if (in_empty || room == 11'd0) begin
                            cnt_dn     <= cnt_dn + 4'd1;
                            run_active <= 1'b0;
                            state      <= S_IDLE;
                        end else begin
                            budget <= room;
                            state  <= S_RUN;
                        end
                    end
                end
                S_RUN: begin
                    if (issue) budget <= budget - 11'd1;
                    if (in_empty || budget == 11'd0) begin
                        fin_cnt <= 5'd0;
                        state   <= S_FIN;
                    end
                end
                S_FIN: begin
                    fin_cnt <= fin_cnt + 5'd1;
                    if (fin_cnt == 5'd15 && !take_clr) begin
                        cnt_dn     <= cnt_dn + 4'd1;
                        run_active <= 1'b0;
                        state      <= S_IDLE;
                    end
                end
                S_CLR: begin
                    fr_cnt <= 6'd0;
                    state  <= S_FRST;
                end
                S_FRST: begin
                    // output FIFO reset held for 32 clocks
                    fr_cnt <= fr_cnt + 6'd1;
                    if (fr_cnt == 6'd31) state <= S_DRAIN;
                end
                S_DRAIN: begin
                    if (drained) state <= S_IDLE;
                end
                default: ;
            endcase

            if (take && accept) begin
                if (dest_out[12]) begin
                    // CLEAR: abort a run in progress (it still counts as ended), reset the output FIFO and drop
                    // the input samples that were in the FIFO when CLEAR was written (snapshot of the push count)
                    snap <= dest_out[10:0];
                    if (run_active) begin
                        cnt_dn     <= cnt_dn + 4'd1;
                        run_active <= 1'b0;
                    end
                    state <= S_CLR;
                end else if (dest_out[11]) begin
                    if (state == S_IDLE) begin
                        run_active <= 1'b1;
                        st_cnt     <= 3'd0;
                        state      <= S_START;
                    end else begin
                        cnt_dn <= cnt_dn + 4'd1;   // RUN while a run is active: it ends at once
                    end
                end
            end
        end
    end

    p4_fir_dsp_pipe u_pipe (
        .clk(clk), .hclr(hclr), .x_valid(xv_q), .x(x_q),
        .y_valid(y_valid), .y(y), .y_sat(y_sat)
    );
endmodule
