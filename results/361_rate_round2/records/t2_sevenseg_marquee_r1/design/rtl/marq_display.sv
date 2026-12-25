// Display multiplexer: 2^REFRESH_BITS clocks per digit; AN[k] low for the first (DIM+1)/8 of the slot.
// Pipeline (3 stages) from slot counter to registered outputs; digit select and segment byte
// travel together, so at most one AN bit is low and AN changes with its segment pattern.
module marq_display #(
    parameter int REFRESH_BITS = 17
) (
    input  logic         clk,
    input  logic         rst,
    input  logic [4:0]   length,
    input  logic [3:0]   pos,
    input  logic [2:0]   dim,
    input  logic [127:0] msg,
    output logic [7:0]   seg_n,   // {DP, G..A}, active low
    output logic [7:0]   an_n     // active low
);
    logic [REFRESH_BITS+2:0] cnt;
    logic [2:0] k0, k1, k2, k3;
    logic       lit0, lit1, lit2, lit3;
    logic [4:0] x1;
    logic [3:0] idx;
    logic [3:0] idx2;
    logic [7:0] seg2;

    assign k0   = cnt[REFRESH_BITS+2 -: 3];
    assign lit0 = (cnt[REFRESH_BITS-1 -: 3] <= dim);

    marq_mod5 u_mod (.x(x1), .len(length), .r(idx));

    always_ff @(posedge clk) begin
        // stage 0 -> 1: window index before reduction, MSG[(POS + 7 - k) mod LENGTH]
        x1   <= {1'b0, pos} + 5'd7 - {2'b00, k0};
        k1   <= k0;
        lit1 <= lit0;
        // stage 1 -> 2: reduced index
        idx2 <= idx;
        k2   <= k1;
        lit2 <= lit1;
        // stage 2 -> 3: byte select
        seg2 <= msg[{idx2, 3'b000} +: 8];
        k3   <= k2;
        lit3 <= lit2;
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            cnt   <= '0;
            seg_n <= 8'hFF;
            an_n  <= 8'hFF;
        end else begin
            cnt   <= cnt + 1'b1;
            seg_n <= ~seg2;
            an_n  <= lit3 ? ~(8'd1 << k3) : 8'hFF;
        end
    end
endmodule
