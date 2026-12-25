// p6_clk_mux: the muxed domain, everything clocked by clk_mux (the glitch-free mux output).
// A free-running counter and an independently coded Gray-code twin; every clk_mux cycle the twin is compared
// with the counter and the counter is checked to be exactly previous plus one; a failure adds 1 to a
// saturating error count (never wraps, never cleared).  Initial values only (reset model reprogram).
module p6_clk_mux (
    input  logic        clk_mux,
    input  logic        sel_m,                    // the requested clock, already synchronised to clk_mux
    output logic        act_m   = 1'b0,           // the request as seen by clk_mux, once it runs from the new clock
    output logic [31:0] cnt     = 32'd0,          // free-running counter
    output logic [31:0] err_cnt = 32'd0           // saturating error count
);
    logic [31:0] cnt_prev = 32'hFFFF_FFFF;
    logic [31:0] gcode    = 32'd0;

    function automatic logic [31:0] bin2gray(input logic [31:0] b);
        return b ^ (b >> 1);
    endfunction

    // Gray increment: even parity flips bit 0; odd parity flips the bit left of the lowest set bit.
    function automatic logic [31:0] gray_inc(input logic [31:0] g);
        logic [31:0] r;
        logic        found;
        r     = g;
        found = 1'b0;
        if (!(^g)) begin
            r[0] = ~g[0];
        end else begin
            for (int i = 0; i < 31; i++) begin
                if (!found && g[i]) begin
                    r[i+1] = ~g[i+1];
                    found  = 1'b1;
                end
            end
            if (!found) r = 32'd0;     // 32'h8000_0000 wraps to 0
        end
        return r;
    endfunction

    wire mux_bad = (gcode != bin2gray(cnt)) || (cnt != (cnt_prev + 32'd1));

    always_ff @(posedge clk_mux) begin
        cnt      <= cnt + 32'd1;
        cnt_prev <= cnt;
        gcode    <= gray_inc(gcode);
        if (mux_bad && (err_cnt != 32'hFFFF_FFFF)) err_cnt <= err_cnt + 32'd1;
        act_m    <= sel_m;
    end
endmodule
