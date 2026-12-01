// soak_wrap: optional soak mode (brief 259). Sits between the register bus (jtag_bus) and the design's register port.
// It drives pseudo-random register operations into the core, folds every value the core returns into a signature (MISR),
// and gives the host the seed, the operation count, the signature and a done flag. flow/soak.py computes the same
// signature in Python from a reference, so a board run is checked without a scope or a waveform.
//
// Registers (word addresses from BASE, served here; never forwarded to the core):
//   +0x00 ID (RO)  +0x04 CTRL (WO: bit0 START, bit1 STOP, bit2 SNAPSHOT)  +0x08/+0x0C SEED lo/hi  +0x10/+0x14 N_OPS lo/hi
//   +0x18 RARE_MASK (a rare operation fires one draw in 2**k for k low bits set; bit 31 set: never)  +0x1C STATUS (bit0 running, bit1 done)  +0x20 SIG  +0x24/+0x28 OPS_DONE lo/hi  +0x2C TABLE_ID (RO)
//   +0x30 SNAP_SIG  +0x34/+0x38 SNAP_OPS lo/hi: a SNAPSHOT write latches the signature and the operation count in the same clock, so the host can
//   compare a checkpoint (count, signature) with the reference while the run goes on
// One operation takes 4 clocks (drive, release, wait, fold). The core must give read data within 2 clocks of h_re.
// While running, the host's reads of core registers return 0 and its writes to the core are ignored.
module soak_wrap #(
    parameter int unsigned IDX_W = 4,                        // the operation table has 2**IDX_W entries
    parameter int unsigned ENT_W = 78,                       // entry: {rare, is_write, addr[11:0], and_mask[31:0], or_mask[31:0]}
    parameter logic [(2**IDX_W)*ENT_W-1:0] OPTAB = '0,
    parameter logic [31:0] TABLE_ID = 32'h0,
    parameter logic [11:0] BASE = 12'h800,
    parameter logic [31:0] SOAK_ID = 32'h50AC0001
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic        c_rst,       // reset for the core: rst, plus 3 clocks at the start of each run
    output logic        c_we,
    output logic        c_re,
    output logic [11:0] c_addr,
    output logic [31:0] c_wdata,
    input  logic [31:0] c_rdata
);
    localparam logic [63:0] SEED0 = 64'h9E3779B97F4A7C15;    // used when the host's seed is 0 (xorshift must not start at 0)

    wire win = (h_addr[11:6] == BASE[11:6]);                 // a 64-byte window
    wire [5:0] woff = h_addr[5:0];

    logic [63:0] seed, nops, state, ops;
    logic [31:0] rare_mask, sig, snap_sig;
    logic [63:0] snap_ops;
    logic        running, done, rstp, win_sel;
    logic [1:0]  ph, rcnt;
    logic        rd_pending;
    logic [31:0] wrap_rdata;

    // the entry chosen by the current state
    wire [IDX_W-1:0]  idx   = state[IDX_W-1:0];
    wire [ENT_W-1:0]  ent   = OPTAB[idx*ENT_W +: ENT_W];
    wire              e_rare = ent[77];
    wire              e_wr   = ent[76];
    wire [11:0]       e_addr = ent[75:64];
    wire [31:0]       e_and  = ent[63:32];
    wire [31:0]       e_or   = ent[31:0];
    wire [31:0]       rnd    = state[63:32];
    wire              fire   = !e_rare || (!rare_mask[31] && (state[31:16] & rare_mask[15:0]) == 16'h0);   // rare_mask[31]: rare operations never fire

    function automatic logic [63:0] xs(input logic [63:0] x);
        logic [63:0] a, b;
        a = x ^ (x << 13);
        b = a ^ (a >> 7);
        return b ^ (b << 17);
    endfunction

    function automatic logic [31:0] misr(input logic [31:0] s, input logic [31:0] d);
        return {s[30:0], 1'b0} ^ (s[31] ? 32'h04C11DB7 : 32'h0) ^ d;
    endfunction

    assign c_rst = rst | rstp;
    // the core's port: the soak's while running, else the host's (minus the soak window)
    logic s_we, s_re;
    logic [11:0] s_addr;
    logic [31:0] s_wdata;
    assign c_we    = running ? s_we    : (h_we && !win);
    assign c_re    = running ? s_re    : (h_re && !win);
    assign c_addr  = running ? s_addr  : h_addr;
    assign c_wdata = running ? s_wdata : h_wdata;
    assign h_rdata = (win_sel || running) ? wrap_rdata : c_rdata;

    always_ff @(posedge clk) begin
        if (rst) begin
            running <= 1'b0; done <= 1'b0; rstp <= 1'b0; ph <= '0; rcnt <= '0; rd_pending <= 1'b0;
            seed <= '0; nops <= '0; rare_mask <= 32'h0000FFFF; state <= SEED0; sig <= 32'h1; ops <= '0; snap_sig <= '0; snap_ops <= '0;
            s_we <= 1'b0; s_re <= 1'b0; s_addr <= '0; s_wdata <= '0; win_sel <= 1'b0; wrap_rdata <= '0;
        end else begin
            // host access to the window
            if (h_re) begin
                win_sel <= win;
                case (woff)
                    6'h00: wrap_rdata <= SOAK_ID;
                    6'h08: wrap_rdata <= seed[31:0];
                    6'h0C: wrap_rdata <= seed[63:32];
                    6'h10: wrap_rdata <= nops[31:0];
                    6'h14: wrap_rdata <= nops[63:32];
                    6'h18: wrap_rdata <= rare_mask;
                    6'h1C: wrap_rdata <= {30'd0, done, running};
                    6'h20: wrap_rdata <= sig;
                    6'h24: wrap_rdata <= ops[31:0];
                    6'h28: wrap_rdata <= ops[63:32];
                    6'h2C: wrap_rdata <= TABLE_ID;
                    6'h30: wrap_rdata <= snap_sig;
                    6'h34: wrap_rdata <= snap_ops[31:0];
                    6'h38: wrap_rdata <= snap_ops[63:32];
                    default: wrap_rdata <= 32'h0;
                endcase
                if (!win) wrap_rdata <= 32'h0;
            end
            if (h_we && win && !running) begin
                case (woff)
                    6'h08: seed[31:0]  <= h_wdata;
                    6'h0C: seed[63:32] <= h_wdata;
                    6'h10: nops[31:0]  <= h_wdata;
                    6'h14: nops[63:32] <= h_wdata;
                    6'h18: rare_mask   <= h_wdata;
                    default: ;
                endcase
            end
            if (h_we && win && woff == 6'h04) begin
                if (h_wdata[2]) begin snap_sig <= sig; snap_ops <= ops; end
                if (h_wdata[1]) begin running <= 1'b0; rstp <= 1'b0; s_we <= 1'b0; s_re <= 1'b0; rd_pending <= 1'b0; end
                else if (h_wdata[0] && !running) begin
                    state <= (seed == 64'h0) ? SEED0 : seed;
                    sig <= 32'h1; ops <= '0; done <= 1'b0; rd_pending <= 1'b0;
                    if (nops == 64'h0) done <= 1'b1;
                    else begin running <= 1'b1; rstp <= 1'b1; rcnt <= 2'd0; ph <= 2'd0; end
                end
            end
            // the run
            if (running) begin
                if (rstp) begin                          // 3 clocks of core reset, then the first operation
                    if (rcnt == 2'd2) rstp <= 1'b0; else rcnt <= rcnt + 2'd1;
                end else begin
                    ph <= ph + 2'd1;
                    case (ph)
                        2'd0: begin                      // drive the operation (if it fires)
                            if (fire) begin
                                s_we <= e_wr; s_re <= !e_wr; s_addr <= e_addr; s_wdata <= (rnd & e_and) | e_or;
                                rd_pending <= !e_wr;
                            end else rd_pending <= 1'b0;
                        end
                        2'd1: begin s_we <= 1'b0; s_re <= 1'b0; end
                        2'd3: begin                      // fold the read, step the generator
                            if (rd_pending) sig <= misr(sig, c_rdata);
                            rd_pending <= 1'b0;
                            state <= xs(state);
                            ops <= ops + 64'd1;
                            if (ops + 64'd1 == nops) begin running <= 1'b0; done <= 1'b1; end
                        end
                        default: ;
                    endcase
                end
            end
        end
    end
endmodule
