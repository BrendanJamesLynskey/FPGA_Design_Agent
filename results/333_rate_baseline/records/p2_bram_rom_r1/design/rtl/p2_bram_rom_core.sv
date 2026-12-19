// Register core: ID/BUILD/SCRATCH, MEM_ADDR, ROM (BRAM), RAM (BRAM), March C- engine, LEDs.
// Reset model "reprogram": every register has an initial value; rst (internal power-on pulse)
// reloads the same values (no register has a different reset and initial value).
module p2_bram_rom_core #(
    parameter logic [31:0] DESIGN_ID     = 32'h2092_0001,
    parameter logic [31:0] RAM_INIT_BASE = 32'hC0DE_0000,
    parameter logic [9:0]  FAULT_ADDR    = 10'd5,
    parameter int          GAP_CLOCKS    = 10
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
    // ---------------- memories ----------------
    (* ram_style = "block" *) logic [31:0] rom [0:1023];
    (* ram_style = "block" *) logic [31:0] ram [0:1023];
    initial begin
        $readmemh("data/rom_init.hex", rom);
        for (int i = 0; i < 1024; i++) ram[i] = RAM_INIT_BASE + 32'(i);
    end

    // ---------------- build stamp ----------------
    logic [31:0] build_word;
    logic        cfgclk_w, datavalid_w;
    USR_ACCESSE2 u_usr (.DATA(build_word), .CFGCLK(cfgclk_w), .DATAVALID(datavalid_w));

    // ---------------- state ----------------
    localparam logic [1:0] S_IDLE = 2'd0, S_RUN = 2'd1, S_DRAIN = 2'd2, S_GAP = 2'd3;

    logic [31:0] scratch       = 32'd0;
    logic [9:0]  mem_addr      = 10'd0;
    logic        autoinc       = 1'b0;
    logic        inject        = 1'b0;
    logic [15:0] passes_reg    = 16'd1;
    logic [15:0] n_passes      = 16'd1;
    logic [15:0] passes_done   = 16'd0;
    logic        busy          = 1'b0;
    logic        done          = 1'b0;
    logic [31:0] errs          = 32'd0;
    logic [31:0] first_err     = 32'hFFFF_FFFF;
    logic [1:0]  st            = S_IDLE;
    logic [2:0]  m_e           = 3'd0;
    logic [9:0]  m_k           = 10'd0;
    logic        m_j           = 1'b0;
    logic [3:0]  gapc          = 4'd0;
    logic        cmp_v         = 1'b0;
    logic        cmp_bg        = 1'b0;
    logic        cmp_e1        = 1'b0;
    logic [9:0]  cmp_addr      = 10'd0;
    logic        rd_pend       = 1'b0;
    logic        rd_isram      = 1'b0;
    logic        rd_zero       = 1'b0;
    logic [31:0] rom_dout      = 32'd0;
    logic [31:0] ram_dout      = 32'd0;

    // Address decode: word index (h_addr[1:0] ignored, registers on 4-byte steps).
    logic [9:0] widx;
    assign widx = h_addr[11:2];

    // The ignored byte-offset bits and the primitive's status outputs feed a term that is
    // always 0 (a value cannot be both 0 and non-zero); synthesis removes it.
    logic [2:0] spare_bits;
    logic       spare_zero;
    assign spare_bits = {h_addr[1:0], cfgclk_w ^ datavalid_w};
    assign spare_zero = (spare_bits == 3'd0) && (spare_bits != 3'd0);

    // ---------------- march op decode ----------------
    logic       m_write, m_last, m_val;
    logic [9:0] m_addr;
    always_comb begin
        m_write = (m_e == 3'd0) || ((m_e != 3'd5) && m_j);
        m_last  = (m_e == 3'd0) || (m_e == 3'd5) || m_j;
        if (m_e == 3'd1 || m_e == 3'd3)      m_val = m_j;
        else if (m_e == 3'd2 || m_e == 3'd4) m_val = ~m_j;
        else                                 m_val = 1'b0;
        m_addr = (m_e < 3'd3) ? m_k : (10'd1023 - m_k);
    end

    // ---------------- RAM port: the march owns it while BUSY ----------------
    logic [9:0]  ram_a;
    logic        ram_we;
    logic [31:0] ram_wd;
    always_comb begin
        if (busy) begin
            ram_a  = m_addr;
            ram_we = (st == S_RUN) && m_write;
            ram_wd = {32{m_val}};
        end else begin
            ram_a  = mem_addr;
            ram_we = h_we && (widx == 10'd6);
            ram_wd = h_wdata;
        end
    end

    always_ff @(posedge clk) begin
        if (ram_we) ram[ram_a] <= ram_wd;
        ram_dout <= ram[ram_a];      // read-first, 1 clock
        rom_dout <= rom[mem_addr];
    end

    // ---------------- checker compare (1 clock after the read issue) ----------------
    logic [31:0] got_word;
    logic        mismatch;
    always_comb begin
        got_word = ram_dout;
        // INJECT_FAULT: the compare sees bit 0 of the word at FAULT_ADDR inverted, once per pass
        // (element 1 read); the stored RAM data is untouched.
        if (inject && cmp_e1 && (cmp_addr == FAULT_ADDR)) got_word[0] = ~ram_dout[0];
        mismatch = cmp_v && (got_word != {32{cmp_bg}});
    end

    // ---------------- read data for the non-memory registers ----------------
    logic [31:0] reg_rd;
    always_comb begin
        case (widx)
            10'd0:   reg_rd = DESIGN_ID;
            10'd1:   reg_rd = build_word;
            10'd2:   reg_rd = scratch;
            10'd4:   reg_rd = {22'd0, mem_addr};
            10'd7:   reg_rd = {31'd0, autoinc};
            10'd8:   reg_rd = {30'd0, inject, 1'b0};
            10'd9:   reg_rd = {16'd0, passes_reg};
            10'd10:  reg_rd = {passes_done, 14'd0, done, busy};
            10'd11:  reg_rd = errs;
            10'd12:  reg_rd = first_err;
            default: reg_rd = 32'd0;
        endcase
    end

    // ---------------- main sequential block ----------------
    initial h_rdata = 32'd0;   // h_rdata has no reset: loaded by h_re and held

    always_ff @(posedge clk) begin
        if (rst) begin
            scratch     <= 32'd0;
            mem_addr    <= 10'd0;
            autoinc     <= 1'b0;
            inject      <= 1'b0;
            passes_reg  <= 16'd1;
            n_passes    <= 16'd1;
            passes_done <= 16'd0;
            busy        <= 1'b0;
            done        <= 1'b0;
            errs        <= 32'd0;
            first_err   <= 32'hFFFF_FFFF;
            st          <= S_IDLE;
            m_e         <= 3'd0;
            m_k         <= 10'd0;
            m_j         <= 1'b0;
            gapc        <= 4'd0;
            cmp_v       <= 1'b0;
            rd_pend     <= 1'b0;
        end else begin
            // ---- host read: non-memory registers answer in 1 clock, ROM/RAM in 2 ----
            if (rd_pend) begin
                rd_pend <= 1'b0;
                h_rdata <= rd_zero ? 32'd0 : (rd_isram ? ram_dout : rom_dout);
            end
            if (h_re) begin
                rd_pend <= 1'b0;
                h_rdata <= reg_rd;
                if (widx == 10'd5) begin                 // ROM_DATA
                    rd_pend  <= !spare_zero;
                    rd_isram <= 1'b0;
                    rd_zero  <= 1'b0;
                    if (autoinc) mem_addr <= mem_addr + 10'd1;
                end else if (widx == 10'd6) begin        // RAM_DATA: reads 0 while BUSY, no autoinc
                    if (!busy) begin
                        rd_pend  <= 1'b1;
                        rd_isram <= 1'b1;
                        rd_zero  <= 1'b0;
                        if (autoinc) mem_addr <= mem_addr + 10'd1;
                    end else begin
                        h_rdata <= 32'd0;
                    end
                end
            end

            // ---- host write ----
            if (h_we) begin
                case (widx)
                    10'd2:  scratch    <= h_wdata;
                    10'd4:  mem_addr   <= h_wdata[9:0];
                    10'd6:  if (!busy && autoinc) mem_addr <= mem_addr + 10'd1;   // the write itself is in the RAM port
                    10'd7:  autoinc    <= h_wdata[0];
                    10'd8:  inject     <= h_wdata[1];
                    10'd9:  passes_reg <= h_wdata[15:0];
                    default: ;
                endcase
            end

            // ---- march engine ----
            cmp_v <= 1'b0;
            if (mismatch) begin
                if (errs != 32'hFFFF_FFFF) errs <= errs + 32'd1;          // saturates
                if (first_err == 32'hFFFF_FFFF) first_err <= {22'd0, cmp_addr};
            end
            case (st)
                S_RUN: begin
                    if (!m_write) begin
                        cmp_v    <= 1'b1;
                        cmp_bg   <= m_val;
                        cmp_e1   <= (m_e == 3'd1);
                        cmp_addr <= m_addr;
                    end
                    if (m_last) begin
                        m_j <= 1'b0;
                        if (m_k == 10'd1023) begin
                            m_k <= 10'd0;
                            if (m_e == 3'd5) begin
                                m_e <= 3'd0;
                                st  <= S_DRAIN;
                            end else begin
                                m_e <= m_e + 3'd1;
                            end
                        end else begin
                            m_k <= m_k + 10'd1;
                        end
                    end else begin
                        m_j <= 1'b1;
                    end
                end
                S_DRAIN: begin   // the last compare happens in this clock
                    passes_done <= passes_done + 16'd1;
                    if ((passes_done + 16'd1) >= n_passes) begin
                        busy <= 1'b0;
                        done <= 1'b1;
                        st   <= S_IDLE;
                    end else begin
                        gapc <= 4'(GAP_CLOCKS - 1);
                        st   <= S_GAP;
                    end
                end
                S_GAP: begin
                    if (gapc == 4'd0) st <= S_RUN;
                    else gapc <= gapc - 4'd1;
                end
                default: ;
            endcase

            // ---- START (last, so it wins; only accepted while idle) ----
            if (h_we && (widx == 10'd8) && h_wdata[0] && !busy) begin
                busy        <= 1'b1;
                done        <= 1'b0;
                passes_done <= 16'd0;
                errs        <= 32'd0;
                first_err   <= 32'hFFFF_FFFF;
                n_passes    <= (passes_reg == 16'd0) ? 16'd1 : passes_reg;
                m_e         <= 3'd0;
                m_k         <= 10'd0;
                m_j         <= 1'b0;
                st          <= S_RUN;
            end
        end
    end

    assign led = {done, busy};
endmodule
