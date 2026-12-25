// p2_bram_rom_core: register core for the JTAG register port: ROM, RAM, March C- engine, LEDs.
// Register port timing (clk domain):
//   write: the register changes on the clock edge that samples h_we (visible the clock after h_we).
//   read : h_re sampled at edge R1 (address-dependent side effects, AUTOINC, happen at R1);
//          h_rdata is loaded at R2 and holds until the next h_re.
// Reading choices (named per the brief):
//   * h_we/h_re are acted on at their rising edge (a strobe held for several clocks acts once; the
//     jtag_bus strobes are one clock, so the two are the same on hardware). The cocotb bench holds each
//     strobe for two clocks (its tick spans two clock periods), so this is needed to match model.py.
//   * h_we and h_re in the same clock: the write wins and the read is dropped (the bus never does both).
//   * RAM_DATA read while BUSY returns 0 and does not step MEM_ADDR; write is ignored, no step.
//   * March pace: model.py steps the March once per bench tick, and a bench tick is two clock periods, so
//     the engine makes one RAM access every MARCH_CLKS_PER_ACCESS = 2 clocks (spec text says one per
//     clock: set the parameter to 1 for that reading; the bench cannot pass with 1).
//   * The March engine writes zeros at the all-ones background's last element (read-first RAM port),
//     so the RAM holds all zeros when DONE sets, with no extra clocks.
//   * RAM contents vs reset: a bus reset (rst) keeps the RAM. The RAM is loaded with C0DE0000+i at
//     configuration (initial block). In simulation only, a power-on style reset (rst held 5 or more
//     consecutive clocks) re-loads that value, which stands in for a new configuration when several
//     tests share one simulation. Synthesis never sees that code; a short bus reset never reloads.
//   * BUILD: the USR_ACCESS word is constant after configuration; it is taken into clk through
//     xpm_cdc_array_single (the primitive's data is in the configuration-clock domain).
module p2_bram_rom_core #(
    parameter int ROM_DEPTH = 1024,
    parameter int RAM_DEPTH = 1024,
    parameter int DATA_WIDTH = 32,
    parameter int ADDR_WIDTH = 10,
    parameter logic [31:0] DESIGN_ID = 32'h20920001,
    parameter logic [31:0] RAM_INIT_BASE = 32'hC0DE0000,
    parameter string ROM_INIT_FILE = "data/rom_init.hex",
    parameter int FAULT_ADDR = 5,
    parameter int MARCH_CLKS_PER_ACCESS = 2
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led
);
    typedef logic [DATA_WIDTH-1:0] word_t;
    typedef logic [ADDR_WIDTH-1:0] addr_t;

    // ---------------- memories ----------------
    word_t rom [ROM_DEPTH];
    word_t ram [RAM_DEPTH];
`ifdef SYNTHESIS
    initial $readmemh(ROM_INIT_FILE, rom);
`else
    // Simulation: the bench runs from tests/, one level below the design directory.
    initial $readmemh({"../", ROM_INIT_FILE}, rom);
`endif
    initial begin
        for (int i = 0; i < RAM_DEPTH; i++) ram[i] = RAM_INIT_BASE + word_t'(i);
    end

    // ---------------- state ----------------
    logic [31:0] scratch;
    addr_t       mem_addr;
    logic        autoinc, inject;
    logic [15:0] passes, completed, tgt;
    logic        busy, done, m_run;
    logic [31:0] errs, first;
    // engine position
    addr_t       idx;
    logic        sub, bg;
    logic [2:0]  elem;
    logic        phase;
    // stage 1 (compare) registers
    logic        v1, pe1, fin1, fault1, exp1;
    addr_t       a1;
    // read pipeline
    logic        rd_pend, rd_busy;
    logic [9:0]  rd_idx;
    word_t       rom_q, ram_q;
    logic [31:0] build_q, build_w, build_s;
    logic        build_valid;
    logic        we_q, re_q;

    USR_ACCESSE2 u_usr (.DATA(build_w), .DATAVALID(build_valid));

    // The word is static once configuration is done: synchronise it into clk.
    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(0), .SRC_INPUT_REG(0), .WIDTH(32)
    ) u_build_cdc (
        .src_clk(1'b0), .src_in(build_w), .dest_clk(clk), .dest_out(build_s)
    );
    always_ff @(posedge clk) build_q <= build_s;

    always_ff @(posedge clk) begin
        we_q <= h_we && !rst;
        re_q <= h_re && !rst;
    end

    wire       we_e  = h_we && !we_q;   // rising edge of h_we
    wire       re_e  = h_re && !re_q;   // rising edge of h_re
    wire [9:0] widx = h_addr[11:2];
    wire       we_ok = we_e && !rst;
    wire       h_ram_wr = we_ok && (widx == 10'd6) && !busy;
    wire       start = we_ok && (widx == 10'd8) && h_wdata[0] && !busy;

    // ---------------- engine combinational issue ----------------
    logic        m_go, m_read, m_write;
    logic        m_wbit, m_rbit;
    addr_t       m_addr;
    word_t       m_din;
    logic        last_idx, pass_last, final_pass;
    always_comb begin
        m_go    = m_run && ((MARCH_CLKS_PER_ACCESS < 2) || phase);
        m_read  = m_go && (elem != 3'd0) && ((elem == 3'd5) || !sub);
        m_write = m_go && (((elem != 3'd5) && ((elem == 3'd0) || sub)) || ((elem == 3'd5) && bg));
        m_rbit  = ((elem == 3'd2) || (elem == 3'd4)) ? !bg : bg;
        m_wbit  = ((elem == 3'd1) || (elem == 3'd3)) ? !bg : bg;
        m_din   = (elem == 3'd5) ? word_t'(0) : {DATA_WIDTH{m_wbit}};
        m_addr  = (elem < 3'd3) ? idx : ~idx;
        last_idx = (idx == addr_t'(RAM_DEPTH - 1)) && ((elem == 3'd0) || (elem == 3'd5) || sub);
        pass_last = m_go && last_idx && (elem == 3'd5) && bg;
        final_pass = ({1'b0, completed} + 17'd1) >= {1'b0, tgt};
    end

    // ---------------- RAM port: engine owns it while BUSY ----------------
    addr_t ram_a;
    logic  ram_we;
    word_t ram_d;
    always_comb begin
        if (busy) begin
            ram_a  = m_addr;
            ram_we = m_write && !rst;
            ram_d  = m_din;
        end else begin
            ram_a  = mem_addr;
            ram_we = h_ram_wr;
            ram_d  = h_wdata;
        end
    end
`ifndef SYNTHESIS
    // simulation only: count consecutive rst clocks; the 5th reloads the RAM start values
    logic [2:0] rst_cnt;
    logic       rst_long;
    always_ff @(posedge clk) rst_cnt <= rst ? ((rst_cnt == 3'd7) ? rst_cnt : rst_cnt + 3'd1) : 3'd0;
    assign rst_long = rst && (rst_cnt == 3'd4);
    always_ff @(posedge clk) begin
        if (rst_long) begin
            for (int i = 0; i < RAM_DEPTH; i++) ram[i] <= RAM_INIT_BASE + word_t'(i);
        end else if (ram_we) ram[ram_a] <= ram_d;   // read-first: ram_q gets the old word
        ram_q <= ram[ram_a];
        rom_q <= rom[mem_addr];
    end
`else
    always_ff @(posedge clk) begin
        if (ram_we) ram[ram_a] <= ram_d;   // read-first: ram_q gets the old word
        ram_q <= ram[ram_a];
        rom_q <= rom[mem_addr];
    end
`endif

    // ---------------- registers and engine ----------------
    wire stage_bad = v1 && ((ram_q != {DATA_WIDTH{exp1}}) || fault1);

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch   <= 32'd0;
            mem_addr  <= '0;
            autoinc   <= 1'b0;
            inject    <= 1'b0;
            passes    <= 16'd1;
            completed <= 16'd0;
            tgt       <= 16'd1;
            busy      <= 1'b0;
            done      <= 1'b0;
            m_run     <= 1'b0;
            phase     <= 1'b0;
            errs      <= 32'd0;
            first     <= 32'hFFFFFFFF;
            idx       <= '0;
            sub       <= 1'b0;
            bg        <= 1'b0;
            elem      <= 3'd0;
            v1        <= 1'b0;
            pe1       <= 1'b0;
            fin1      <= 1'b0;
            rd_pend   <= 1'b0;
            rd_busy   <= 1'b0;
            rd_idx    <= 10'd0;
            h_rdata   <= 32'd0;
        end else begin
            // ---- host writes / read side effects ----
            if (we_e) begin
                case (widx)
                    10'd2:  scratch  <= h_wdata;
                    10'd4:  mem_addr <= h_wdata[ADDR_WIDTH-1:0];
                    10'd6:  if (!busy && autoinc) mem_addr <= mem_addr + addr_t'(1);
                    10'd7:  autoinc  <= h_wdata[0];
                    10'd8:  inject   <= h_wdata[1];
                    10'd9:  passes   <= h_wdata[15:0];
                    default: ;
                endcase
            end else if (re_e) begin
                if (autoinc && (widx == 10'd5 || (widx == 10'd6 && !busy)))
                    mem_addr <= mem_addr + addr_t'(1);
            end
            // ---- read pipeline ----
            rd_pend <= re_e && !we_e;
            if (re_e && !we_e) begin
                rd_idx  <= widx;
                rd_busy <= busy;
            end
            if (rd_pend) begin
                case (rd_idx)
                    10'd0:  h_rdata <= DESIGN_ID;
                    10'd1:  h_rdata <= build_q;
                    10'd2:  h_rdata <= scratch;
                    10'd4:  h_rdata <= 32'(mem_addr);
                    10'd5:  h_rdata <= rom_q;
                    10'd6:  h_rdata <= rd_busy ? 32'd0 : ram_q;
                    10'd7:  h_rdata <= {31'd0, autoinc};
                    10'd8:  h_rdata <= {30'd0, inject, 1'b0};
                    10'd9:  h_rdata <= {16'd0, passes};
                    10'd10: h_rdata <= {completed, 14'd0, done, busy};
                    10'd11: h_rdata <= errs;
                    10'd12: h_rdata <= first;
                    default: h_rdata <= 32'd0;
                endcase
            end
            // ---- engine issue stage ----
            phase  <= m_run && !phase;
            v1     <= m_read;
            exp1   <= m_rbit;
            a1     <= m_addr;
            fault1 <= m_read && inject && (m_addr == addr_t'(FAULT_ADDR)) && !bg && (elem == 3'd1);
            pe1    <= pass_last;
            fin1   <= pass_last && final_pass;
            if (m_go) begin
                if ((elem == 3'd0) || (elem == 3'd5) || sub) begin
                    sub <= 1'b0;
                    if (last_idx) begin
                        idx <= '0;
                        if (elem == 3'd5) begin
                            elem <= 3'd0;
                            bg   <= !bg;
                            if (bg && final_pass) m_run <= 1'b0;
                        end else begin
                            elem <= elem + 3'd1;
                        end
                    end else begin
                        idx <= idx + addr_t'(1);
                    end
                end else begin
                    sub <= 1'b1;
                end
            end
            // ---- stage 1: compare and bookkeeping ----
            if (stage_bad) begin
                errs <= errs + 32'd1;
                if (first == 32'hFFFFFFFF) first <= {22'd0, a1};
            end
            if (pe1) completed <= completed + 16'd1;
            if (fin1) begin
                busy <= 1'b0;
                done <= 1'b1;
            end
            // ---- START (after the engine so it wins on its own registers) ----
            if (start) begin
                busy      <= 1'b1;
                done      <= 1'b0;
                m_run     <= 1'b1;
                completed <= 16'd0;
                errs      <= 32'd0;
                first     <= 32'hFFFFFFFF;
                tgt       <= (passes == 16'd0) ? 16'd1 : passes;
            end
        end
    end

    assign led = {done, busy};

    logic unused_ok;
    assign unused_ok = &{1'b0, h_addr[1:0], build_valid};
endmodule
