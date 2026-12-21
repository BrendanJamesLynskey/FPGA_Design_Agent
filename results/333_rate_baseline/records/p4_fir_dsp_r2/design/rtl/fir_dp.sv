// fir_dp: datapath control, clk_dp domain only.
// A command from the bus domain arrives as cmd_req (one-clock pulse, the handshake's dest_req) with
// cmd_data = {clear, run, budget[10:0]}; cmd_data is the handshake's held output (run_count_stg).
//   clear: abort the run, zero history / counters, reset the output FIFO (out_rst held 31 clocks).
//          Order chosen when one command holds both: CLEAR first, then RUN.
//   run:   run_count is loaded from run_count_stg only when the command arrives (commit). The run drains the
//          input FIFO (also samples pushed while running) until it has been empty for 4 clocks or run_count
//          samples were taken (run_count = free space of the output FIFO), then waits for the pipeline to
//          empty and counts one end event (end_cnt).
// Every RUN command gives exactly one end event (also when CLEAR aborts it), so the bus domain can
// compare its launch count with end_cnt.
module fir_dp (
    input  logic        clk,
    input  logic        rst,
    input  logic        cmd_req,
    input  logic [12:0] cmd_data,
    input  logic [15:0] in_dout,
    input  logic        in_empty,
    input  logic        in_busy,
    output logic        in_rd_en,
    output logic        out_wr_en,
    output logic [15:0] out_din,
    input  logic        out_busy,
    input  logic        out_full,
    output logic        out_rst,
    output logic [10:0] in_rd_cnt,
    output logic [10:0] out_wr_cnt,
    output logic [31:0] done_cnt,
    output logic [31:0] sat_cnt,
    output logic [3:0]  end_cnt
);
    localparam logic [1:0] S_IDLE  = 2'd0;
    localparam logic [1:0] S_RUN   = 2'd1;
    localparam logic [1:0] S_DRAIN = 2'd2;

    logic [1:0]  st;
    logic        run_req, cnt_nz;
    logic [10:0] run_count;
    logic [4:0]  clr_cnt;
    logic [1:0]  idle_cnt;
    logic [3:0]  dcnt;
    logic        p_v, p_sat;
    logic [15:0] p_y;

    wire [10:0] run_count_stg = cmd_data[10:0];
    wire clr_act   = (clr_cnt != 5'd0);
    wire cmd_clear = cmd_req & cmd_data[12];
    wire cmd_run   = cmd_req & cmd_data[11];
    wire rd_ok     = (st == S_RUN) & ~in_empty & ~in_busy & cnt_nz & ~clr_act;
    wire finish    = (st == S_DRAIN) & (dcnt == 4'd10);
    wire abort     = cmd_clear & ((st != S_IDLE) | run_req);
    wire end_inc   = finish | abort;

    assign in_rd_en  = rd_ok;
    assign out_rst   = rst | clr_act;
    assign out_din   = p_y;
    assign out_wr_en = p_v & ~out_busy & ~out_full & ~clr_act;

    fir_pipe u_pipe (
        .clk     (clk),
        .clr     (rst | clr_act),
        .in_v    (rd_ok),
        .in_x    (in_dout),
        .out_v   (p_v),
        .out_y   (p_y),
        .out_sat (p_sat)
    );

    always_ff @(posedge clk) begin
        if (rst) begin
            st         <= S_IDLE;
            run_req    <= 1'b0;
            cnt_nz     <= 1'b0;
            run_count  <= 11'd0;
            clr_cnt    <= 5'd0;
            idle_cnt   <= 2'd0;
            dcnt       <= 4'd0;
            end_cnt    <= 4'd0;
            in_rd_cnt  <= 11'd0;
            out_wr_cnt <= 11'd0;
            done_cnt   <= 32'd0;
            sat_cnt    <= 32'd0;
        end else begin
            if (clr_act) clr_cnt <= clr_cnt - 5'd1;
            if (end_inc) end_cnt <= end_cnt + 4'd1;

            if (clr_act) begin
                in_rd_cnt  <= 11'd0;
                out_wr_cnt <= 11'd0;
                done_cnt   <= 32'd0;
                sat_cnt    <= 32'd0;
            end else begin
                if (rd_ok)            in_rd_cnt  <= in_rd_cnt + 11'd1;
                if (out_wr_en)        out_wr_cnt <= out_wr_cnt + 11'd1;
                if (p_v)              done_cnt   <= done_cnt + 32'd1;
                if (p_v & p_sat)      sat_cnt    <= sat_cnt + 32'd1;
            end

            case (st)
                S_IDLE: begin
                    if (run_req && !clr_act && !out_busy) begin
                        st       <= S_RUN;
                        run_req  <= 1'b0;
                        cnt_nz   <= (run_count != 11'd0);
                        idle_cnt <= 2'd0;
                    end
                end
                S_RUN: begin
                    if (rd_ok) begin
                        run_count <= run_count - 11'd1;
                        cnt_nz    <= (run_count != 11'd1);
                    end
                    if (!cnt_nz) begin
                        st   <= S_DRAIN;
                        dcnt <= 4'd0;
                    end else if (in_empty | in_busy) begin
                        if (idle_cnt == 2'd3) begin
                            st   <= S_DRAIN;
                            dcnt <= 4'd0;
                        end else begin
                            idle_cnt <= idle_cnt + 2'd1;
                        end
                    end else begin
                        idle_cnt <= 2'd0;
                    end
                end
                S_DRAIN: begin
                    dcnt <= dcnt + 4'd1;
                    if (dcnt == 4'd10) st <= S_IDLE;
                end
                default: st <= S_IDLE;
            endcase

            // commands override the state machine
            if (cmd_clear) begin
                clr_cnt <= 5'd31;
                st      <= S_IDLE;
                run_req <= 1'b0;
            end
            if (cmd_run) begin
                run_req   <= 1'b1;
                run_count <= run_count_stg;
            end
        end
    end
endmodule
