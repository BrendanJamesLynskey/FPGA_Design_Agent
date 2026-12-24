// Register core: common map, MEM_ADDR/AUTOINC, ROM, RAM and the March C- engine.
// Reset model "reprogram": every register has an initial value, there is no reset input.
//
// Readings chosen where the spec leaves two:
//  * h_we and h_re in the same clock: the write is applied last (a write to MEM_ADDR wins).
//  * a RAM_DATA access blocked by BUSY changes nothing, MEM_ADDR does not auto-increment.
//  * ROM_DATA access is unaffected by BUSY; DONE holds until the next START.
//  * the fault is injected in the first checked read of FAULT_ADDR of the all-one
//    background half of each pass (one error per pass; the bench expects it not yet
//    counted in the first half of a pass).
module p2_bram_rom_core #(
    parameter logic [31:0] DESIGN_ID     = 32'h20920001,
    parameter logic [31:0] RAM_INIT_BASE = 32'hC0DE0000,
    parameter string       ROM_INIT_FILE = "data/rom_init.hex",
    parameter logic [9:0]  FAULT_ADDR    = 10'd5
) (
    input  logic        clk,
    input  logic        h_we,
    input  logic        h_re,
    input  logic [11:0] h_addr,
    input  logic [31:0] h_wdata,
    output logic [31:0] h_rdata,
    output logic [1:0]  led,
    output logic        sfp_tx_disable
);
    // ---------------- memories ----------------
    (* rom_style = "block" *) logic [31:0] rom [0:1023];
    (* ram_style = "block" *) logic [31:0] ram [0:1023];
    initial $readmemh(ROM_INIT_FILE, rom);
    initial begin
        for (int i = 0; i < 1024; i++) ram[i] = RAM_INIT_BASE + 32'(i);
    end

    // ---------------- registers ----------------
    logic [31:0] scratch   = 32'd0;
    logic [9:0]  mem_addr  = 10'd0;
    logic        autoinc   = 1'b0;
    logic        inject    = 1'b0;
    logic [15:0] passes    = 16'd1;
    logic [15:0] target    = 16'd1;
    logic        busy      = 1'b0;
    logic        done      = 1'b0;
    logic [15:0] completed = 16'd0;
    logic [31:0] errs      = 32'd0;
    logic [31:0] first_err = 32'hFFFFFFFF;
    logic [31:0] rdata_q   = 32'd0;
    logic        mem_pend  = 1'b0;
    logic        mem_ram   = 1'b0;
    logic        mem_blk   = 1'b0;

    // march engine state
    logic        bg         = 1'b0;   // background: 0 = all zero, 1 = all one
    logic [2:0]  el         = 3'd0;   // element 0..5
    logic [9:0]  idx        = 10'd0;
    logic        ph         = 1'b0;   // 0 = read issue, 1 = write (check stage)
    logic        flush      = 1'b0;
    logic        chk_v      = 1'b0;
    logic        chk_one    = 1'b0;
    logic        chk_zw     = 1'b0;
    logic [9:0]  chk_addr   = 10'd0;
    logic        fault_used = 1'b0;

    logic [31:0] rom_q = 32'd0;
    logic [31:0] ram_q = 32'd0;

    logic [31:0] usr_data;
    logic        usr_cfgclk, usr_dv;
    USR_ACCESSE2 u_usr (.DATA(usr_data), .CFGCLK(usr_cfgclk), .DATAVALID(usr_dv));

    logic unused_ok;
    assign unused_ok = &{1'b0, usr_cfgclk, usr_dv, h_addr[1:0]};

    wire [9:0] h_w = h_addr[11:2];

    // ---------------- RAM and ROM ports ----------------
    wire eng_run   = busy && !flush;
    wire el_rw     = (el >= 3'd1) && (el <= 3'd4);
    wire m_rd      = eng_run && ((el_rw && !ph) || (el == 3'd5));
    wire m_wr      = eng_run && ((el == 3'd0) || (el_rw && ph));
    wire host_wr   = h_we && (h_w == 10'd6) && !busy;
    wire wr_one    = el[0] ? !bg : bg;         // data written by the element (even el: bg, odd: not bg)
    wire exp_one   = el[0] ? bg : !bg;         // value the element reads expect (el 5: bg)

    logic        ram_we, ram_re;
    logic [9:0]  ram_waddr, ram_raddr;
    logic [31:0] ram_wdata;
    always_comb begin
        if (busy) begin
            ram_we    = m_wr || chk_zw;
            ram_waddr = chk_zw ? chk_addr : idx;
            ram_wdata = chk_zw ? 32'd0 : {32{wr_one}};
            ram_re    = m_rd;
            ram_raddr = idx;
        end else begin
            ram_we    = host_wr;
            ram_waddr = mem_addr;
            ram_wdata = h_wdata;
            ram_re    = 1'b1;
            ram_raddr = mem_addr;
        end
    end

    always_ff @(posedge clk) begin
        rom_q <= rom[mem_addr];
        if (ram_we) ram[ram_waddr] <= ram_wdata;
        if (ram_re) ram_q <= ram[ram_raddr];
    end

    // ---------------- control ----------------
    wire         fire    = inject && bg && (chk_addr == FAULT_ADDR) && !fault_used;
    wire [31:0]  got     = ram_q ^ {31'd0, fire};
    wire         wrong   = chk_v && (got != {32{chk_one}});
    wire         up_el   = (el == 3'd1) || (el == 3'd2);
    wire         el_last = up_el ? (idx == 10'd1023) : (idx == 10'd0);

    always_ff @(posedge clk) begin
        // second stage of a ROM/RAM read: data is one clock old in rom_q/ram_q
        if (mem_pend) begin
            mem_pend <= 1'b0;
            rdata_q  <= mem_blk ? 32'd0 : (mem_ram ? ram_q : rom_q);
        end

        // ---- march engine ----
        chk_v  <= 1'b0;
        chk_zw <= 1'b0;
        if (chk_v && fire) fault_used <= 1'b1;
        if (wrong) begin
            errs <= errs + 32'd1;
            if (first_err == 32'hFFFFFFFF) first_err <= {22'd0, chk_addr};
        end
        if (eng_run) begin
            case (el)
                3'd0: begin
                    if (idx == 10'd1023) begin el <= 3'd1; idx <= 10'd0; end
                    else idx <= idx + 10'd1;
                end
                3'd1, 3'd2, 3'd3, 3'd4: begin
                    if (!ph) begin
                        ph <= 1'b1; chk_v <= 1'b1; chk_one <= exp_one; chk_addr <= idx;
                    end else begin
                        ph <= 1'b0;
                        if (el_last) begin
                            el  <= el + 3'd1;
                            idx <= (el == 3'd1) ? 10'd0 : 10'd1023;
                        end else if (up_el) idx <= idx + 10'd1;
                        else idx <= idx - 10'd1;
                    end
                end
                default: begin   // element 5: down(r0), one read per clock
                    chk_v <= 1'b1; chk_one <= exp_one; chk_addr <= idx; chk_zw <= 1'b1;
                    if (idx == 10'd0) flush <= 1'b1;
                    else idx <= idx - 10'd1;
                end
            endcase
        end
        if (busy && flush) begin
            flush <= 1'b0;
            el    <= 3'd0;
            idx   <= 10'd0;
            ph    <= 1'b0;
            if (!bg) bg <= 1'b1;
            else begin
                bg         <= 1'b0;
                completed  <= completed + 16'd1;
                fault_used <= 1'b0;
                if ((completed + 16'd1) == target) begin
                    busy <= 1'b0;
                    done <= 1'b1;
                end
            end
        end

        // ---- host reads (value shown within 2 clocks and held) ----
        if (h_re) begin
            mem_pend <= 1'b0;
            case (h_w)
                10'd0:  rdata_q <= DESIGN_ID;
                10'd1:  rdata_q <= usr_data;
                10'd2:  rdata_q <= scratch;
                10'd4:  rdata_q <= {22'd0, mem_addr};
                10'd5: begin
                    mem_pend <= 1'b1; mem_ram <= 1'b0; mem_blk <= 1'b0;
                    if (autoinc) mem_addr <= mem_addr + 10'd1;
                end
                10'd6: begin
                    mem_pend <= 1'b1; mem_ram <= 1'b1; mem_blk <= busy;
                    if (autoinc && !busy) mem_addr <= mem_addr + 10'd1;
                end
                10'd7:  rdata_q <= {31'd0, autoinc};
                10'd8:  rdata_q <= {30'd0, inject, 1'b0};
                10'd9:  rdata_q <= {16'd0, passes};
                10'd10: rdata_q <= {completed, 14'd0, done, busy};
                10'd11: rdata_q <= errs;
                10'd12: rdata_q <= first_err;
                default: rdata_q <= 32'd0;
            endcase
        end

        // ---- host writes (take effect on the next clock) ----
        if (h_we) begin
            case (h_w)
                10'd2: scratch <= h_wdata;
                10'd4: mem_addr <= h_wdata[9:0];
                10'd6: if (!busy && autoinc) mem_addr <= mem_addr + 10'd1;
                10'd7: autoinc <= h_wdata[0];
                10'd8: begin
                    inject <= h_wdata[1];
                    if (h_wdata[0] && !busy) begin   // START
                        errs       <= 32'd0;
                        completed  <= 16'd0;
                        done       <= 1'b0;
                        first_err  <= 32'hFFFFFFFF;
                        target     <= (passes == 16'd0) ? 16'd1 : passes;
                        busy       <= 1'b1;
                        bg         <= 1'b0;
                        el         <= 3'd0;
                        idx        <= 10'd0;
                        ph         <= 1'b0;
                        flush      <= 1'b0;
                        fault_used <= 1'b0;
                    end
                end
                10'd9: passes <= h_wdata[15:0];
                default: ;
            endcase
            // MEM_ADDR write wins over an increment by the same-clock write above
            if (h_w == 10'd4) mem_addr <= h_wdata[9:0];
        end
    end

    assign h_rdata        = rdata_q;
    assign led            = {done, busy};
    assign sfp_tx_disable = 1'b1;
endmodule
