// Writer (clk_wr): one PRBS-31 word per clock while active and the FIFO is not full.
module prbs_writer #(
    parameter int CW = 32,
    parameter int FW = 10,
    parameter logic [30:0] SEED = 31'h7FFFFFFF
) (
    input  logic          clk,
    input  logic          rst,        // synchronous, active high
    input  logic          clr,        // CLEAR pulse: restart counters and sequence
    input  logic          active,     // RUN and not held off
    input  logic [FW-1:0] fill,       // FIFO fill seen from the synchronised read pointer
    input  logic          full,
    input  logic          fifo_ovf,
    output logic          wr_en,
    output logic [31:0]   wr_data,
    output logic [CW-1:0] ww_cnt,
    output logic [CW-1:0] ovf_cnt,
    output logic [CW-1:0] stall_cnt,
    output logic [CW-1:0] occ_cnt
);
    logic [30:0]   prbs_q;
    logic [30:0]   prbs_n;
    logic [FW-1:0] fill_n;

    prbs31_step u_step (.state_i(prbs_q), .state_o(prbs_n), .word_o(wr_data));

    assign wr_en  = active && !full;
    assign fill_n = fill + 1'b1;

    always_ff @(posedge clk) begin
        if (rst || clr) begin
            prbs_q    <= SEED;
            ww_cnt    <= '0;
            ovf_cnt   <= '0;
            stall_cnt <= '0;
            occ_cnt   <= '0;
        end else begin
            if (fifo_ovf) ovf_cnt <= ovf_cnt + 1'b1;
            if (active && full) stall_cnt <= stall_cnt + 1'b1;
            if (wr_en) begin
                prbs_q <= prbs_n;
                ww_cnt <= ww_cnt + 1'b1;
                if (CW'(fill_n) > occ_cnt) occ_cnt <= CW'(fill_n);
            end
        end
    end
endmodule
