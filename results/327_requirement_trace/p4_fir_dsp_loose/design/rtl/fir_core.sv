// fir_core: register core of the 32-tap symmetric FIR.
// clk domain: JTAG register port, registers, counters, LEDs, FIFO ends, command/status handshakes.
// dp_clk domain: fir_dp (datapath).  Every crossing is an XPM primitive: two xpm_fifo_async (in fir_fifo),
// two xpm_cdc_handshake, xpm_cdc_async_rst for dp_rst.
//
// Readings chosen where the text allows two:
//  * CLEAR and RUN in the same write: CLEAR wins, RUN is dropped.
//  * CLEAR takes some tens of clocks (datapath abort, both FIFO resets); BUSY is 1 during that time, and an
//    IN_PUSH or RUN written meanwhile is ignored. CLEAR always takes effect, also while busy.
//  * RUN fixes its sample count n = min(input count, 1024 - output count) when written; the input count
//    drops by n at once and the output count rises by n when BUSY falls.
//  * BUSY falls GUARD clocks after the datapath says done, so that the last results are visible at the
//    output FIFO read side.
module fir_core #(
    parameter int FIFO_DEPTH = 1024,
    parameter logic [31:0] DESIGN_ID = 32'h2094_0001
) (
    input  logic        clk,
    input  logic        dp_clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [11:0] A_ID    = 12'h000;
    localparam logic [11:0] A_BUILD = 12'h004;
    localparam logic [11:0] A_SCR   = 12'h008;
    localparam logic [11:0] A_CTRL  = 12'h010;
    localparam logic [11:0] A_PUSH  = 12'h014;
    localparam logic [11:0] A_POP   = 12'h018;
    localparam logic [11:0] A_STAT  = 12'h01C;
    localparam logic [11:0] A_SAT   = 12'h020;
    localparam logic [11:0] A_DONE  = 12'h024;

    localparam logic [10:0] CAP   = 11'(FIFO_DEPTH);
    localparam logic [3:0]  GUARD = 4'd8;

    typedef enum logic [2:0] {CS_IDLE, CS_ACK, CS_RST, CS_BUSYW, CS_EXTRA} cs_t;
    typedef enum logic [1:0] {S_IDLE, S_WAIT, S_DROP} snd_t;

    assign sfp_tx_disable = 1'b1;

    // ---- build stamp ----
    logic        unused_cfgclk, unused_datavalid;
    logic [31:0] build_word;
    USR_ACCESSE2 u_usr (.CFGCLK(unused_cfgclk), .DATA(build_word), .DATAVALID(unused_datavalid));

    // ---- state ----
    logic [31:0] scratch;
    logic [10:0] in_cnt, out_cnt;
    logic [10:0] run_n;
    logic        run_act, clr_act, sticky, guard_act;
    logic [3:0]  guard_cnt;
    logic [31:0] sat_reg, done_reg;
    logic        push_q;
    logic [15:0] push_d;
    logic        cmd_pend, cmd_send, cmd_rcv;
    logic [12:0] cmd_word, cmd_src_in;
    snd_t        snd_st;
    logic [7:0]  clr_sent;
    cs_t         cs;
    logic [3:0]  fr_cnt, ex_cnt;
    logic        fifo_rst;
    logic        st_req_q;
    logic        do_pop;

    // ---- FIFOs ----
    logic [15:0] in_dout, out_dout;
    logic        in_empty, out_empty, in_wr_busy, out_rd_busy;
    logic        unused_in_rd_busy;
    logic        in_rd_en, out_rst, out_wr_en, out_wr_busy;
    logic [15:0] out_din;

    // ---- dp_clk side ----
    logic        dp_rst;
    logic        dp_rst_src;
    logic        cmd_dest_req, st_send, st_rcv, st_dest_req;
    logic [12:0] cmd_dest_out;
    logic [64:0] st_in, st_dest_out;

    // a register in clk feeds the asynchronous reset input of the synchroniser (never rst itself)
    always_ff @(posedge clk) dp_rst_src <= rst;

    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_dprst (
        .dest_arst(dp_rst), .dest_clk(dp_clk), .src_arst(dp_rst_src));

    // command clk -> dp_clk (one request at a time)
    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1),
                        .SRC_SYNC_FF(4), .WIDTH(13)) u_cmd_hs (
        .src_clk(clk), .src_in(cmd_src_in), .src_send(cmd_send), .src_rcv(cmd_rcv),
        .dest_clk(dp_clk), .dest_out(cmd_dest_out), .dest_req(cmd_dest_req), .dest_ack(1'b0));

    // status dp_clk -> clk
    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1),
                        .SRC_SYNC_FF(4), .WIDTH(65)) u_st_hs (
        .src_clk(dp_clk), .src_in(st_in), .src_send(st_send), .src_rcv(st_rcv),
        .dest_clk(clk), .dest_out(st_dest_out), .dest_req(st_dest_req), .dest_ack(1'b0));

    fir_dp u_dp (
        .dp_clk(dp_clk), .dp_rst(dp_rst),
        .cmd_req(cmd_dest_req), .cmd_data(cmd_dest_out),
        .in_empty(in_empty), .in_dout(in_dout), .in_rd_en(in_rd_en),
        .out_rst(out_rst), .out_wr_busy(out_wr_busy), .out_wr_en(out_wr_en), .out_din(out_din),
        .st_send(st_send), .st_in(st_in), .st_rcv(st_rcv));

    fir_fifo u_in_fifo (
        .wr_clk(clk), .rd_clk(dp_clk), .rst(fifo_rst),
        .wr_en(push_q), .din(push_d), .rd_en(in_rd_en), .dout(in_dout), .empty(in_empty),
        .wr_rst_busy(in_wr_busy), .rd_rst_busy(unused_in_rd_busy));

    fir_fifo u_out_fifo (
        .wr_clk(dp_clk), .rd_clk(clk), .rst(out_rst),
        .wr_en(out_wr_en), .din(out_din), .rd_en(do_pop), .dout(out_dout), .empty(out_empty),
        .wr_rst_busy(out_wr_busy), .rd_rst_busy(out_rd_busy));

    // ---- decode ----
    wire        busy      = run_act || clr_act;
    wire        we_scr    = h_we && (h_addr == A_SCR);
    wire        we_ctrl   = h_we && (h_addr == A_CTRL);
    wire        we_push   = h_we && (h_addr == A_PUSH);
    wire        do_clear  = we_ctrl && h_wdata[0];
    wire        run_req   = we_ctrl && h_wdata[1] && !h_wdata[0];
    wire [10:0] room      = 11'd1024 - out_cnt;
    wire [10:0] n_take    = (in_cnt < room) ? in_cnt : room;
    wire        do_run    = run_req && !busy && (n_take != 11'd0);
    wire        do_push   = we_push && !clr_act && (in_cnt < CAP);
    wire        pop_ok    = (out_cnt != 11'd0) && !out_empty;
    wire        guard_fin = guard_act && (guard_cnt == 4'd0);
    wire        st_req    = st_dest_req && !st_req_q;
    wire        st_kind   = st_dest_out[64];

    assign do_pop = h_re && (h_addr == A_POP) && pop_ok;
    assign led = {sticky, busy};

    logic [31:0] rd_val;
    always_comb begin
        rd_val = 32'd0;
        case (h_addr)
            A_ID:    rd_val = DESIGN_ID;
            A_BUILD: rd_val = build_word;
            A_SCR:   rd_val = scratch;
            A_POP:   if (pop_ok) rd_val = {1'b1, 15'd0, out_dout};
            A_STAT:  rd_val = {1'b0, out_cnt, 4'd0, 1'b0, in_cnt, 3'd0, busy};
            A_SAT:   rd_val = sat_reg;
            A_DONE:  rd_val = done_reg;
            default: rd_val = 32'd0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch    <= '0;
            in_cnt     <= '0;
            out_cnt    <= '0;
            run_n      <= '0;
            run_act    <= 1'b0;
            clr_act    <= 1'b1;
            sticky     <= 1'b0;
            guard_act  <= 1'b0;
            guard_cnt  <= '0;
            sat_reg    <= '0;
            done_reg   <= '0;
            push_q     <= 1'b0;
            push_d     <= '0;
            cmd_pend   <= 1'b0;
            cmd_word   <= '0;
            cmd_src_in <= '0;
            cmd_send   <= 1'b0;
            snd_st     <= S_IDLE;
            clr_sent   <= '0;
            cs         <= CS_RST;
            fr_cnt     <= 4'd2;
            ex_cnt     <= '0;
            fifo_rst   <= 1'b1;
            st_req_q   <= 1'b0;
            h_rdata    <= '0;
        end else begin
            st_req_q <= st_dest_req;
            push_q   <= do_push;
            if (do_push) push_d <= h_wdata[15:0];
            if (we_scr) scratch <= h_wdata;
            if (h_re) h_rdata <= rd_val;

            // counts: the input count drops by n at RUN, the output count rises by n when BUSY falls
            in_cnt  <= in_cnt + 11'(do_push) - (do_run ? n_take : 11'd0);
            out_cnt <= out_cnt + (guard_fin ? run_n : 11'd0) - 11'(do_pop);

            // sender of command words to dp_clk
            case (snd_st)
                S_IDLE: begin
                    if (cmd_pend) begin
                        cmd_src_in <= cmd_word;
                        cmd_send   <= 1'b1;
                        cmd_pend   <= 1'b0;
                        snd_st     <= S_WAIT;
                        if (cmd_word[12]) clr_sent <= clr_sent + 8'd1;
                    end
                end
                S_WAIT: begin
                    if (cmd_rcv) begin
                        cmd_send <= 1'b0;
                        snd_st   <= S_DROP;
                    end
                end
                default: begin
                    if (!cmd_rcv) snd_st <= S_IDLE;
                end
            endcase

            // RUN
            if (do_run) begin
                run_act  <= 1'b1;
                run_n    <= n_take;
                cmd_pend <= 1'b1;
                cmd_word <= {2'b00, n_take};
            end

            // messages from the datapath
            if (st_req) begin
                if (!st_kind) begin
                    if (run_act && !clr_act) begin
                        sat_reg   <= st_dest_out[63:32];
                        done_reg  <= st_dest_out[31:0];
                        if (st_dest_out[63:32] != 32'd0) sticky <= 1'b1;
                        guard_act <= 1'b1;
                        guard_cnt <= GUARD;
                    end
                end else begin
                    // ack: every clear command sent so far has been carried out
                    if (cs == CS_ACK && st_dest_out[7:0] == clr_sent && !cmd_pend) begin
                        cs     <= CS_RST;
                        fr_cnt <= 4'd8;
                    end
                end
            end

            if (guard_act) begin
                if (guard_cnt == 4'd0) begin
                    guard_act <= 1'b0;
                    run_act   <= 1'b0;
                end else begin
                    guard_cnt <= guard_cnt - 4'd1;
                end
            end

            // input FIFO reset sequence after a clear
            if (fr_cnt != 4'd0) fr_cnt <= fr_cnt - 4'd1;
            fifo_rst <= (fr_cnt != 4'd0);
            case (cs)
                CS_RST: begin
                    if (fr_cnt == 4'd0 && !fifo_rst) cs <= CS_BUSYW;
                end
                CS_BUSYW: begin
                    if (!in_wr_busy && !out_rd_busy) begin
                        cs     <= CS_EXTRA;
                        ex_cnt <= 4'd4;
                    end
                end
                CS_EXTRA: begin
                    if (ex_cnt == 4'd0) begin
                        cs      <= CS_IDLE;
                        clr_act <= 1'b0;
                    end else begin
                        ex_cnt <= ex_cnt - 4'd1;
                    end
                end
                default: ;
            endcase

            // CLEAR: always takes effect, wins over RUN in the same write
            if (do_clear) begin
                clr_act   <= 1'b1;
                run_act   <= 1'b0;
                guard_act <= 1'b0;
                sticky    <= 1'b0;
                sat_reg   <= '0;
                done_reg  <= '0;
                in_cnt    <= '0;
                out_cnt   <= '0;
                cs        <= CS_ACK;
                cmd_pend  <= 1'b1;
                cmd_word  <= 13'h1000;
            end
        end
    end
endmodule
