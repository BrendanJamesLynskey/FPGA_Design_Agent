// lfsr_core: 16-bit Galois LFSR, STEP burst, ROLL/HISTORY/ROLLS and the register window.
// Reading choice: a STEP or SEED write on the same clock as a button press wins over the press
// (the spec leaves that clock unspecified). SEED reads back the raw last value written.
module lfsr_core (
    input  logic        clk,
    input  logic        rst,        // synchronous, active high
    input  logic        press,      // one-clock debounced press pulse
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    input  logic [15:0] wd16,       // win_wdata[15:0]
    output logic [31:0] win_rdata,
    output logic [2:0]  roll_o
);
    logic [15:0] state, seed, taps, history, rolls, left;
    logic [2:0]  roll;

    logic [15:0] nxt_raw, nxt;
    logic [2:0]  roll_nxt;

    assign nxt_raw = {1'b0, state[15:1]} ^ (state[0] ? taps : 16'h0000);
    assign nxt     = (nxt_raw == 16'h0000) ? 16'h0001 : nxt_raw;
    assign roll_nxt = 3'(nxt % 16'd6) + 3'd1;
    assign roll_o  = roll;

    always_ff @(posedge clk) begin
        if (rst) begin
            state   <= 16'hACE1;
            seed    <= 16'hACE1;
            taps    <= 16'hB400;
            roll    <= 3'd0;
            history <= 16'h0000;
            rolls   <= 16'h0000;
            left    <= 16'h0000;
        end else begin
            if (win_wr && win_addr == 7'd1) begin
                seed  <= wd16;
                state <= (wd16 == 16'h0000) ? 16'h0001 : wd16;
                left  <= 16'h0000;
            end else if (win_wr && win_addr == 7'd5) begin
                left <= wd16;
            end else if (left != 16'h0000) begin
                state <= nxt;
                left  <= left - 16'd1;   // a press while the burst runs is lost
            end else if (press) begin
                state   <= nxt;
                roll    <= roll_nxt;
                history <= {history[11:0], 1'b0, roll_nxt};
                rolls   <= rolls + 16'd1;
            end
            if (win_wr && win_addr == 7'd2) taps <= wd16;
        end
    end

    // registered read, valid one clock after win_rd
    always_ff @(posedge clk) begin
        if (rst) begin
            win_rdata <= 32'h0;
        end else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {16'h0, state};
                7'd1:    win_rdata <= {16'h0, seed};
                7'd2:    win_rdata <= {16'h0, taps};
                7'd3:    win_rdata <= {29'h0, roll};
                7'd4:    win_rdata <= {16'h0, history};
                7'd5:    win_rdata <= {16'h0, left};
                7'd6:    win_rdata <= {16'h0, rolls};
                default: win_rdata <= 32'h0;
            endcase
        end
    end
endmodule
