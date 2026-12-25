// fir32_core: register core of the 32-tap symmetric FIR (clk = clk_25 bus domain) with the
// clk_dp datapath behind FIFOs and handshakes.
//
// Reading chosen where the spec leaves two readings (no gap-report note in the request):
//  * Counts: STATUS input/output FIFO counts are kept on the clk_25 side. IN_PUSH adds 1 at once;
//    the samples a run took (n) are taken off the input count, and added to the output count, when
//    the run's completion arrives, so during a run the counts are the values from before the run
//    plus the pushes. IN_PUSH is judged against that count, so a push while BUSY is accepted
//    when the count is below 1024, which can refuse a push the physical FIFO could already take.
//  * A push goes through a 32-entry skid buffer into the input FIFO, so a push right after CLEAR
//    (the FIFO is in reset for a few clocks) is kept, not lost.
//  * A run takes min(input samples, output room fixed at RUN time); pops during the run do not add room.
//  * BUSY returns to 0 when the completion has arrived and the outputs are readable (about 6 clk_25
//    clocks after the last output is written); after a partial run it also returns to 0.
//  * CLEAR also discards a run's completion that is still on its way (guard time GUARD clocks), so a
//    RUN written within GUARD clocks after CLEAR starts after the guard; BUSY reads 1 meanwhile.
//  * OUT_POP is taken at h_re (the pop happens on the read strobe).
//  * BUILD: USR_ACCESS data is static after configuration; it crosses from the CCLK domain into clk
//    through xpm_cdc_array_single and is read as is (DATAVALID is not used).
module fir32_core #(
    parameter int N_TAPS      = 32,
    parameter int DATA_WIDTH  = 16,
    parameter int COEF_WIDTH  = 16,
    parameter int FIFO_DEPTH  = 1024,
    parameter int OUT_SHIFT   = 15,
    parameter int ROUND_CONST = 16384,
    parameter int DESIGN_ID   = 546570241
) (
    input  logic        clk,          // clk_25: register bus clock
    input  logic        clk_dp,       // 250 MHz datapath clock
    input  logic        rst,          // active high, synchronous to clk
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam int CNTW = $clog2(FIFO_DEPTH) + 1;
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_CTRL = 12'h010,
                            A_PUSH = 12'h014, A_POP = 12'h018, A_STATUS = 12'h01C, A_SAT = 12'h020,
                            A_DONE = 12'h024;
    localparam logic [2:0] CLR_HOLD  = 3'd4;    // clocks the datapath-side reset and FIFO resets are held after CLEAR
    localparam logic [4:0] GUARD     = 5'd24;   // clocks after CLEAR/reset in which a stale completion may still arrive
    localparam logic [2:0] APPLY_DLY = 3'd6;    // clocks from completion to BUSY low (outputs visible in the FIFO)

    // ------------------------------------------------------------ state (clk)
    logic busy, pend_cmd, comp_pend;
    logic [CNTW-1:0] in_cnt, out_cnt, cmd_budget, budget_snap, comp_n, comp_s;
    logic [31:0] scratch, sat_cnt, done_cnt, build_q;
    logic [2:0]  clr_cnt, apply_cnt;
    logic [4:0]  guard;
    logic        pw_en;
    logic [DATA_WIDTH-1:0] pw_data;
    logic [DATA_WIDTH-1:0] sk_mem [32];   // push skid buffer
    logic [5:0]  sk_w, sk_r;
    logic        arst_q;      // FIFO reset and drain gate (synchronous use)
    logic        arst_a_q;    // same value, source of the asynchronous reset into clk_dp
    logic        rst_a_q;     // system reset only, source of the asynchronous hard reset into clk_dp
    logic        cmd_send;
    typedef enum logic [1:0] {S_IDLE, S_SEND, S_WAIT} sstate_t;
    sstate_t cs;

    // FIFO / handshake wires
    logic in_full, in_wr_busy, in_empty, in_rd_busy, in_rd_en;
    logic out_full, out_wr_busy, out_empty, out_rd_busy, out_wr_en;
    logic [DATA_WIDTH-1:0] in_dout, out_dout, out_din;
    logic cmd_rcv, cmd_req, comp_req, comp_send, comp_rcv;
    logic [CNTW-1:0] cmd_dout;
    logic [2*CNTW-1:0] comp_data, comp_dout;
    logic rst_dp, rst_dp_hard;

    assign led            = {1'b0, busy};
    assign sfp_tx_disable = 1'b1;

    // ------------------------------------------------------------ decode
    wire we_ctrl  = h_we && (h_addr == A_CTRL);
    wire clr_req  = we_ctrl && h_wdata[0];                 // CLEAR wins over RUN in the same write
    wire run_req  = we_ctrl && h_wdata[1] && !h_wdata[0];
    wire push_req = h_we && (h_addr == A_PUSH);
    wire sk_full  = ((sk_w - sk_r) == 6'd32);
    wire sk_empty = (sk_w == sk_r);
    wire push_acc = push_req && (in_cnt < CNTW'(FIFO_DEPTH)) && !sk_full;
    wire drain    = !sk_empty && !in_wr_busy && !in_full && !arst_q;
    wire run_ok   = run_req && !busy && (in_cnt != '0) && (out_cnt != CNTW'(FIFO_DEPTH));
    wire pop_hit  = h_re && (h_addr == A_POP) && (out_cnt != '0) && !out_empty && !out_rd_busy;
    wire apply    = comp_pend && (apply_cnt == 3'd0);
    wire [CNTW-1:0] n_apply = apply ? comp_n : '0;

    // ------------------------------------------------------------ register core
    always_ff @(posedge clk) begin
        pw_en   <= drain;
        pw_data <= sk_mem[sk_r[4:0]];
        if (push_acc) sk_mem[sk_w[4:0]] <= h_wdata[DATA_WIDTH-1:0];
        if (clr_cnt != 3'd0) clr_cnt <= clr_cnt - 3'd1;
        if (guard != 5'd0)   guard   <= guard - 5'd1;
        if (rst) begin
            busy <= 1'b0; pend_cmd <= 1'b0; comp_pend <= 1'b0;
            in_cnt <= '0; out_cnt <= '0; cmd_budget <= '0; budget_snap <= '0; comp_n <= '0; comp_s <= '0;
            scratch <= '0; sat_cnt <= '0; done_cnt <= '0; apply_cnt <= '0;
            clr_cnt <= CLR_HOLD; guard <= GUARD; pw_en <= 1'b0; sk_w <= '0; sk_r <= '0;
            cs <= S_IDLE; cmd_send <= 1'b0; h_rdata <= '0;
        end else begin
            // writes
            if (h_we && (h_addr == A_SCRATCH)) scratch <= h_wdata;
            // push skid and counts
            if (push_acc) sk_w <= sk_w + 6'd1;
            if (drain)    sk_r <= sk_r + 6'd1;
            in_cnt  <= in_cnt + CNTW'(push_acc) - n_apply;
            out_cnt <= out_cnt + n_apply - CNTW'(pop_hit);
            // RUN accepted: BUSY at once, command sent when the sender is free
            if (run_ok) begin
                busy <= 1'b1; pend_cmd <= 1'b1;
                cmd_budget <= CNTW'(FIFO_DEPTH) - out_cnt;
            end
            // command sender (handshake clk -> clk_dp), not cleared by CLEAR so a started transfer completes
            case (cs)
                S_IDLE: if (pend_cmd && (guard == 5'd0) && !cmd_rcv) begin
                    budget_snap <= cmd_budget; cmd_send <= 1'b1; pend_cmd <= 1'b0; cs <= S_SEND;
                end
                S_SEND: if (cmd_rcv) begin cmd_send <= 1'b0; cs <= S_WAIT; end
                default: if (!cmd_rcv) cs <= S_IDLE;
            endcase
            // completion from the datapath: accepted only for a run whose command was sent
            if (comp_req && busy && !pend_cmd && !comp_pend && (guard == 5'd0)) begin
                comp_pend <= 1'b1; apply_cnt <= APPLY_DLY;
                comp_n <= comp_dout[CNTW-1:0]; comp_s <= comp_dout[2*CNTW-1:CNTW];
            end
            if (comp_pend) begin
                if (apply_cnt != 3'd0) apply_cnt <= apply_cnt - 3'd1;
                else begin
                    comp_pend <= 1'b0; busy <= 1'b0;
                    sat_cnt  <= sat_cnt  + 32'(comp_s);
                    done_cnt <= done_cnt + 32'(comp_n);
                end
            end
            // CLEAR: stop the run, empty the FIFOs (their resets), zero history (datapath reset) and counters
            if (clr_req) begin
                busy <= 1'b0; pend_cmd <= 1'b0; comp_pend <= 1'b0;
                in_cnt <= '0; out_cnt <= '0; sat_cnt <= '0; done_cnt <= '0;
                sk_w <= '0; sk_r <= '0; pw_en <= 1'b0;
                clr_cnt <= CLR_HOLD; guard <= GUARD;
            end
            // read port: value shown one clock after h_re and held until the next h_re
            if (h_re) begin
                case (h_addr)
                    A_ID:      h_rdata <= 32'(DESIGN_ID);
                    A_BUILD:   h_rdata <= build_q;
                    A_SCRATCH: h_rdata <= scratch;
                    A_POP:     h_rdata <= pop_hit ? {1'b1, 15'd0, out_dout} : 32'd0;
                    A_STATUS:  h_rdata <= {12'(out_cnt), 4'd0, 12'(in_cnt), 3'd0, busy};
                    A_SAT:     h_rdata <= sat_cnt;
                    A_DONE:    h_rdata <= done_cnt;
                    default:   h_rdata <= 32'd0;   // CTRL, IN_PUSH and unmapped read 0
                endcase
            end
        end
    end

    // reset towards the datapath: system reset or CLEAR, held CLR_HOLD clocks
    always_ff @(posedge clk) begin
        arst_q   <= rst || (clr_cnt != 3'd0);
        arst_a_q <= rst || (clr_cnt != 3'd0);
        rst_a_q  <= rst;
    end

    // BUILD: the bitstream's USR_ACCESS word (static after configuration), crossed from CCLK
    logic [31:0] usr_data;
    logic        usr_valid;
    USR_ACCESSE2 u_usr (.DATA(usr_data), .DATAVALID(usr_valid));
    xpm_cdc_array_single #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(32)) u_build_cdc (
        .src_clk(1'b0), .src_in(usr_data), .dest_clk(clk), .dest_out(build_q));
    wire unused_usr_valid = &{1'b0, usr_valid};

    // ------------------------------------------------------------ crossings
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_dp (
        .dest_clk(clk_dp), .src_arst(arst_a_q), .dest_arst(rst_dp));
    xpm_cdc_async_rst #(.DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .RST_ACTIVE_HIGH(1)) u_rst_dp_hard (
        .dest_clk(clk_dp), .src_arst(rst_a_q), .dest_arst(rst_dp_hard));

    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1),
                        .SRC_SYNC_FF(4), .WIDTH(CNTW)) u_cmd (
        .src_clk(clk), .src_in(budget_snap), .src_send(cmd_send), .src_rcv(cmd_rcv),
        .dest_clk(clk_dp), .dest_out(cmd_dout), .dest_req(cmd_req), .dest_ack(1'b0));

    xpm_cdc_handshake #(.DEST_EXT_HSK(0), .DEST_SYNC_FF(4), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1),
                        .SRC_SYNC_FF(4), .WIDTH(2*CNTW)) u_comp (
        .src_clk(clk_dp), .src_in(comp_data), .src_send(comp_send), .src_rcv(comp_rcv),
        .dest_clk(clk), .dest_out(comp_dout), .dest_req(comp_req), .dest_ack(1'b0));

    // input FIFO: written on clk (IN_PUSH via the skid), read on clk_dp
    in_fifo #(.DEPTH(FIFO_DEPTH), .WIDTH(DATA_WIDTH), .CNTW(CNTW)) u_in_fifo (
        .rst(arst_q), .wr_clk(clk), .wr_en(pw_en), .din(pw_data), .full(in_full), .wr_rst_busy(in_wr_busy),
        .rd_clk(clk_dp), .rd_en(in_rd_en), .dout(in_dout), .empty(in_empty), .rd_rst_busy(in_rd_busy));

    // output FIFO: written on clk_dp (results), read on clk (OUT_POP)
    out_fifo #(.DEPTH(FIFO_DEPTH), .WIDTH(DATA_WIDTH), .CNTW(CNTW)) u_out_fifo (
        .rst(rst_dp), .wr_clk(clk_dp), .wr_en(out_wr_en), .din(out_din), .full(out_full), .wr_rst_busy(out_wr_busy),
        .rd_clk(clk), .rd_en(pop_hit), .dout(out_dout), .empty(out_empty), .rd_rst_busy(out_rd_busy));

    // ------------------------------------------------------------ datapath (clk_dp)
    fir32_dp #(.DATA_WIDTH(DATA_WIDTH), .N_TAPS(N_TAPS), .COEF_WIDTH(COEF_WIDTH), .OUT_SHIFT(OUT_SHIFT),
               .ROUND_CONST(ROUND_CONST), .CNTW(CNTW)) u_dp (
        .clk(clk_dp), .rst(rst_dp), .rst_hard(rst_dp_hard),
        .cmd_req(cmd_req), .cmd_budget(cmd_dout),
        .in_empty(in_empty), .in_rd_busy(in_rd_busy), .in_dout(in_dout), .in_rd_en(in_rd_en),
        .out_full(out_full), .out_busy(out_wr_busy), .out_wr_en(out_wr_en), .out_din(out_din),
        .comp_rcv(comp_rcv), .comp_send(comp_send), .comp_data(comp_data));
endmodule
