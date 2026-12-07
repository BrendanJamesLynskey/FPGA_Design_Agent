// nv_wrap_adc.sv: harness wrapper around ip_lib/adc_histogram (brief 293). Same ports toward nv_core as every wrapper:
// `start` (one clock), the LFSR word, registered `fold_v`/`fold_d` words for the signature, and a `fin` level that rises
// after the last word. Inputs of the block come straight from flops of this module; its outputs go into flops here.
//
// Sequence after `start`: one `clear` pulse and a fixed wait of 2*2**BIN_W + 16 clocks (the clear sweep takes 2**BIN_W);
// NCYC clocks of samples (valid unless lfsr[3:0] == 0; the sample holds its previous value when lfsr[9:8] == 0, so that
// back-to-back hits on one bin occur; otherwise lfsr[27:16]); 16 clocks of drain; a read of every bin (one word each:
// bin index and count); then four words: min_code, max_code, total, overflow.

module nv_wrap_adc #(
    parameter     IMPL   = "dist_ram",
    parameter int NCYC   = 1 << 21
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        start,
    input  logic [31:0] lfsr,
    output logic        fold_v,
    output logic [31:0] fold_d,
    output logic        fin
);
    localparam int SAMP_W = 12, BIN_W = 6, CNT_W = 16;
    localparam int NB = 1 << BIN_W;

    typedef enum logic [3:0] {W_IDLE, W_CLR, W_RUN, W_DRAIN, W_RD, W_MIN, W_MAX, W_TOT, W_OVF, W_FIN} state_t;
    state_t               st;
    logic [31:0]          cnt;
    logic                 clear, s_valid;
    logic [SAMP_W-1:0]    s_data;
    logic [BIN_W-1:0]     rd_bin;
    logic [CNT_W-1:0]     rd_count;
    logic [SAMP_W-1:0]    min_code, max_code;
    logic [31:0]          total;
    logic                 busy, overflow;
    logic [BIN_W-1:0]     i0, i1;
    logic                 rv0, rv1;

    adc_histogram #(.IMPL(IMPL), .SAMP_W(SAMP_W), .BIN_W(BIN_W), .CNT_W(CNT_W)) u_dut (
        .clk(clk), .rst(rst), .clear(clear), .s_valid(s_valid), .s_data(s_data), .rd_bin(rd_bin), .rd_count(rd_count),
        .min_code(min_code), .max_code(max_code), .total(total), .busy(busy), .overflow(overflow));

    always_ff @(posedge clk) begin
        clear <= 1'b0; fold_v <= 1'b0; s_valid <= 1'b0; rv0 <= 1'b0; rv1 <= rv0; i1 <= i0;
        if (rst) begin
            st <= W_IDLE; fin <= 1'b0; cnt <= '0; s_data <= '0; rd_bin <= '0; i0 <= '0; rv0 <= 1'b0; rv1 <= 1'b0;
        end else if (start) begin
            st <= W_CLR; fin <= 1'b0; clear <= 1'b1; cnt <= '0; rv0 <= 1'b0; rv1 <= 1'b0; s_data <= '0;
        end else begin
            case (st)
                W_IDLE: ;
                W_CLR: begin
                    cnt <= cnt + 32'd1;
                    if (cnt == 32'(2 * NB + 16)) begin st <= W_RUN; cnt <= '0; end
                end
                W_RUN: begin
                    cnt <= cnt + 32'd1;
                    s_valid <= (lfsr[3:0] != 4'd0);
                    if (lfsr[9:8] != 2'd0) s_data <= lfsr[27:16];
                    if (cnt == 32'(NCYC - 1)) begin st <= W_DRAIN; cnt <= '0; end
                end
                W_DRAIN: begin
                    cnt <= cnt + 32'd1;
                    if (cnt == 32'd15) begin st <= W_RD; cnt <= '0; end
                end
                W_RD: begin
                    cnt <= cnt + 32'd1;
                    rd_bin <= BIN_W'(cnt); i0 <= BIN_W'(cnt); rv0 <= 1'b1;
                    if (cnt == 32'(NB - 1)) begin st <= W_MIN; cnt <= '0; end
                end
                W_MIN: begin
                    cnt <= cnt + 32'd1;                       // two clocks for the last read to arrive
                    if (cnt == 32'd3) begin st <= W_MAX; fold_v <= 1'b1; fold_d <= 32'(min_code); end
                end
                W_MAX: begin st <= W_TOT; fold_v <= 1'b1; fold_d <= 32'(max_code); end
                W_TOT: begin st <= W_OVF; fold_v <= 1'b1; fold_d <= total; end
                W_OVF: begin st <= W_FIN; fold_v <= 1'b1; fold_d <= {31'd0, overflow}; end
                default: if (!fold_v) fin <= 1'b1;
            endcase
            // read pipeline: bin index presented, count one clock later, folded the clock after that
            if (rv1) begin fold_v <= 1'b1; fold_d <= {10'd0, i1, rd_count}; end
        end
    end
endmodule
