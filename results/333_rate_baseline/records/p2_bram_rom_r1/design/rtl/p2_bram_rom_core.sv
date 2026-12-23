// Register core: ROM, RAM, MEM_ADDR/AUTOINC and March C- engine behind the h_* register port.
// Reset model: reprogram. Control registers carry initial values; rst (same values) only restarts them.
//
// RAM: 1024 x (8-bit epoch + 32-bit data) block RAM. A word whose stored epoch differs from the current
// epoch has not been written since configuration (or since the last rst) and reads as RAM_INIT_BASE + address.
// So every rst restores the documented power-up contents in one clock without a 1024-clock scrub.
//
// March engine: one RAM operation per clock. The block RAM is read-first, so "r x, w y" at one address is
// a single clock: the old word comes out one clock later and is compared then (stage cmp_*).
module p2_bram_rom_core #(
    parameter logic [31:0] DESIGN_ID     = 32'h20920001,
    parameter logic [31:0] RAM_INIT_BASE = 32'hC0DE0000,
    parameter logic [9:0]  INJECT_ADDR   = 10'd5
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
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCR = 12'h008, A_MADDR = 12'h010,
                            A_ROM = 12'h014, A_RAM = 12'h018, A_MCTRL = 12'h01C, A_MARCH = 12'h020,
                            A_PASSES = 12'h024, A_STATUS = 12'h028, A_ERRS = 12'h02C, A_FIRST = 12'h030;

    assign sfp_tx_disable = 1'b1;

    // ---- BUILD word (USR_ACCESS; static after configuration, sampled by the read) ----
    logic [31:0] usr_data, build_w;
    logic        usr_cfgclk, usr_valid;
    USR_ACCESSE2 u_usr (.CFGCLK(usr_cfgclk), .DATA(usr_data), .DATAVALID(usr_valid));
    // usr_cfgclk is not used as data: the AND with 0 only ties the pin to a use.
    assign build_w = (usr_valid && !(usr_cfgclk && 1'b0)) ? usr_data : 32'd0;

    // ---- ROM (block RAM, 1-clock read at MEM_ADDR) ----
    logic [31:0] rom [0:1023];
    initial $readmemh("data/rom_init.hex", rom);
    logic [31:0] rom_dout = 32'd0;
    logic [9:0]  mem_addr = 10'd0;
    always_ff @(posedge clk) rom_dout <= rom[mem_addr];

    // ---- RAM (block RAM, one port shared by host and engine) ----
    logic [7:0]  epoch = 8'd1;
    logic [39:0] ram [0:1023];
    initial for (int i = 0; i < 1024; i++) ram[i] = 40'd0;
    logic [39:0] ram_raw    = 40'd0;
    logic [9:0]  ram_addr_q = 10'd0;
    logic [9:0]  ram_addr;
    logic        ram_we;
    logic [31:0] ram_din;
    always_ff @(posedge clk) begin
        if (ram_we) ram[ram_addr] <= {epoch, ram_din};
        ram_raw    <= ram[ram_addr];       // read-first
        ram_addr_q <= ram_addr;
    end
    logic [31:0] ram_dout;
    assign ram_dout = (ram_raw[39:32] == epoch) ? ram_raw[31:0] : (RAM_INIT_BASE + {22'd0, ram_addr_q});

    // ---- state ----
    logic [31:0] scratch     = 32'd0;
    logic        autoinc     = 1'b0;
    logic        inject      = 1'b0;
    logic [15:0] passes_reg  = 16'd1;
    logic [15:0] target      = 16'd1;
    logic        busy        = 1'b0;
    logic        done        = 1'b0;
    logic [15:0] passes_done = 16'd0;
    logic [31:0] errs        = 32'd0;
    logic [31:0] first_err   = 32'hFFFFFFFF;
    logic        bg          = 1'b0;
    logic [2:0]  phase       = 3'd0;      // 0..5 March phases, 6 drain
    logic [9:0]  idx         = 10'd0;
    logic        fault_done  = 1'b0;
    logic        cmp_v       = 1'b0;
    logic        cmp_exp     = 1'b0;
    logic        cmp_flip    = 1'b0;
    logic [9:0]  cmp_addr    = 10'd0;
    logic        rd_bram     = 1'b0;
    logic        rd_sel      = 1'b0;   // 0 ROM, 1 RAM
    logic        rd_busy     = 1'b0;
    logic [1:0]  led_q       = 2'b00;

    // ---- engine combinational ----
    logic [9:0]  eng_addr;
    logic        eng_we;
    logic [31:0] eng_din;
    logic        rd_bit, wr_bit, has_wr, is_rd, flip, mism;
    always_comb begin
        is_rd    = (phase != 3'd0) && (phase != 3'd6);
        eng_addr = (phase >= 3'd3) ? ~idx : idx;
        has_wr   = (phase != 3'd6) && !((phase == 3'd5) && !bg);
        case (phase)
            3'd1, 3'd3, 3'd5: begin rd_bit = bg;  wr_bit = ~bg; end
            3'd2, 3'd4:       begin rd_bit = ~bg; wr_bit = bg;  end
            default:          begin rd_bit = bg;  wr_bit = bg;  end
        endcase
        eng_we  = has_wr;
        eng_din = {32{wr_bit}};
        // Fault (reading chosen as in model.py): first read of INJECT_ADDR in each pass is seen inverted.
        flip = busy && is_rd && inject && (eng_addr == INJECT_ADDR) && !fault_done;
        mism = cmp_v && ((ram_dout ^ {32{cmp_flip}}) != {32{cmp_exp}});
    end

    wire host_ram_wr = h_we && (h_addr == A_RAM) && !busy;
    assign ram_addr = busy ? eng_addr : mem_addr;
    assign ram_we   = busy ? eng_we   : host_ram_wr;
    assign ram_din  = busy ? eng_din  : h_wdata;

    always_ff @(posedge clk) begin
        led_q <= {done && (errs == 32'd0), busy};
        // second stage of a block-RAM read
        rd_bram <= 1'b0;
        if (rd_bram) h_rdata <= rd_sel ? (rd_busy ? 32'd0 : ram_dout) : rom_dout;
        cmp_v <= 1'b0;

        if (rst) begin
            epoch <= epoch + 8'd1;
            scratch <= 32'd0; mem_addr <= 10'd0; autoinc <= 1'b0; inject <= 1'b0; passes_reg <= 16'd1;
            target <= 16'd1; busy <= 1'b0; done <= 1'b0; passes_done <= 16'd0; errs <= 32'd0;
            first_err <= 32'hFFFFFFFF; bg <= 1'b0; phase <= 3'd0; idx <= 10'd0;
            fault_done <= 1'b0;
        end else begin
            // ---- host writes (take effect the clock after h_we) ----
            if (h_we) begin
                case (h_addr)
                    A_SCR:    scratch <= h_wdata;
                    A_MADDR:  mem_addr <= h_wdata[9:0];
                    A_RAM:    if (!busy && autoinc) mem_addr <= mem_addr + 10'd1;
                    A_MCTRL:  autoinc <= h_wdata[0];
                    A_PASSES: passes_reg <= h_wdata[15:0];
                    A_MARCH: begin
                        inject <= h_wdata[1];
                        if (h_wdata[0] && !busy) begin   // START ignored while BUSY
                            busy <= 1'b1; done <= 1'b0; errs <= 32'd0; first_err <= 32'hFFFFFFFF;
                            passes_done <= 16'd0;
                            target <= (passes_reg == 16'd0) ? 16'd1 : passes_reg;
                            bg <= 1'b0; phase <= 3'd0; idx <= 10'd0; fault_done <= 1'b0;
                        end
                    end
                    default: ;
                endcase
            end
            // ---- host reads: registers answer now, block RAMs one clock later ----
            if (h_re) begin
                case (h_addr)
                    A_ID:     h_rdata <= DESIGN_ID;
                    A_BUILD:  h_rdata <= build_w;
                    A_SCR:    h_rdata <= scratch;
                    A_MADDR:  h_rdata <= {22'd0, mem_addr};
                    A_ROM: begin
                        rd_bram <= 1'b1; rd_sel <= 1'b0;
                        if (autoinc) mem_addr <= mem_addr + 10'd1;
                    end
                    A_RAM: begin
                        rd_bram <= 1'b1; rd_sel <= 1'b1; rd_busy <= busy;
                        if (autoinc && !busy) mem_addr <= mem_addr + 10'd1;
                    end
                    A_MCTRL:  h_rdata <= {31'd0, autoinc};
                    A_MARCH:  h_rdata <= {30'd0, inject, 1'b0};
                    A_PASSES: h_rdata <= {16'd0, passes_reg};
                    A_STATUS: h_rdata <= {passes_done, 14'd0, done, busy};
                    A_ERRS:   h_rdata <= errs;
                    A_FIRST:  h_rdata <= first_err;
                    default:  h_rdata <= 32'd0;
                endcase
            end
            // ---- compare stage: the word read one clock ago ----
            if (mism) begin
                errs <= errs + 32'd1;
                if (first_err == 32'hFFFFFFFF) first_err <= {22'd0, cmp_addr};
            end
            // ---- March C- engine: one operation per clock ----
            if (busy) begin
                if (phase == 3'd6) begin   // drain: last compare done, close the pass
                    phase <= 3'd0; bg <= 1'b0; idx <= 10'd0; fault_done <= 1'b0;
                    passes_done <= passes_done + 16'd1;
                    if ((passes_done + 16'd1) >= target) begin busy <= 1'b0; done <= 1'b1; end
                end else begin
                    cmp_v <= is_rd; cmp_exp <= rd_bit; cmp_flip <= flip; cmp_addr <= eng_addr;
                    if (flip) fault_done <= 1'b1;
                    if (idx == 10'h3FF) begin
                        idx <= 10'd0;
                        if (phase == 3'd5) begin
                            if (bg) phase <= 3'd6;
                            else begin phase <= 3'd0; bg <= 1'b1; end
                        end else phase <= phase + 3'd1;
                    end else idx <= idx + 10'd1;
                end
            end
        end
    end

    assign led = led_q;
    initial h_rdata = 32'd0;
endmodule
