// p2_bram_rom_core: register core with ROM, RAM and a March C- engine behind the h_* register port.
//
// Reading choices (spec leaves them open, see ARCHITECTURE.md):
//  - a ROM_DATA / RAM_DATA read returns the word before the AUTOINC increment;
//  - RAM_DATA access while BUSY (read or write) does not change MEM_ADDR (read returns 0, write ignored);
//  - MARCH_FIRST_ERR is set once per START (later passes and later errors leave it unchanged);
//  - the INJECT_FAULT error is the first compared read of FAULT_ADDR in each pass (compare value xor bit 0).
module p2_bram_rom_core #(
    parameter logic [31:0] DESIGN_ID     = 32'h20920001,
    parameter logic [31:0] RAM_INIT_BASE = 32'hC0DE0000,
    parameter string       ROM_INIT_FILE = "data/rom_init.hex",
    parameter int          FAULT_ADDR    = 5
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
    localparam logic [11:0] A_ID        = 12'h000;
    localparam logic [11:0] A_BUILD     = 12'h004;
    localparam logic [11:0] A_SCRATCH   = 12'h008;
    localparam logic [11:0] A_MEM_ADDR  = 12'h010;
    localparam logic [11:0] A_ROM_DATA  = 12'h014;
    localparam logic [11:0] A_RAM_DATA  = 12'h018;
    localparam logic [11:0] A_MEM_CTRL  = 12'h01C;
    localparam logic [11:0] A_MARCH_CTL = 12'h020;
    localparam logic [11:0] A_PASSES    = 12'h024;
    localparam logic [11:0] A_STATUS    = 12'h028;
    localparam logic [11:0] A_ERRS      = 12'h02C;
    localparam logic [11:0] A_FIRST     = 12'h030;
    localparam logic [9:0]  FAULT_A     = 10'(FAULT_ADDR);

    // ---------------------------------------------------------------- memories
    (* rom_style = "block" *) logic [31:0] rom [0:1023];
    (* ram_style = "block" *) logic [31:0] ram [0:1023];

`ifdef SYNTHESIS
    initial $readmemh(ROM_INIT_FILE, rom);
`else
    // simulation runs from the design's tests/ directory, so the file is one level up
    initial $readmemh({"../", ROM_INIT_FILE}, rom);
`endif

    initial begin
        for (int i = 0; i < 1024; i++) ram[i] = RAM_INIT_BASE + 32'(i);
    end

    // ---------------------------------------------------------------- state
    // USR_ACCESS word: set once at configuration, static afterwards. It comes from the
    // configuration clock domain, so it crosses into clk through a named synchroniser.
    logic [31:0] usr_raw;
    logic [31:0] usr_data;
    logic        usr_cclk;
    USR_ACCESSE2 u_usr (.CFGCLK(usr_cclk), .DATA(usr_raw));

    xpm_cdc_array_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(0), .SIM_ASSERT_CHK(1), .SRC_INPUT_REG(0), .WIDTH(32)
    ) u_usr_sync (
        .src_clk(usr_cclk), .src_in(usr_raw), .dest_clk(clk), .dest_out(usr_data)
    );

    logic [31:0] scratch;
    logic [9:0]  mem_addr;
    logic        autoinc;
    logic        inject;
    logic [15:0] passes_reg;
    logic        busy;
    logic        done;
    logic [15:0] completed;
    logic [31:0] errs;
    logic [31:0] first_err;
    logic [15:0] pass_left;

    typedef enum logic [1:0] {S_IDLE, S_RUN, S_DRAIN} st_t;
    st_t         st;
    logic [2:0]  el;
    logic [10:0] cnt;
    logic        fault_done;
    logic        chk_v;
    logic        chk_exp;
    logic [9:0]  chk_addr;

    // read pipeline
    logic        rd_pend;
    logic        rd_sel_rom;
    logic        rd_sel_ram;
    logic [31:0] rd_pre;

    // ---------------------------------------------------------------- March operation decode
    logic        two_op, e_up, op_k, op_w, op_val, el_last;
    logic [9:0]  word_idx, eng_addr;
    always_comb begin
        two_op   = (el != 3'd0) && (el != 3'd5);
        e_up     = (el < 3'd3);
        word_idx = two_op ? cnt[10:1] : cnt[9:0];
        op_k     = two_op && cnt[0];
        eng_addr = e_up ? word_idx : ~word_idx;           // 1023 - x
        op_w     = (el == 3'd0) || op_k;
        if (el == 3'd1 || el == 3'd3) op_val = op_k;
        else if (el == 3'd2 || el == 3'd4) op_val = ~op_k;
        else op_val = 1'b0;
        el_last  = (cnt[9:0] == 10'h3FF) && (cnt[10] == two_op);
    end

    // ---------------------------------------------------------------- RAM port (host or engine) and ROM port
    logic        host_ram_wr;
    logic        ram_we;
    logic [9:0]  ram_addr;
    logic [31:0] ram_wd;
    logic [31:0] ram_q;
    logic [31:0] rom_q;
    always_comb begin
        host_ram_wr = h_we && (h_addr == A_RAM_DATA) && !busy;
        ram_we      = busy ? ((st == S_RUN) && op_w) : host_ram_wr;
        ram_addr    = busy ? eng_addr : mem_addr;
        ram_wd      = busy ? {32{op_val}} : h_wdata;
    end

    always_ff @(posedge clk) begin
        if (ram_we) ram[ram_addr] <= ram_wd;
        ram_q <= ram[ram_addr];                           // read-first
        rom_q <= rom[mem_addr];
    end

    // ---------------------------------------------------------------- compare stage
    logic        inj_now;
    logic [31:0] q_eff;
    logic        wrong;
    always_comb begin
        inj_now = inject && (chk_addr == FAULT_A) && !fault_done;
        q_eff   = ram_q ^ {31'b0, inj_now};
        wrong   = chk_v && (q_eff != {32{chk_exp}});
    end

    // ---------------------------------------------------------------- read data of the plain registers
    logic [31:0] rd_mux;
    always_comb begin
        case (h_addr)
            A_ID:        rd_mux = DESIGN_ID;
            A_BUILD:     rd_mux = usr_data;
            A_SCRATCH:   rd_mux = scratch;
            A_MEM_ADDR:  rd_mux = {22'b0, mem_addr};
            A_MEM_CTRL:  rd_mux = {31'b0, autoinc};
            A_MARCH_CTL: rd_mux = {30'b0, inject, 1'b0};
            A_PASSES:    rd_mux = {16'b0, passes_reg};
            A_STATUS:    rd_mux = {completed, 14'b0, done, busy};
            A_ERRS:      rd_mux = errs;
            A_FIRST:     rd_mux = first_err;
            default:     rd_mux = 32'h0;
        endcase
    end

    // ---------------------------------------------------------------- control state
    always_ff @(posedge clk) begin
        // datapath registers without reset
        rd_pre     <= rd_mux;
        rd_sel_rom <= (h_addr == A_ROM_DATA);
        rd_sel_ram <= (h_addr == A_RAM_DATA) && !busy;
        chk_exp    <= op_val;
        chk_addr   <= eng_addr;

        if (rst) begin
            scratch    <= 32'h0;
            mem_addr   <= 10'h0;
            autoinc    <= 1'b0;
            inject     <= 1'b0;
            passes_reg <= 16'd1;
            busy       <= 1'b0;
            done       <= 1'b0;
            completed  <= 16'h0;
            errs       <= 32'h0;
            first_err  <= 32'hFFFF_FFFF;
            st         <= S_IDLE;
            chk_v      <= 1'b0;
            rd_pend    <= 1'b0;
            h_rdata    <= 32'h0;
        end else begin
            // ---- read pipeline: edge 1 (h_re) captures, edge 2 presents
            rd_pend <= h_re;
            if (rd_pend) h_rdata <= rd_sel_rom ? rom_q : (rd_sel_ram ? ram_q : rd_pre);

            // ---- host writes (take effect the clock after h_we)
            if (h_we) begin
                case (h_addr)
                    A_SCRATCH:   scratch <= h_wdata;
                    A_MEM_ADDR:  mem_addr <= h_wdata[9:0];
                    A_RAM_DATA:  if (!busy && autoinc) mem_addr <= mem_addr + 10'd1;
                    A_MEM_CTRL:  autoinc <= h_wdata[0];
                    A_PASSES:    passes_reg <= h_wdata[15:0];
                    A_MARCH_CTL: begin
                        inject <= h_wdata[1];
                        if (h_wdata[0] && !busy) begin       // START (self-clearing: no register bit); ignored while BUSY
                            pass_left  <= (passes_reg == 16'h0) ? 16'd1 : passes_reg;
                            errs       <= 32'h0;
                            first_err  <= 32'hFFFF_FFFF;
                            done       <= 1'b0;
                            completed  <= 16'h0;
                            busy       <= 1'b1;
                            st         <= S_RUN;
                            el         <= 3'd0;
                            cnt        <= 11'd0;
                            fault_done <= 1'b0;
                        end
                    end
                    default: ;
                endcase
            end

            // ---- host reads: AUTOINC after the read (the word returned is the one before the increment)
            if (h_re && autoinc && (h_addr == A_ROM_DATA || (h_addr == A_RAM_DATA && !busy)))
                mem_addr <= mem_addr + 10'd1;

            // ---- engine: issue stage
            chk_v <= (st == S_RUN) && !op_w;
            if (st == S_RUN) begin
                cnt <= cnt + 11'd1;
                if (el_last) begin
                    cnt <= 11'd0;
                    if (el == 3'd5) begin
                        el <= 3'd0;
                        st <= S_DRAIN;
                    end else begin
                        el <= el + 3'd1;
                    end
                end
            end

            // ---- engine: compare stage
            if (chk_v && inj_now) fault_done <= 1'b1;
            if (wrong) begin
                errs <= errs + 32'd1;
                if (first_err == 32'hFFFF_FFFF) first_err <= {22'b0, chk_addr};
            end

            // ---- engine: pass accounting (the last read of the pass is compared in this clock)
            if (st == S_DRAIN) begin
                completed  <= completed + 16'd1;
                fault_done <= 1'b0;
                if (pass_left == 16'd1) begin
                    busy <= 1'b0;
                    done <= 1'b1;
                    st   <= S_IDLE;
                end else begin
                    pass_left <= pass_left - 16'd1;
                    st        <= S_RUN;
                end
            end
        end
    end

    assign led            = {done, busy};
    assign sfp_tx_disable = 1'b1;
endmodule
