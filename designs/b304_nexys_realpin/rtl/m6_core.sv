// m6_core.sv: the test-clock side of the real-pin harness (brief 304). One bit per clock goes from a 32-bit LFSR through an output register, the pad of one
// unused Pmod pin (the output buffer drives it, the input buffer reads the same pad back) and an input register, and a checker compares what came back with the
// bit sent three registers earlier. The two registers at the pad are either fabric registers (IMPL_SEL 0, IOB "FALSE": placed anywhere) or packed into the pad's
// input/output logic (IMPL_SEL 1, IOB "TRUE"). The buffer itself is in the top level (it is a vendor primitive), so this module has the pad as two ports and Icarus
// Verilog simulates it as it is, with the pad modelled as a wire.
//
// Pipeline (all on the test clock): s = lfsr[0]; ob_q <= s; pad = ob_q; ib_q <= pad (input register); ib_q2 <= ib_q (a second fabric register, so that a
// sample taken inside the setup window cannot reach the checker's logic in an undefined state); the expected value is s delayed by three registers (e1, e2, e3).
// So ib_q2 and e3 hold the same bit when the loop is timed: LAT = 3.
//
// A run: IDLE -> (go) -> RUN -> (NCYC bits checked) -> DONE -> (go low) -> IDLE. Entering RUN re-seeds the LFSR and clears the signature and counters, so every
// start of the test is the same run. The checker starts three clocks into RUN, when ib_q2 holds the first bit sent.
//
//   sig     CRC fold of every received bit (ib_q2) over the run; nfold: bits checked (NCYC when done)
//   errcnt  bits where ib_q2 differs from e3
//   errmask words (the registers 0x0A..0x0D): [31:0] 0, [63:32] rise errors (expected 1, read 0), [95:64] fall errors (expected 0, read 1), [127:96] ones read
//
// FAULT 1 (bench only): the pad is read inverted on every 97th clock.

module m6_core #(
    parameter int          BLOCK    = 5,            // 5: the pad loop (the register map reports it)
    parameter int          IMPL_SEL = 0,            // 0 fabric registers at the pad, 1 registers packed into the pad's logic (IOB TRUE)
    parameter int          NCYC     = 1 << 20,
    parameter int          FAULT    = 0,
    parameter logic [31:0] SEED     = 32'hC0DE1234
) (
    input  logic         clk,
    input  logic         rst,         // synchronous, active high
    input  logic         go,          // level, already synchronised to clk
    output logic         done,
    output logic [31:0]  sig,
    output logic [23:0]  nfold,
    input  logic         gate,        // frequency measurement: count clk edges while high (already synchronised)
    input  logic         fclr,        // clear the edge counter while high (already synchronised)
    output logic [23:0]  fcnt,
    output logic [23:0]  errcnt,
    output logic [127:0] errmask,
    output logic         pad_o,       // to the output buffer (the pad's driver)
    input  logic         pad_i        // from the input buffer (what the pad reads)
);
    localparam logic [31:0] POLY = 32'h80200003;      // Galois LFSR, x^32 + x^22 + x^2 + x + 1
    localparam logic [31:0] CRC  = 32'h04C11DB7;

    typedef enum logic [1:0] {S_IDLE, S_RUN, S_DONE} state_t;
    state_t      st;
    logic [31:0] lfsr;
    logic [2:0]  warm;                                 // clocks since the start of RUN, saturating at 3
    logic        s, e1, e2, e3, ib_q2, rx_fault;
    logic [6:0]  fcnt97;
    logic [23:0] n_rise, n_fall, n_ones;
    logic        chk;

    assign s = lfsr[0];
    assign chk = (st == S_RUN) && (warm == 3'd3) && (nfold != 24'(NCYC));

    // the registers at the pad: no reset (a reset or enable in front of them would stop them from being packed into the pad's logic)
    generate
        if (IMPL_SEL == 1) begin : g_iob
            (* IOB = "TRUE" *) logic ob_q;
            (* IOB = "TRUE" *) logic ib_q;
            always_ff @(posedge clk) begin
                ob_q <= s;
                ib_q <= pad_i;
            end
            assign pad_o = ob_q;
            always_ff @(posedge clk) ib_q2 <= ib_q ^ rx_fault;
        end else begin : g_fab
            (* IOB = "FALSE" *) logic ob_q;
            (* IOB = "FALSE" *) logic ib_q;
            always_ff @(posedge clk) begin
                ob_q <= s;
                ib_q <= pad_i;
            end
            assign pad_o = ob_q;
            always_ff @(posedge clk) ib_q2 <= ib_q ^ rx_fault;
        end
    endgenerate

    always_ff @(posedge clk) begin
        e1 <= s; e2 <= e1; e3 <= e2;
        if (rst || st != S_RUN) fcnt97 <= '0; else fcnt97 <= (fcnt97 == 7'd96) ? 7'd0 : fcnt97 + 7'd1;
        rx_fault <= (FAULT != 0) && (fcnt97 == 7'd96) && (st == S_RUN);
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            st <= S_IDLE; done <= 1'b0; lfsr <= SEED; sig <= 32'hFFFF_FFFF; nfold <= '0; warm <= '0;
            errcnt <= '0; n_rise <= '0; n_fall <= '0; n_ones <= '0;
        end else begin
            case (st)
                S_IDLE: if (go) begin
                    st <= S_RUN; lfsr <= SEED; sig <= 32'hFFFF_FFFF; nfold <= '0; warm <= '0;
                    errcnt <= '0; n_rise <= '0; n_fall <= '0; n_ones <= '0;
                end
                S_RUN: begin
                    lfsr <= (lfsr >> 1) ^ (lfsr[0] ? POLY : 32'h0);
                    if (warm != 3'd3) warm <= warm + 3'd1;
                    if (chk) begin
                        sig   <= {sig[30:0], 1'b0} ^ (sig[31] ? CRC : 32'h0) ^ {31'd0, ib_q2};
                        nfold <= nfold + 24'd1;
                        if (ib_q2 != e3) errcnt <= errcnt + 24'd1;
                        if (e3 && !ib_q2) n_rise <= n_rise + 24'd1;
                        if (!e3 && ib_q2) n_fall <= n_fall + 24'd1;
                        if (ib_q2) n_ones <= n_ones + 24'd1;
                    end
                    if (nfold == 24'(NCYC)) begin st <= S_DONE; done <= 1'b1; end
                end
                default: if (!go) begin st <= S_IDLE; done <= 1'b0; end
            endcase
        end
    end

    assign errmask = {8'd0, n_ones, 8'd0, n_fall, 8'd0, n_rise, 32'd0};

    // the test clock's frequency, counted by the board clock's gate (no reset: cleared by fclr)
    always_ff @(posedge clk) begin
        if (fclr)      fcnt <= '0;
        else if (gate) fcnt <= fcnt + 24'd1;
    end
endmodule
