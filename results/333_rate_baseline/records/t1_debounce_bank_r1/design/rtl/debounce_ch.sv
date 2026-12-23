// One debounce channel with its change counter.
module debounce_ch #(
    parameter int DEBOUNCE_CYCLES = 2000000,
    parameter int COUNT_WIDTH     = 8
) (
    input  logic                   clk,
    input  logic                   rst,        // synchronous, active high
    input  logic                   din,        // synchronised input
    input  logic                   cnt_clr,    // clear the change counter
    output logic                   clean,
    output logic [COUNT_WIDTH-1:0] count
);
    localparam int CW = (DEBOUNCE_CYCLES > 1) ? $clog2(DEBOUNCE_CYCLES) : 1;
    localparam logic [CW-1:0] LAST = CW'(DEBOUNCE_CYCLES - 1);

    logic [CW-1:0] dcnt;
    logic          differs, change;

    assign differs = (din != clean);
    assign change  = differs && (dcnt == LAST);

    always_ff @(posedge clk) begin
        if (rst) begin
            clean <= 1'b0;
            dcnt  <= '0;
        end else begin
            if (!differs || change) dcnt <= '0;
            else                    dcnt <= dcnt + 1'b1;
            if (change) clean <= din;
        end
    end

    // Reading choice: a clear and a change in the same clock: the clear wins.
    always_ff @(posedge clk) begin
        if (rst || cnt_clr) count <= '0;
        else if (change)    count <= count + 1'b1;
    end
endmodule
