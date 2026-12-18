// Asynchronous FIFO: DEPTH x DW in one block RAM, gray-coded pointers, 2-flop synchronisers in both directions.
// rd_flush (reader clock) moves the read pointer to the synchronised write pointer: it empties the FIFO while the writer is idle.
module async_fifo #(
    parameter int DEPTH = 512,
    parameter int DW    = 32,
    parameter int AW    = $clog2(DEPTH)
) (
    input  logic          wr_clk,
    input  logic          wr_rst,
    input  logic          wr_en,
    input  logic [DW-1:0] wr_data,
    output logic          wr_full,
    output logic          wr_overflow,
    output logic [AW:0]   wr_occ,

    input  logic          rd_clk,
    input  logic          rd_rst,
    input  logic          rd_en,
    input  logic          rd_flush,
    output logic [DW-1:0] rd_data,
    output logic          rd_empty,
    output logic          rd_underflow
);
    function automatic logic [AW:0] b2g(input logic [AW:0] b);
        return b ^ (b >> 1);
    endfunction

    function automatic logic [AW:0] g2b(input logic [AW:0] g);
        logic [AW:0] b;
        b[AW] = g[AW];
        for (int i = AW - 1; i >= 0; i--) b[i] = b[i+1] ^ g[i];
        return b;
    endfunction

    (* ram_style = "block" *) logic [DW-1:0] mem [DEPTH];

    // ---------------- write side (wr_clk) ----------------
    logic [AW:0] wbin, wgray;
    logic [AW:0] rgray;                                  // read pointer gray, read domain
    (* ASYNC_REG = "TRUE" *) logic [AW:0] rgray_s1, rgray_s2;
    logic        do_wr;

    assign wr_full     = (wgray == {~rgray_s2[AW:AW-1], rgray_s2[AW-2:0]});
    assign do_wr       = wr_en && !wr_full;
    assign wr_overflow = wr_en && wr_full;
    assign wr_occ      = wbin - g2b(rgray_s2);

    always_ff @(posedge wr_clk) begin
        if (wr_rst) begin
            wbin     <= '0;
            wgray    <= '0;
            rgray_s1 <= '0;
            rgray_s2 <= '0;
        end else begin
            rgray_s1 <= rgray;
            rgray_s2 <= rgray_s1;
            if (do_wr) begin
                wbin  <= wbin + 1'b1;
                wgray <= b2g(wbin + 1'b1);
            end
        end
    end

    always_ff @(posedge wr_clk) begin
        if (do_wr) mem[wbin[AW-1:0]] <= wr_data;
    end

    // ---------------- read side (rd_clk) ----------------
    logic [AW:0] rbin;
    (* ASYNC_REG = "TRUE" *) logic [AW:0] wgray_s1, wgray_s2;
    logic        do_rd;

    assign rd_empty     = (rgray == wgray_s2);
    assign do_rd        = rd_en && !rd_empty;
    assign rd_underflow = rd_en && rd_empty;

    always_ff @(posedge rd_clk) begin
        if (rd_rst) begin
            rbin     <= '0;
            rgray    <= '0;
            wgray_s1 <= '0;
            wgray_s2 <= '0;
        end else begin
            wgray_s1 <= wgray;
            wgray_s2 <= wgray_s1;
            if (rd_flush) begin
                rbin  <= g2b(wgray_s2);
                rgray <= wgray_s2;
            end else if (do_rd) begin
                rbin  <= rbin + 1'b1;
                rgray <= b2g(rbin + 1'b1);
            end
        end
    end

    // Registered read of the word at the read pointer; valid one clock after the pop that used the pointer.
    always_ff @(posedge rd_clk) begin
        rd_data <= mem[rbin[AW-1:0]];
    end
endmodule
