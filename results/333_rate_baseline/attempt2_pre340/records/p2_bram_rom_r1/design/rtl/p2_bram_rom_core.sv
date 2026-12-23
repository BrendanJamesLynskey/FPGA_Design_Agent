// p2_bram_rom_core: register core with ROM, RAM and a March C- memory test.
// Register port in clk domain: writes take effect the clock after h_we; h_rdata shows the
// addressed register 2 clocks after h_re (strobe edge E0, data after E1) and holds it.
module p2_bram_rom_core #(
    parameter logic [31:0] DESIGN_ID     = 32'h20920001,
    parameter logic [31:0] RAM_INIT_BASE = 32'hC0DE0000,
    parameter logic [9:0]  FAULT_ADDR    = 10'd5,
    parameter string       ROM_FILE      = "data/rom_init.hex"
) (
    input  logic        clk,
    input  logic        rst,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    localparam logic [31:0] ALL1 = 32'hFFFF_FFFF;

    // ---------------- build stamp ----------------
    logic [31:0] usr_word;
    logic        usr_cfgclk, usr_valid;
    USR_ACCESSE2 u_usr (.CFGCLK(usr_cfgclk), .DATA(usr_word), .DATAVALID(usr_valid));
    logic unused_usr;
    assign unused_usr = usr_cfgclk ^ usr_valid;

    // ---------------- registers (reset model reprogram: initial value = reset value) ----------------
    logic [31:0] scratch     = 32'h0;
    logic [9:0]  mem_addr    = 10'h0;
    logic        autoinc     = 1'b0;
    logic        inject      = 1'b0;
    logic [15:0] passes_reg  = 16'd1;
    logic        busy        = 1'b0;
    logic        done        = 1'b0;
    logic [15:0] passes_done = 16'h0;
    logic [31:0] errs        = 32'h0;
    logic [31:0] first_err   = 32'hFFFF_FFFF;
    logic [15:0] target      = 16'd1;
    logic        m_drain     = 1'b0;
    logic [2:0]  m_ph        = 3'd0;
    logic [9:0]  m_addr      = 10'h0;
    logic        m_sub       = 1'b0;
    logic        c_vld       = 1'b0;
    logic        c_e         = 1'b0;
    logic [9:0]  c_addr      = 10'h0;
    logic        rd_v        = 1'b0;
    logic [11:0] rd_a        = 12'h0;

    // ---------------- memories ----------------
    (* ram_style = "block" *) logic [31:0] rom [0:1023];
    (* ram_style = "block" *) logic [31:0] ram [0:1023];
    logic [31:0] rom_q;
    logic [31:0] ram_q;

    initial begin
        $readmemh(ROM_FILE, rom);
        for (int i = 0; i < 1024; i++) ram[i] = RAM_INIT_BASE + 32'(i);
    end

    // ---------------- march operation decode ----------------
    logic m_rd, m_we, m_adv, m_e1, m_up, m_last, m_run;
    logic [31:0] m_din;
    always_comb begin
        m_rd  = 1'b0;
        m_we  = 1'b0;
        m_din = 32'h0;
        m_e1  = 1'b0;
        m_adv = 1'b1;
        case (m_ph)
            3'd0: m_we = 1'b1;                                   // up(w0)
            3'd1, 3'd3: begin                                    // (r0,w1)
                if (!m_sub) begin m_rd = 1'b1; m_e1 = 1'b0; m_adv = 1'b0; end
                else begin m_we = 1'b1; m_din = ALL1; end
            end
            3'd2, 3'd4: begin                                    // (r1,w0)
                if (!m_sub) begin m_rd = 1'b1; m_e1 = 1'b1; m_adv = 1'b0; end
                else begin m_we = 1'b1; end
            end
            3'd5: begin m_rd = 1'b1; m_e1 = 1'b0; end            // down(r0)
            default: ;
        endcase
        m_up   = (m_ph < 3'd3);
        m_last = m_up ? (m_addr == 10'd1023) : (m_addr == 10'd0);
        m_run  = busy && !m_drain;
    end

    // ---------------- RAM port: the test owns it while BUSY ----------------
    logic        h_ram_wr;
    logic        ram_we;
    logic [9:0]  ram_a;
    logic [31:0] ram_d;
    assign h_ram_wr = h_we && (h_addr == 12'h018) && !busy;
    assign ram_we   = busy ? (m_run && m_we) : h_ram_wr;
    assign ram_a    = busy ? m_addr : mem_addr;
    assign ram_d    = busy ? m_din : h_wdata;

    always_ff @(posedge clk) begin
        if (ram_we) ram[ram_a] <= ram_d;
        ram_q <= ram[ram_a];
        rom_q <= rom[mem_addr];
    end

    // ---------------- read mux (evaluated one clock after h_re) ----------------
    logic [31:0] rd_mux;
    always_comb begin
        case (rd_a)
            12'h000: rd_mux = DESIGN_ID;
            12'h004: rd_mux = usr_word;
            12'h008: rd_mux = scratch;
            12'h010: rd_mux = {22'h0, mem_addr};
            12'h014: rd_mux = rom_q;
            12'h018: rd_mux = busy ? 32'h0 : ram_q;
            12'h01C: rd_mux = {31'h0, autoinc};
            12'h020: rd_mux = {30'h0, inject, 1'b0};
            12'h024: rd_mux = {16'h0, passes_reg};
            12'h028: rd_mux = {passes_done, 14'h0, done, busy};
            12'h02C: rd_mux = errs;
            12'h030: rd_mux = first_err;
            default: rd_mux = 32'h0;
        endcase
    end

    // passes_done < target <= 65535 while running, so the increment does not wrap
    logic [15:0] pd_next;
    assign pd_next = passes_done + 16'd1;

    // ---------------- sequential ----------------
    always_ff @(posedge clk) begin
        if (rst) begin
            scratch     <= 32'h0;
            mem_addr    <= 10'h0;
            autoinc     <= 1'b0;
            inject      <= 1'b0;
            passes_reg  <= 16'd1;
            busy        <= 1'b0;
            done        <= 1'b0;
            passes_done <= 16'h0;
            errs        <= 32'h0;
            first_err   <= ALL1;
            target      <= 16'd1;
            m_drain     <= 1'b0;
            m_ph        <= 3'd0;
            m_addr      <= 10'h0;
            m_sub       <= 1'b0;
            c_vld       <= 1'b0;
            c_e         <= 1'b0;
            c_addr      <= 10'h0;
            rd_v        <= 1'b0;
            rd_a        <= 12'h0;
            h_rdata     <= 32'h0;
        end else begin
            rd_v <= h_re;
            rd_a <= h_addr;
            if (rd_v) h_rdata <= rd_mux;

            // AUTOINC on ROM_DATA / RAM_DATA read (RAM read while BUSY returns 0 and does not increment)
            if (h_re && autoinc && (h_addr == 12'h014 || (h_addr == 12'h018 && !busy)))
                mem_addr <= mem_addr + 10'd1;
            if (h_ram_wr && autoinc) mem_addr <= mem_addr + 10'd1;

            if (h_we) begin
                case (h_addr)
                    12'h008: scratch    <= h_wdata;
                    12'h010: mem_addr   <= h_wdata[9:0];   // wins over AUTOINC if both in one clock
                    12'h01C: autoinc    <= h_wdata[0];
                    12'h020: begin
                        inject <= h_wdata[1];
                        if (h_wdata[0] && !busy) begin     // START (ignored while BUSY)
                            busy        <= 1'b1;
                            done        <= 1'b0;
                            passes_done <= 16'h0;
                            errs        <= 32'h0;
                            first_err   <= ALL1;
                            target      <= (passes_reg == 16'h0) ? 16'd1 : passes_reg;
                            m_ph        <= 3'd0;
                            m_addr      <= 10'h0;
                            m_sub       <= 1'b0;
                            m_drain     <= 1'b0;
                        end
                    end
                    12'h024: passes_reg <= h_wdata[15:0];
                    default: ;
                endcase
            end

            // March engine
            c_vld <= 1'b0;
            if (busy) begin
                // compare stage: the read issued last clock is in ram_q
                // Reading: first_err is the address of the first wrong word since START
                // (with the fault injected on every pass this is the first pass).
                if (c_vld && (ram_q != {32{c_e}})) begin
                    errs <= errs + 32'd1;
                    if (first_err == ALL1) first_err <= {22'h0, c_addr};
                end
                if (m_drain) begin
                    m_drain     <= 1'b0;
                    passes_done <= pd_next;
                    if (pd_next == target) begin
                        busy <= 1'b0;
                        done <= 1'b1;
                    end else begin
                        m_ph   <= 3'd0;
                        m_addr <= 10'h0;
                        m_sub  <= 1'b0;
                    end
                end else begin
                    c_vld  <= m_rd;
                    c_e    <= m_e1 ^ (inject && (m_ph == 3'd1) && (m_addr == FAULT_ADDR));
                    c_addr <= m_addr;
                    m_sub  <= !m_adv;
                    if (m_adv) begin
                        if (m_last && (m_ph == 3'd5)) m_drain <= 1'b1;
                        if (m_last && (m_ph != 3'd5)) m_ph <= m_ph + 3'd1;
                        if (!(m_last && (m_ph == 3'd2)))
                            m_addr <= m_up ? (m_addr + 10'd1) : (m_addr - 10'd1);
                    end
                end
            end
        end
    end

    assign led            = {done, busy};
    assign sfp_tx_disable = 1'b1;
endmodule
