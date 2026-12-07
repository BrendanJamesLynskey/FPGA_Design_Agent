// fir: a FIR filter with implementation variants behind one contract.
//
//   y[n] = sum_{k=0}^{TAPS-1} h[k] * x[n-k]      full precision, ACC_W = DATA_W + COEF_W + clog2(TAPS) bits, no rounding
//
// Every variant has the same ports, parameters and function (bit-exact against ip_lib/fir/model.py); they differ in
// resources, latency, throughput and Fmax. IMPL selects one:
//   "dsp_bram"  MACS = ceil(TAPS/FOLD) DSP multiply-accumulates, coefficients and delay line in block RAM; one output
//               every FOLD + 3 clocks
//   "dist_ram"  the same folded core with the memories in LUT RAM (small coefficient sets)
//   "serial"    one DSP multiply-accumulate time-shared over all taps (FOLD = TAPS); memory style left to synthesis
//   "lut_mult"  fully parallel direct form, multipliers in LUTs and carry chains; one output every clock
//   "dsp_bram_reg", "dist_ram_reg", "serial_reg"  the three folded variants with the coefficient and sample inputs held in one
//               register each (brief 286: with the boundary timed, the path from c_valid into the control state and into
//               s_ready was the worst path). c_ready and s_ready come from registers only. LATENCY is one clock more, II is
//               unchanged (the first gap between two accepted samples is 2 clocks: the register takes one sample ahead of the core).
//               The base variants never accept a sample while c_valid is high. s_ready cannot depend on c_valid here, so the rule
//               is: no sample is accepted while c_valid has been high for a clock or more (c_valid of the previous clock); a sample
//               offered in the same clock as c_valid rises is accepted in that clock, together with the coefficient beat if that is
//               accepted too. The two streams keep the order of acceptance, and a coefficient beat and a sample accepted in the same
//               clock are applied coefficient first. m_ready is a handshake input and is not registered.
//
// Interfaces: coefficients and samples in, results out, each valid/ready (AXI4-Stream style, one beat per value).
//   - Coefficient load: h[0] first, then h[1] ..; c_last on the final beat (or the count reaching TAPS) ends the load.
//     A beat is taken only when no sample is in the multiply stages; while c_valid is high no sample is accepted, so
//     every sample accepted after a beat uses the coefficients written so far.
//   - After rst the history and the coefficients are zero; busy is high while a variant clears its memories (FOLD
//     clocks for the folded variants, one clock for lut_mult). Nothing is accepted while busy.
//   - LATENCY (clocks from the s_valid && s_ready clock to the first clock m_valid is high for that sample, with
//     m_ready high) and II (clocks between accepted samples when the input never waits) are localparams of this
//     module and part of the contract: a caller reads them (or ip_lib/fir/model.py fir_timing) and never assumes them.
module fir #(
    parameter        IMPL   = "dsp_bram",   // a string (untyped: Icarus 12 mis-sizes typed string parameters); see above
    parameter int    TAPS   = 16,
    parameter int    DATA_W = 16,
    parameter int    COEF_W = 16,
    parameter int    FOLD   = 4,           // taps per MAC engine (dsp_bram, dist_ram); serial uses TAPS, lut_mult ignores it
    localparam int   ACC_W  = DATA_W + COEF_W + $clog2(TAPS)
) (
    input  logic                     clk,
    input  logic                     rst,
    output logic                     busy,
    input  logic                     c_valid,
    output logic                     c_ready,
    input  logic signed [COEF_W-1:0] c_data,
    input  logic                     c_last,
    input  logic                     s_valid,
    output logic                     s_ready,
    input  logic signed [DATA_W-1:0] s_data,
    output logic                     m_valid,
    input  logic                     m_ready,
    output logic signed [ACC_W-1:0]  m_data
);
    localparam bit REGI    = (IMPL == "dsp_bram_reg" || IMPL == "dist_ram_reg" || IMPL == "serial_reg");   // inputs held in registers
    localparam bit IS_PAR  = (IMPL == "lut_mult");
    localparam bit IS_SER  = (IMPL == "serial" || IMPL == "serial_reg");
    localparam int F_EFF   = IS_SER ? TAPS : FOLD;
    localparam int MACS    = IS_PAR ? TAPS : (TAPS + F_EFF - 1) / F_EFF;
    localparam int TREE    = (MACS > 1) ? $clog2(MACS) : 0;
    localparam int LATENCY = IS_PAR ? 2 + $clog2(TAPS) : F_EFF + 8 + TREE + (REGI ? 1 : 0);
    localparam int II      = IS_PAR ? 1 : F_EFF + 3;

    initial begin
        if (!(IMPL == "dsp_bram" || IMPL == "dist_ram" || IMPL == "serial" || IMPL == "lut_mult" ||
              IMPL == "dsp_bram_reg" || IMPL == "dist_ram_reg" || IMPL == "serial_reg"))
            $error("fir: IMPL %s is not dsp_bram, dist_ram, serial, lut_mult, dsp_bram_reg, dist_ram_reg or serial_reg", IMPL);
        if (TAPS < 2 || TAPS > 256) $error("fir: TAPS %0d outside 2..256", TAPS);
        if (DATA_W < 4 || DATA_W > 24) $error("fir: DATA_W %0d outside 4..24", DATA_W);
        if (COEF_W < 4 || COEF_W > 18) $error("fir: COEF_W %0d outside 4..18", COEF_W);
        if (!(IS_SER || IS_PAR) && (FOLD < 2 || FOLD > 256 || FOLD > TAPS))   // FOLD is used by dsp_bram, dist_ram only
            $error("fir: FOLD %0d outside 2..min(TAPS,256)", FOLD);
        if (ACC_W > 48) $error("fir: DATA_W + COEF_W + clog2(TAPS) = %0d exceeds 48", ACC_W);
        if (IS_PAR && TAPS > 64) $error("fir: lut_mult supports TAPS up to 64, not %0d", TAPS);
    end

    generate
        if (IS_PAR) begin : g_lut_mult
            fir_parallel #(.TAPS(TAPS), .DATA_W(DATA_W), .COEF_W(COEF_W), .ACC_W(ACC_W)) u_core (.*);
        end else begin : g_fold
            logic                     k_c_valid, k_c_ready, k_c_last, k_s_valid, k_s_ready;
            logic signed [COEF_W-1:0] k_c_data;
            logic signed [DATA_W-1:0] k_s_data;
            if (REGI) begin : g_regin
                // one holding register per input stream; at most one of the two is occupied unless both beats arrive in the
                // same clock, and then the core takes the coefficient first (its s_ready is low while a coefficient is held)
                logic cv_q, sv_q, cvq;               // held coefficient, held sample, c_valid of the previous clock
                logic signed [COEF_W-1:0] cd_q;
                logic                     cl_q;
                logic signed [DATA_W-1:0] sd_q;
                assign c_ready    = !cv_q && !sv_q && !busy;
                assign s_ready    = !cv_q && !sv_q && !cvq && !busy;
                assign k_c_valid  = cv_q;
                assign k_c_data   = cd_q;
                assign k_c_last   = cl_q;
                assign k_s_valid  = sv_q;
                assign k_s_data   = sd_q;
                always_ff @(posedge clk) begin
                    cvq <= !rst && c_valid;
                    if (rst) begin
                        cv_q <= 1'b0;
                        sv_q <= 1'b0;
                    end else begin
                        if (cv_q && k_c_ready) cv_q <= 1'b0;
                        if (sv_q && k_s_ready) sv_q <= 1'b0;
                        if (c_valid && c_ready) begin
                            cv_q <= 1'b1;
                            cd_q <= c_data;
                            cl_q <= c_last;
                        end
                        if (s_valid && s_ready) begin
                            sv_q <= 1'b1;
                            sd_q <= s_data;
                        end
                    end
                end
            end else begin : g_noreg
                assign k_c_valid = c_valid;
                assign k_c_data  = c_data;
                assign k_c_last  = c_last;
                assign k_s_valid = s_valid;
                assign k_s_data  = s_data;
                assign c_ready   = k_c_ready;
                assign s_ready   = k_s_ready;
            end
            fir_fold #(.TAPS(TAPS), .DATA_W(DATA_W), .COEF_W(COEF_W), .FOLD(F_EFF), .ACC_W(ACC_W),
                       .MEM_STYLE((IMPL == "dsp_bram" || IMPL == "dsp_bram_reg") ? 1 : (IMPL == "dist_ram" || IMPL == "dist_ram_reg") ? 2 : 0)) u_core (
                .clk, .rst, .busy,
                .c_valid(k_c_valid), .c_ready(k_c_ready), .c_data(k_c_data), .c_last(k_c_last),
                .s_valid(k_s_valid), .s_ready(k_s_ready), .s_data(k_s_data),
                .m_valid, .m_ready, .m_data);
        end
    endgenerate
endmodule
