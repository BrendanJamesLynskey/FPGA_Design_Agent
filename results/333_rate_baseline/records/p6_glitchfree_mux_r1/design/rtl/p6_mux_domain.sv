// Muxed-clock domain: everything here runs on mux_clk only (clock A or clock B).
//  - a binary counter and an independently coded Gray twin count on every mux_clk edge
//  - each edge they are compared, and the count is checked to be the previous count + 1
//  - MUX_ERRS counts mismatches
//  - the counter is sampled into `held` on a request (SNAPSHOT) and edges are counted
//    into `fc` while the gate level is high (FREQ_CTRL)
// When mux_clk is stopped during a switch nothing in here moves, so nothing counts and
// nothing is reset. Initial values (reset model: reprogram), no reset input.
module p6_mux_domain (
    input  logic        mux_clk,
    input  logic        req_m,                // snapshot request level (already in this domain)
    input  logic        gate_m,               // gate level (already in this domain)
    output logic        ack_m  = 1'b0,        // snapshot acknowledge level
    output logic        gate_q = 1'b0,        // gate level one clock later (echo source)
    output logic [31:0] held   = 32'd0,       // counter at the last snapshot
    output logic [31:0] fc     = 32'd0,       // edges counted in the last gate
    output logic [31:0] errs   = 32'd0        // MUX_ERRS
);
    // Gray successor computed directly in Gray code (parity rule), independent of the
    // binary counter: even parity flips bit 0, odd parity flips the bit left of the
    // lowest set bit (the top bit itself at the wrap).
    function automatic logic [31:0] gray_next(input logic [31:0] g);
        logic [31:0] low1;
        low1 = g & (~g + 32'd1);
        if (!(^g))         gray_next = g ^ 32'd1;
        else if (low1[31]) gray_next = g ^ low1;
        else               gray_next = g ^ (low1 << 1);
    endfunction

    logic [31:0] cnt  = 32'd0;
    logic [31:0] gry  = 32'd0;
    logic [31:0] prev = 32'hFFFF_FFFF;   // so prev + 1 == cnt at the first edge
    logic [31:0] cnt_p1;
    logic [31:0] cnt_gray;
    logic        bad;

    assign cnt_p1   = prev + 32'd1;
    assign cnt_gray = cnt ^ (cnt >> 1);
    assign bad      = (gry != cnt_gray) || (cnt != cnt_p1);

    always_ff @(posedge mux_clk) begin
        cnt  <= cnt + 32'd1;
        gry  <= gray_next(gry);
        prev <= cnt;
        if (bad) errs <= errs + 32'd1;
    end

    always_ff @(posedge mux_clk) begin
        if (req_m != ack_m) begin
            held  <= cnt;
            ack_m <= req_m;
        end
    end

    always_ff @(posedge mux_clk) begin
        gate_q <= gate_m;
        if (gate_m) fc <= gate_q ? (fc + 32'd1) : 32'd1;
    end
endmodule
