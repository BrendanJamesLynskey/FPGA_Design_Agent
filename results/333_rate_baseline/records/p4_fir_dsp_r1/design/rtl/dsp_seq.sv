// dsp_seq: clk_dsp-domain run sequencer. Takes a command {clear, count} from the clk domain, streams `count`
// samples from the input FIFO through fir_dsp into the output FIFO, then reports SAT_COUNT back (run done).
// CLEAR aborts a run, zeroes the filter history and SAT_COUNT and resets the output FIFO.
// A reset of the domain runs the same clear sequence.
module dsp_seq (
    input  logic        clk,
    input  logic        rst,             // clk_dsp domain reset (synchronous use)
    // command from the clk domain (four-phase handshake destination side)
    input  logic        cmd_req,
    input  logic [11:0] cmd_data,
    // input FIFO read side
    input  logic [15:0] in_dout,
    input  logic        in_empty,
    input  logic        in_rd_rst_busy,
    output logic        in_rd_en,
    // output FIFO write side
    input  logic        out_full,
    input  logic        out_wr_rst_busy,
    output logic        out_wr_en,
    output logic [15:0] out_din,
    output logic        out_rst,
    // done snapshot to the clk domain (four-phase handshake source side)
    input  logic        done_rcv,
    output logic        done_send,
    output logic [31:0] done_data
);
    typedef enum logic [1:0] {S_IDLE, S_RUN, S_FIN, S_CLR} st_t;
    typedef enum logic [1:0] {D_IDLE, D_SEND, D_LOW} dt_t;

    st_t         st;
    dt_t         snd;
    logic        pend;
    logic [11:0] pdat;
    logic [10:0] rd_left, out_left;
    logic [5:0]  clr_cnt;
    logic [31:0] sat_cnt;
    logic        clr_r, x_v;
    logic [15:0] x_d;
    logic        y_v, y_sat;
    logic [15:0] y_d;

    fir_dsp u_fir (
        .clk(clk), .clr(clr_r), .x_v(x_v), .x_d(x_d), .y_v(y_v), .y_d(y_d), .y_sat(y_sat)
    );

    logic res_w;
    assign in_rd_en  = (st == S_RUN) && (rd_left != 11'd0) && !in_empty && !in_rd_rst_busy;
    assign res_w     = y_v && (st == S_RUN) && !out_full;
    assign out_wr_en = res_w;
    assign out_din   = y_d;

    always_ff @(posedge clk) begin
        x_v   <= in_rd_en;
        x_d   <= in_dout;
        clr_r <= (st == S_CLR);
        out_rst <= rst | ((st == S_CLR) && (clr_cnt >= 6'd16));

        // command capture (the handshake output holds, the request is one clock)
        if (cmd_req) begin
            pend <= 1'b1;
            pdat <= cmd_data;
        end

        // done sender: independent of the main state so a CLEAR never breaks the handshake
        case (snd)
            D_SEND: if (done_rcv) begin done_send <= 1'b0; snd <= D_LOW; end
            D_LOW:  if (!done_rcv) snd <= D_IDLE;
            default: ;
        endcase

        if (rst) begin
            st        <= S_CLR;
            clr_cnt   <= 6'd63;
            pend      <= 1'b0;
            snd       <= D_IDLE;
            done_send <= 1'b0;
            sat_cnt   <= 32'd0;
            rd_left   <= 11'd0;
            out_left  <= 11'd0;
        end else begin
            case (st)
                S_IDLE: begin
                    if (pend) begin
                        pend <= cmd_req;               // a new request in this clock stays pending
                        if (pdat[11]) begin
                            st      <= S_CLR;
                            clr_cnt <= 6'd63;
                        end else if (pdat[10:0] != 11'd0) begin
                            rd_left  <= pdat[10:0];
                            out_left <= pdat[10:0];
                            st       <= S_RUN;
                        end
                    end
                end
                S_RUN: begin
                    if (in_rd_en) rd_left <= rd_left - 11'd1;
                    if (res_w) begin
                        out_left <= out_left - 11'd1;
                        if (y_sat) sat_cnt <= sat_cnt + 32'd1;
                    end
                    if (out_left == 11'd0) st <= S_FIN;
                    if (pend && pdat[11]) begin        // CLEAR aborts the run
                        pend    <= cmd_req;
                        st      <= S_CLR;
                        clr_cnt <= 6'd63;
                    end
                end
                S_FIN: begin
                    if (pend && pdat[11]) begin
                        pend    <= cmd_req;
                        st      <= S_CLR;
                        clr_cnt <= 6'd63;
                    end else if (snd == D_IDLE) begin
                        done_data <= sat_cnt;
                        done_send <= 1'b1;
                        snd       <= D_SEND;
                        st        <= S_IDLE;
                    end
                end
                default: begin                         // S_CLR
                    sat_cnt <= 32'd0;
                    if (clr_cnt != 6'd0) clr_cnt <= clr_cnt - 6'd1;
                    else if (!out_wr_rst_busy && !out_rst) st <= S_IDLE;
                end
            endcase
        end
    end
endmodule
