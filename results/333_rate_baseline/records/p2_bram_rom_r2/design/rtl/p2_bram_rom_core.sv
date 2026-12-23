// p2_bram_rom_core: register port, 1024x32 ROM, 1024x32 RAM, March C- engine with fault injection.
// Reset model "reprogram": every control register has an initial value equal to its reset value.
//
// Reading chosen for REQ-18 / REQ-51 (spec contradiction): taken literally, March C- with the
// all-one background (inverted data) leaves the RAM all ones, while the spec also says "RAM holds
// all zeros after a run" and "no extra final sweep". The reference model follows the literal
// operation sequence (no extra sweep), so this RTL does the same: RAM ends all ones.
//
// RAM organisation: two banks (even and odd word addresses), 512 x 32 each, one block RAM port
// per bank. The march engine takes one row (an even and an odd word) per clock; a read-and-write
// element (r d, w d') reads and writes the same row in the same clock (read-first), so a pass
// takes 2 x 6 x 512 clocks. Compare order inside a row follows the element's address order, so
// MARCH_FIRST_ERR and MARCH_ERRS are the same as for one word at a time.
module p2_bram_rom_core #(
    parameter logic [31:0] DESIGN_ID     = 32'h20920001,
    parameter logic [31:0] RAM_INIT_BASE = 32'hC0DE0000,
    parameter int          FAULT_ADDR    = 5,
    parameter string       ROM_FILE      = "data/rom_init.hex"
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
    localparam logic [8:0] LASTROW = 9'd511;

    // ---------------- BUILD word (static after configuration) ----------------
    logic [31:0] usr_data;
    logic        usr_cfgclk;
    logic        usr_valid;
    logic        usr_sink;
    USR_ACCESSE2 u_usr (.CFGCLK(usr_cfgclk), .DATA(usr_data), .DATAVALID(usr_valid));
    assign usr_sink = (usr_cfgclk ^ usr_valid) & 1'b0;   // consumes the unused primitive outputs

    // ---------------- registers ----------------
    logic [31:0] scratch     = 32'd0;
    logic [9:0]  mem_addr    = 10'd0;
    logic        autoinc     = 1'b0;
    logic        inject      = 1'b0;
    logic [15:0] passes_reg  = 16'd1;
    logic [15:0] total       = 16'd1;
    logic        busy        = 1'b0;
    logic        done        = 1'b0;
    logic [15:0] passes_done = 16'd0;
    logic [31:0] errs        = 32'd0;
    logic [31:0] first_err   = 32'hFFFFFFFF;

    // ---------------- memories ----------------
    (* rom_style = "block" *) logic [31:0] rom    [0:1023];
    (* ram_style = "block" *) logic [31:0] ram_e  [0:511];
    (* ram_style = "block" *) logic [31:0] ram_o  [0:511];
    logic [31:0] rom_q;
    logic [31:0] ram_qe;
    logic [31:0] ram_qo;

    initial begin
        $readmemh(ROM_FILE, rom);
        for (int i = 0; i < 512; i++) begin
            ram_e[i] = RAM_INIT_BASE + 32'(2 * i);
            ram_o[i] = RAM_INIT_BASE + 32'(2 * i + 1);
        end
    end

    // ---------------- March engine state ----------------
    logic        bg        = 1'b0;
    logic [2:0]  elem      = 3'd0;
    logic [8:0]  eng_row   = 9'd0;
    logic        last_sent = 1'b0;
    logic        fault_done = 1'b0;
    logic        cmp_valid = 1'b0;
    logic        cmp_last  = 1'b0;
    logic        cmp_up    = 1'b1;
    logic [31:0] cmp_exp   = 32'd0;
    logic [8:0]  cmp_row   = 9'd0;

    logic        is_up, has_rd, has_wr, d1r, d1w, last_in_elem, is_last, issue;
    logic [31:0] rd_exp, wr_data;

    always_comb begin
        is_up  = (elem <= 3'd2);
        has_rd = (elem != 3'd0);
        has_wr = (elem != 3'd5);
        d1r    = (elem == 3'd2) || (elem == 3'd4);   // read expects the inverted value
        d1w    = (elem == 3'd1) || (elem == 3'd3);   // write stores the inverted value
        rd_exp  = {32{bg ^ d1r}};
        wr_data = {32{bg ^ d1w}};
        last_in_elem = is_up ? (eng_row == LASTROW) : (eng_row == 9'd0);
        is_last      = bg && (elem == 3'd5) && last_in_elem;
        issue        = busy && !last_sent;
    end

    // ---------------- host decode ----------------
    logic hw_ram, hr_ram, hr_rom, start, inc;
    always_comb begin
        hw_ram = h_we && (h_addr == 12'h018) && !busy;
        hr_ram = h_re && (h_addr == 12'h018) && !busy;
        hr_rom = h_re && (h_addr == 12'h014);
        start  = h_we && (h_addr == 12'h020) && h_wdata[0] && !busy;
        inc    = autoinc && (hw_ram || hr_ram || hr_rom);
    end

    // RAM ports: the march engine owns them while BUSY
    logic [8:0]  ram_row;
    logic        we_e, we_o;
    logic [31:0] wd;
    always_comb begin
        ram_row = busy ? eng_row : mem_addr[9:1];
        if (busy) begin
            we_e = issue && has_wr;
            we_o = issue && has_wr;
            wd   = wr_data;
        end else begin
            we_e = hw_ram && !mem_addr[0];
            we_o = hw_ram &&  mem_addr[0];
            wd   = h_wdata;
        end
    end

    always_ff @(posedge clk) begin
        if (we_e) ram_e[ram_row] <= wd;
        ram_qe <= ram_e[ram_row];       // read-first, free running
        if (we_o) ram_o[ram_row] <= wd;
        ram_qo <= ram_o[ram_row];
        rom_q  <= rom[mem_addr];
    end

    // ---------------- compare (two words per clock) ----------------
    logic        fault_e, fault_o, mis_e, mis_o, mismatch;
    logic [9:0]  addr_e, addr_o, addr_first;
    logic [31:0] val_e, val_o, err_add;
    logic [15:0] passes_next;
    always_comb begin
        addr_e  = {cmp_row, 1'b0};
        addr_o  = {cmp_row, 1'b1};
        fault_e = cmp_valid && inject && !fault_done && (addr_e == 10'(FAULT_ADDR));
        fault_o = cmp_valid && inject && !fault_done && (addr_o == 10'(FAULT_ADDR));
        // the fault is only in the compare; the stored RAM word is not changed
        val_e   = ram_qe ^ {31'd0, fault_e};
        val_o   = ram_qo ^ {31'd0, fault_o};
        mis_e   = cmp_valid && (val_e != cmp_exp);
        mis_o   = cmp_valid && (val_o != cmp_exp);
        mismatch = mis_e || mis_o;
        err_add  = (mis_e && mis_o) ? 32'd2 : 32'd1;
        // first wrong word in address order of the element
        if (cmp_up) addr_first = mis_e ? addr_e : addr_o;
        else        addr_first = mis_o ? addr_o : addr_e;
        passes_next = passes_done + 16'd1;
    end

    // ---------------- sequential ----------------
    always_ff @(posedge clk) begin
        if (rst) begin
            scratch     <= 32'd0;
            mem_addr    <= 10'd0;
            autoinc     <= 1'b0;
            inject      <= 1'b0;
            passes_reg  <= 16'd1;
            total       <= 16'd1;
            busy        <= 1'b0;
            done        <= 1'b0;
            passes_done <= 16'd0;
            errs        <= 32'd0;
            first_err   <= 32'hFFFFFFFF;
            bg          <= 1'b0;
            elem        <= 3'd0;
            eng_row     <= 9'd0;
            last_sent   <= 1'b0;
            fault_done  <= 1'b0;
            cmp_valid   <= 1'b0;
            cmp_last    <= 1'b0;
        end else begin
            // host register writes
            if (inc) mem_addr <= mem_addr + 10'd1;
            if (h_we) begin
                case (h_addr)
                    12'h008: scratch    <= h_wdata;
                    12'h010: mem_addr   <= h_wdata[9:0];
                    12'h01C: autoinc    <= h_wdata[0];
                    12'h020: inject     <= h_wdata[1];
                    12'h024: passes_reg <= h_wdata[15:0];
                    default: ;
                endcase
            end

            // engine: one row (two words) per clock
            cmp_valid <= issue && has_rd;
            cmp_last  <= issue && is_last;
            if (issue) begin
                cmp_exp <= rd_exp;
                cmp_row <= eng_row;
                cmp_up  <= is_up;
                if (!last_in_elem) begin
                    eng_row <= is_up ? (eng_row + 9'd1) : (eng_row - 9'd1);
                end else if (elem == 3'd5) begin
                    if (bg) begin
                        last_sent <= 1'b1;
                    end else begin
                        bg      <= 1'b1;
                        elem    <= 3'd0;
                        eng_row <= 9'd0;
                    end
                end else begin
                    elem    <= elem + 3'd1;
                    eng_row <= (elem >= 3'd2) ? LASTROW : 9'd0;
                end
            end

            // compare result (one clock after the read was issued)
            if (mismatch) begin
                errs <= errs + err_add;
                if (first_err == 32'hFFFFFFFF) first_err <= {22'd0, addr_first};
            end
            if (fault_e || fault_o) fault_done <= 1'b1;

            // end of pass: the last compare has been taken this clock
            if (cmp_last) begin
                passes_done <= passes_next;
                bg          <= 1'b0;
                elem        <= 3'd0;
                eng_row     <= 9'd0;
                last_sent   <= 1'b0;
                fault_done  <= 1'b0;
                if (passes_next >= total) begin
                    busy <= 1'b0;
                    done <= 1'b1;
                end
            end

            // START: clear results and begin (ignored while BUSY)
            if (start) begin
                errs        <= 32'd0;
                passes_done <= 16'd0;
                done        <= 1'b0;
                first_err   <= 32'hFFFFFFFF;
                busy        <= 1'b1;
                total       <= (passes_reg == 16'd0) ? 16'd1 : passes_reg;
                bg          <= 1'b0;
                elem        <= 3'd0;
                eng_row     <= 9'd0;
                last_sent   <= 1'b0;
                fault_done  <= 1'b0;
            end
        end
    end

    // ---------------- read path: h_rdata shows the register 1 clock after h_re, then holds ----------------
    logic        rd_pend = 1'b0;
    logic [11:0] rd_addr = 12'd0;
    logic        rd_busy = 1'b0;
    logic        rd_odd  = 1'b0;
    always_ff @(posedge clk) begin
        if (rst) begin
            rd_pend <= 1'b0;
            h_rdata <= 32'd0;
        end else begin
            rd_pend <= h_re;
            if (h_re) begin
                rd_addr <= h_addr;
                rd_busy <= busy;
                rd_odd  <= mem_addr[0];
            end
            if (rd_pend) begin
                case (rd_addr)
                    12'h000: h_rdata <= DESIGN_ID;
                    12'h004: h_rdata <= usr_data;
                    12'h008: h_rdata <= scratch;
                    12'h010: h_rdata <= {22'd0, mem_addr};
                    12'h014: h_rdata <= rom_q;
                    12'h018: h_rdata <= rd_busy ? 32'd0 : (rd_odd ? ram_qo : ram_qe);
                    12'h01C: h_rdata <= {31'd0, autoinc};
                    12'h020: h_rdata <= {30'd0, inject, 1'b0};
                    12'h024: h_rdata <= {16'd0, passes_reg};
                    12'h028: h_rdata <= {passes_done, 14'd0, done, busy};
                    12'h02C: h_rdata <= errs;
                    12'h030: h_rdata <= first_err;
                    default: h_rdata <= {31'd0, usr_sink};
                endcase
            end
        end
    end

    assign led = {done, busy};
endmodule
