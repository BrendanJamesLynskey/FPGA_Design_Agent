// Muxed domain: everything here is clocked by mux_clk only (clock A or clock B through the
// glitch-free mux). No reset: the mux clock stops during a switch, state starts from its initial
// value (reset model reprogram). Inputs gate_s, sel_s and snap_req_s are already synchronised
// into mux_clk by the core.
module p6_muxed_domain (
    input  logic        mux_clk,
    input  logic        gate_s,      // frequency gate level (synchronised)
    input  logic        sel_s,       // requested clock (synchronised)
    input  logic        snap_req_s,  // snapshot request level (synchronised)
    output logic        active_m,    // clock seen driving this domain
    output logic [31:0] err_count,
    output logic [31:0] edge_count,
    output logic [31:0] cap,         // snapshot of counter[31:0], static between snapshots
    output logic        cap_ack
);
    // ---- 64-bit binary counter and its independently coded Gray twin ----
    logic [63:0] cnt    = 64'd0;
    logic [63:0] gry    = 64'd0;
    logic        par    = 1'b0;      // parity of gry, flips with every count
    logic [63:0] exp_q  = 64'd0;     // registered prediction of the next cnt
    logic        err_q  = 1'b0;
    logic [31:0] err_c  = 32'd0;

    // Gray increment without a binary conversion: even parity flips bit 0, odd parity flips the
    // bit left of the lowest set bit (wrap at 2^64 counts, 3700 years at 156 MHz, not handled).
    logic [63:0] low_bit;
    logic [63:0] gry_flip;
    always_comb begin
        low_bit  = gry & (~gry + 64'd1);
        gry_flip = par ? (low_bit << 1) : 64'd1;
    end

    wire mism     = ((cnt ^ (cnt >> 1)) != gry);   // Gray of binary vs twin
    wire bad_step = (cnt != exp_q);                // not previous plus 1

    always_ff @(posedge mux_clk) begin
        cnt   <= cnt + 64'd1;
        gry   <= gry ^ gry_flip;
        par   <= ~par;
        exp_q <= cnt + 64'd1;
        err_q <= mism | bad_step;
        if (err_q) err_c <= err_c + 32'd1;
    end
    assign err_count = err_c;

    // ---- which clock drives the domain: the request seen from inside it ----
    always_ff @(posedge mux_clk) active_m <= sel_s;

    // ---- frequency gate: edges counted while the gate level is high, held afterwards ----
    logic        gate_p = 1'b0;
    logic [31:0] ec     = 32'd0;
    always_ff @(posedge mux_clk) begin
        gate_p <= gate_s;
        if (gate_s && !gate_p) ec <= 32'd1;
        else if (gate_s)       ec <= ec + 32'd1;
    end
    assign edge_count = ec;

    // ---- snapshot: data first, acknowledge one clock later, held until the request drops ----
    logic        cap_ld = 1'b0;
    logic [31:0] cap_r  = 32'd0;
    logic        ack_r  = 1'b0;
    always_ff @(posedge mux_clk) begin
        cap_ld <= 1'b0;
        if (snap_req_s && !cap_ld && !ack_r) begin
            cap_r  <= cnt[31:0];
            cap_ld <= 1'b1;
        end
        if (cap_ld)           ack_r <= 1'b1;
        else if (!snap_req_s) ack_r <= 1'b0;
    end
    assign cap     = cap_r;
    assign cap_ack = ack_r;
endmodule
