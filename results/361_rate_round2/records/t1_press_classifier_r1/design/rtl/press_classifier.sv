// Debounce + short/long press classifier. Synchronous reset on the synchronised reset `rst` (active high).
// The "clears at once" behaviour of CPU_RESETN is shown at the LED outputs by gating in the top.
module press_classifier #(
    parameter int DEBOUNCE_CYCLES = 1000000,
    parameter int LONG_CYCLES     = 50000000,
    parameter int TICK_CYCLES     = 100000
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        btn_s,        // already synchronised to clk
    input  logic        clr_short,    // shell write to SHORT_COUNT
    input  logic        clr_long,     // shell write to LONG_COUNT
    output logic        deb,
    output logic [15:0] short_count,
    output logic [15:0] long_count,
    output logic [15:0] last,
    output logic        last_long,
    output logic        led0,
    output logic        led1
);
    logic [31:0] dcnt;
    logic        deb_prev;
    logic [31:0] hold;
    logic [31:0] tcnt;
    logic [15:0] quot;
    logic [1:0]  pend;   // 0 none, 1 short, 2 long

    wire fall     = deb_prev && !deb;
    wire [31:0] dcnt_n = dcnt + 32'd1;

    always_ff @(posedge clk) begin
        if (rst) begin
            dcnt        <= 32'd0;
            deb         <= 1'b0;
            deb_prev    <= 1'b0;
            hold        <= 32'd0;
            tcnt        <= 32'd0;
            quot        <= 16'd0;
            pend        <= 2'd0;
            short_count <= 16'd0;
            long_count  <= 16'd0;
            last        <= 16'd0;
            last_long   <= 1'b0;
            led0        <= 1'b0;
            led1        <= 1'b0;
        end else begin
            // stage 2: counts and LEDs from the pending class.
            // Reading chosen: a shell clear in the same clock as an increment wins (count ends 0).
            if (pend == 2'd2) begin
                long_count <= clr_long ? 16'd0 : long_count + 16'd1;
                led1       <= ~led1;
            end else if (clr_long) begin
                long_count <= 16'd0;
            end
            if (pend == 2'd1) begin
                short_count <= clr_short ? 16'd0 : short_count + 16'd1;
                led0        <= ~led0;
            end else if (clr_short) begin
                short_count <= 16'd0;
            end
            pend <= 2'd0;
            // stage 1: classify on the falling edge of the debounced level
            if (fall) begin
                pend      <= (hold >= 32'(LONG_CYCLES)) ? 2'd2 : 2'd1;
                last_long <= (hold >= 32'(LONG_CYCLES));
                last      <= quot;
                hold      <= 32'd0;
                tcnt      <= 32'd0;
                quot      <= 16'd0;
            end else if (deb) begin
                if (hold != 32'hFFFF_FFFF) hold <= hold + 32'd1;
                if (tcnt == 32'(TICK_CYCLES - 1)) begin
                    tcnt <= 32'd0;
                    if (quot != 16'hFFFF) quot <= quot + 16'd1;
                end else begin
                    tcnt <= tcnt + 32'd1;
                end
            end
            deb_prev <= deb;
            // debounce
            if (btn_s == deb) begin
                dcnt <= 32'd0;
            end else if (dcnt_n >= 32'(DEBOUNCE_CYCLES)) begin
                deb  <= btn_s;
                dcnt <= 32'd0;
            end else begin
                dcnt <= dcnt_n;
            end
        end
    end
endmodule
