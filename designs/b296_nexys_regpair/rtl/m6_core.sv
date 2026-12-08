// m6_core.sv: the test-clock side of the timing-margin harness (brief 296), nv_core of brief 293 with two library blocks (each in two variants) and three sub-signatures.
// One circuit under test, a 32-bit LFSR that drives it, a signature register that folds every word the circuit's wrapper offers, and a
// gated edge counter that measures the test clock. Everything here runs on the test clock; control and results cross to the board clock in
// the top level. No clock primitives, so Icarus Verilog simulates it as it is.
//
//   BLOCK 3: arp_responder (m6_wrap_arp)    BLOCK 4: igmp_join (m6_wrap_igmp); IMPL_SEL 0 the base variant, 1 the registered one (reg_in)
//
// State: IDLE -> (go) -> RUN -> (wrapper fin) -> DONE -> (go low) -> IDLE. Entering RUN re-seeds the LFSR and clears the signature and the
// word count, so every start of the test is the same run.

module m6_core #(
    parameter int          BLOCK    = 3,
    parameter int          IMPL_SEL = 0,            // 0 base, 1 reg_in
    parameter int          NCYC     = 1 << 20,
    parameter int          FAULT    = 0,            // 1: a seeded fault for the bench (the wrapper observes a wrong transmit byte on every 97th clock)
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
    output logic [127:0] errmask
);
    localparam logic [31:0] POLY = 32'h80200003;      // Galois LFSR, x^32 + x^22 + x^2 + x + 1
    localparam logic [31:0] CRC  = 32'h04C11DB7;

    typedef enum logic [1:0] {S_IDLE, S_RUN, S_DONE} state_t;
    state_t      st;
    logic [31:0] lfsr;
    logic        start, fin, fold_v;
    logic [31:0] fold_d;

    always_ff @(posedge clk) begin
        start <= 1'b0;
        if (rst) begin
            st <= S_IDLE; done <= 1'b0; lfsr <= SEED; sig <= 32'hFFFF_FFFF; nfold <= '0;
        end else begin
            case (st)
                S_IDLE: if (go) begin
                    st <= S_RUN; start <= 1'b1; lfsr <= SEED; sig <= 32'hFFFF_FFFF; nfold <= '0;
                end
                S_RUN: begin
                    lfsr <= (lfsr >> 1) ^ (lfsr[0] ? POLY : 32'h0);
                    if (fold_v) begin
                        sig   <= {sig[30:0], 1'b0} ^ (sig[31] ? CRC : 32'h0) ^ fold_d;
                        nfold <= nfold + 24'd1;
                    end
                    if (fin && !start) begin st <= S_DONE; done <= 1'b1; end   // not in the start clock: fin of the last run falls one clock after start
                end
                default: if (!go) begin st <= S_IDLE; done <= 1'b0; end
            endcase
        end
    end

    // the test clock's frequency, counted by the board clock's gate (no reset: cleared by fclr)
    always_ff @(posedge clk) begin
        if (fclr)      fcnt <= '0;
        else if (gate) fcnt <= fcnt + 24'd1;
    end

    generate
        if (BLOCK == 3) begin : g_arp
            m6_wrap_arp #(.NCYC(NCYC), .FAULT(FAULT), .IMPL(IMPL_SEL == 0 ? "base" : "reg_in")) u_w (
                .clk(clk), .rst(rst), .start(start), .lfsr(lfsr), .fold_v(fold_v), .fold_d(fold_d), .fin(fin),
                .errcnt(errcnt), .errmask(errmask));
        end else begin : g_igmp
            m6_wrap_igmp #(.NCYC(NCYC), .FAULT(FAULT), .IMPL(IMPL_SEL == 0 ? "base" : "reg_in")) u_w (
                .clk(clk), .rst(rst), .start(start), .lfsr(lfsr), .fold_v(fold_v), .fold_d(fold_d), .fin(fin),
                .errcnt(errcnt), .errmask(errmask));
        end
    endgenerate
endmodule
