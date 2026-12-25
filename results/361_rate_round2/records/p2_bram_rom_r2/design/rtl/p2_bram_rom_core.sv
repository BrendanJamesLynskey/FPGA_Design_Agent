// Register core: ROM, RAM, host register map and the March C- engine. Single clock domain clk, synchronous active-high rst.
// Readings chosen where the spec is open:
//  * MARCH_PASSES is latched at START (pass count = max(1, value)); a later write while BUSY does not change the run.
//  * INJECT_FAULT flips bit 0 of the compare input on the first read of FAULT_ADDR in each pass (stored data untouched).
//  * Host RAM_DATA accesses while BUSY are ignored and do not advance MEM_ADDR.
//  * A pass is March C- for background 0, then for background 1, then a sweep writing 0 so the RAM ends all zeros.
// Engine timing: one RAM operation per clock; a read-and-write element does the read and the write in the same clock
// (block RAM read-first), the read data is compared one clock later from the pipeline registers p_*.

// ROM file: synthesis runs from the repo root (build.yaml paths), the cocotb bench from the design's tests/ directory.
`ifdef SYNTHESIS
`define P2_ROM_FILE "runs/20261224-142334-8ef4/p2_bram_rom_r2/data/rom_init.hex"
`else
`define P2_ROM_FILE "../data/rom_init.hex"
`endif

module p2_bram_rom_core #(
    parameter logic [31:0] DESIGN_ID     = 32'h20920001,
    parameter logic [31:0] RAM_INIT_BASE = 32'hC0DE0000,
    parameter logic [9:0]  FAULT_ADDR    = 10'd5,
    parameter string       ROM_FILE      = `P2_ROM_FILE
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
    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008, A_MEMADDR = 12'h010,
                            A_ROM = 12'h014, A_RAM = 12'h018, A_MEMCTRL = 12'h01C, A_MCTRL = 12'h020,
                            A_PASSES = 12'h024, A_MSTAT = 12'h028, A_ERRS = 12'h02C, A_FIRST = 12'h030;

    // ---------------- BUILD word ----------------
    logic [31:0] usr_data;
`ifdef SYNTHESIS
    USR_ACCESSE2 u_usr (.CFGCLK(), .DATA(usr_data), .DATAVALID());
`else
    assign usr_data = 32'h0;   // the primitive is only meaningful on hardware
`endif

    // ---------------- memories ----------------
    (* ram_style = "block" *) logic [31:0] rom [0:1023];
    (* ram_style = "block" *) logic [31:0] ram [0:1023];
    initial $readmemh(ROM_FILE, rom);
    initial begin
        for (int i = 0; i < 1024; i++) ram[i] = RAM_INIT_BASE + 32'(i);
    end

    logic [31:0] rom_q, ram_q;
    logic [9:0]  mem_addr;
    logic        busy, done;
    logic [9:0]  maddr;
    logic [3:0]  s_idx;
    logic        ram_we;
    logic [31:0] ram_wd;
    logic [9:0]  ram_a;

    always_ff @(posedge clk) rom_q <= rom[mem_addr];

    always_ff @(posedge clk) begin
        if (ram_we) ram[ram_a] <= ram_wd;
        ram_q <= ram[ram_a];
    end

    // ---------------- March element table ----------------
    // Element s: 0..5 background 0, 6..11 background 1 (same shape, data inverted), 12 final clearing sweep.
    //  k=0 up w(b)   1 up r(b) w(~b)   2 up r(~b) w(b)   3 down r(b) w(~b)   4 down r(~b) w(b)   5 down r(b)
    function automatic logic e_bg(input logic [3:0] s);
        return (s >= 4'd6) && (s < 4'd12);
    endfunction
    function automatic logic [3:0] e_k(input logic [3:0] s);
        return e_bg(s) ? (s - 4'd6) : s;
    endfunction
    function automatic logic e_rd(input logic [3:0] s);          // element reads
        logic [3:0] k;
        k = e_k(s);
        return (k >= 4'd1) && (k <= 4'd5);
    endfunction
    function automatic logic e_wr(input logic [3:0] s);          // element writes
        return e_k(s) != 4'd5;
    endfunction
    function automatic logic e_down(input logic [3:0] s);        // address order
        logic [3:0] k;
        k = e_k(s);
        return (k >= 4'd3) && (k <= 4'd5);
    endfunction
    function automatic logic e_rbit(input logic [3:0] s);        // expected read value (all bits)
        logic       b;
        logic [3:0] k;
        b = e_bg(s);
        k = e_k(s);
        return (k == 4'd2 || k == 4'd4) ? ~b : b;
    endfunction
    function automatic logic e_wbit(input logic [3:0] s);        // written value (all bits)
        logic       b;
        logic [3:0] k;
        b = e_bg(s);
        k = e_k(s);
        if (k == 4'd0 || k == 4'd2 || k == 4'd4) return b;
        else if (k == 4'd1 || k == 4'd3) return ~b;
        else return 1'b0;                                         // 5: unused, 12: clearing sweep
    endfunction

    logic       c_rd, c_wr, c_down, c_rbit, c_wbit;
    logic       nx_down;
    logic [3:0] s_nx;
    assign c_rd    = e_rd(s_idx);
    assign c_wr    = e_wr(s_idx);
    assign c_down  = e_down(s_idx);
    assign c_rbit  = e_rbit(s_idx);
    assign c_wbit  = e_wbit(s_idx);
    assign s_nx    = s_idx + 4'd1;
    assign nx_down = e_down(s_nx);

    typedef enum logic [0:0] {M_IDLE, M_RUN} mstate_t;
    mstate_t m_state;

    // ---------------- host register state ----------------
    logic [31:0] scratch;
    logic        autoinc, inject;
    logic [15:0] passes_reg, passes_done, pass_target;
    logic [31:0] errs, first_err;
    logic        fault_pending;
    logic        p_rd, p_rbit;      // read issued in the previous clock, expected bit
    logic [9:0]  p_addr;            // its address

    logic ram_hit_w, ram_hit_r, start_req;
    assign ram_hit_w = h_we && (h_addr == A_RAM) && !busy;
    assign ram_hit_r = h_re && (h_addr == A_RAM) && !busy;
    assign start_req = h_we && (h_addr == A_MCTRL) && h_wdata[0] && !busy;

    // RAM port: the march owns it while BUSY
    always_comb begin
        if (busy) begin
            ram_a  = maddr;
            ram_wd = {32{c_wbit}};
            ram_we = (m_state == M_RUN) && c_wr;
        end else begin
            ram_a  = mem_addr;
            ram_wd = h_wdata;
            ram_we = ram_hit_w;
        end
    end

    // ---------------- host registers and read path ----------------
    logic pend_rom, pend_ram;
    always_ff @(posedge clk) begin
        if (rst) begin
            scratch    <= 32'h0;
            mem_addr   <= 10'h0;
            autoinc    <= 1'b0;
            inject     <= 1'b0;
            passes_reg <= 16'd1;
            h_rdata    <= 32'h0;
            pend_rom   <= 1'b0;
            pend_ram   <= 1'b0;
        end else begin
            pend_rom <= 1'b0;
            pend_ram <= 1'b0;
            if (h_we) begin
                case (h_addr)
                    A_SCRATCH: scratch    <= h_wdata;
                    A_MEMCTRL: autoinc    <= h_wdata[0];
                    A_MCTRL:   inject     <= h_wdata[1];
                    A_PASSES:  passes_reg <= h_wdata[15:0];
                    default: ;
                endcase
            end
            // MEM_ADDR: host write, else auto-increment after a ROM read or an accepted RAM access
            if (h_we && h_addr == A_MEMADDR) mem_addr <= h_wdata[9:0];
            else if (autoinc && ((h_re && h_addr == A_ROM) || ram_hit_r || ram_hit_w)) mem_addr <= mem_addr + 10'd1;

            // block RAM data arrives one clock after the request
            if (pend_rom) h_rdata <= rom_q;
            if (pend_ram) h_rdata <= ram_q;
            if (h_re) begin
                case (h_addr)
                    A_ID:      h_rdata <= DESIGN_ID;
                    A_BUILD:   h_rdata <= usr_data;
                    A_SCRATCH: h_rdata <= scratch;
                    A_MEMADDR: h_rdata <= {22'h0, mem_addr};
                    A_ROM:     pend_rom <= 1'b1;
                    A_RAM:     if (busy) h_rdata <= 32'h0; else pend_ram <= 1'b1;
                    A_MEMCTRL: h_rdata <= {31'h0, autoinc};
                    A_MCTRL:   h_rdata <= {30'h0, inject, 1'b0};
                    A_PASSES:  h_rdata <= {16'h0, passes_reg};
                    A_MSTAT:   h_rdata <= {passes_done, 14'h0, done, busy};
                    A_ERRS:    h_rdata <= errs;
                    A_FIRST:   h_rdata <= first_err;
                    default:   h_rdata <= 32'h0;
                endcase
            end
        end
    end

    // ---------------- march engine ----------------
    logic        fault_hit, last_addr, mismatch;
    logic [31:0] got;
    logic [15:0] passes_next;
    assign fault_hit   = p_rd && inject && fault_pending && (p_addr == FAULT_ADDR);
    assign got         = ram_q ^ {31'h0, fault_hit};
    assign mismatch    = p_rd && (got != {32{p_rbit}});
    assign last_addr   = c_down ? (maddr == 10'd0) : (maddr == 10'd1023);
    assign passes_next = passes_done + 16'd1;

    always_ff @(posedge clk) begin
        if (rst) begin
            busy          <= 1'b0;
            done          <= 1'b0;
            m_state       <= M_IDLE;
            s_idx         <= 4'd0;
            maddr         <= 10'd0;
            passes_done   <= 16'd0;
            pass_target   <= 16'd1;
            errs          <= 32'h0;
            first_err     <= 32'hFFFF_FFFF;
            fault_pending <= 1'b0;
            p_rd          <= 1'b0;
            p_rbit        <= 1'b0;
            p_addr        <= 10'd0;
        end else if (start_req) begin
            busy          <= 1'b1;
            done          <= 1'b0;
            m_state       <= M_RUN;          // element 0 is a write-only sweep
            s_idx         <= 4'd0;
            maddr         <= 10'd0;
            passes_done   <= 16'd0;
            pass_target   <= (passes_reg == 16'd0) ? 16'd1 : passes_reg;
            errs          <= 32'h0;
            first_err     <= 32'hFFFF_FFFF;
            fault_pending <= 1'b1;
            p_rd          <= 1'b0;
        end else if (busy) begin
            // compare of the read issued in the previous clock
            if (fault_hit) fault_pending <= 1'b0;
            if (mismatch) begin
                errs <= errs + 32'd1;
                if (first_err == 32'hFFFF_FFFF) first_err <= {22'h0, p_addr};
            end
            // issue the next operation
            p_rd   <= c_rd;
            p_rbit <= c_rbit;
            p_addr <= maddr;
            if (!last_addr) begin
                maddr <= c_down ? (maddr - 10'd1) : (maddr + 10'd1);
            end else if (s_idx != 4'd12) begin
                s_idx <= s_nx;
                maddr <= nx_down ? 10'd1023 : 10'd0;
            end else begin
                // last operation of the pass is a write, so no read is pending
                p_rd        <= 1'b0;
                passes_done <= passes_next;
                if (passes_next == pass_target) begin
                    busy    <= 1'b0;
                    done    <= 1'b1;
                    m_state <= M_IDLE;
                end else begin
                    s_idx         <= 4'd0;
                    maddr         <= 10'd0;
                    fault_pending <= 1'b1;
                end
            end
        end
    end

    assign led = {done, busy};
endmodule
