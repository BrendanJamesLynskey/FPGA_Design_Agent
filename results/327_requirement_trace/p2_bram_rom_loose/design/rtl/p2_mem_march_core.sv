// Register core: common map, ROM, RAM, March C- engine, LEDs. One clock domain (clk).
// Readings chosen (spec allows two):
//  - a host RAM_DATA access blocked while BUSY does NOT post-increment MEM_ADDR (matches model.py);
//  - START written while BUSY is ignored (INJECT_FAULT bit is still stored);
//  - the RAM must hold zeros after the run, but background 1 ends all-ones and the pass must take 20480
//    clocks: in the final any(r1) element of the LAST pass the engine writes 0 to the word it reads
//    (read-first RAM port: the read returns the old word, the write lands in the same clock).
module p2_mem_march_core #(
    parameter int ADDR_WIDTH = 10,
    parameter logic [31:0] DESIGN_ID = 32'h20920001,
    parameter logic [31:0] RAM_INIT_BASE = 32'hC0DE0000,
    parameter string ROM_INIT_FILE = "data/rom_init.hex",
    parameter int FAULT_ADDR = 5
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
    localparam int DEPTH = 1 << ADDR_WIDTH;
    typedef logic [ADDR_WIDTH-1:0] addr_t;
    localparam addr_t LAST = '1;
    localparam addr_t FAULT_A = addr_t'(FAULT_ADDR);

    localparam logic [11:0] A_ID = 12'h000, A_BUILD = 12'h004, A_SCRATCH = 12'h008,
                            A_MEMADDR = 12'h010, A_ROM = 12'h014, A_RAM = 12'h018,
                            A_MEMCTRL = 12'h01C, A_MCTRL = 12'h020, A_MPASS = 12'h024,
                            A_MSTAT = 12'h028, A_MERRS = 12'h02C, A_MFIRST = 12'h030;

    // S_DRAIN: one clock after the last read so the compare stage lands before BUSY falls
    typedef enum logic [1:0] {S_IDLE = 2'd0, S_RUN = 2'd1, S_DRAIN = 2'd2} state_t;

    // ---------------- registers ----------------
    logic [31:0] scratch = 32'd0;
    addr_t       mem_addr = '0;
    logic        autoinc = 1'b0;
    logic        inject = 1'b0;
    logic [15:0] passes_cfg = 16'd1;
    logic [15:0] total = 16'd1;
    logic [15:0] passes_done = 16'd0;
    logic [31:0] errs = 32'd0;
    logic [31:0] first_err = 32'hFFFFFFFF;
    logic        busy = 1'b0;
    logic        done = 1'b0;

    state_t      st = S_IDLE;
    logic        bg = 1'b0;
    logic [2:0]  el = 3'd0;
    logic        k = 1'b0;
    addr_t       cnt = '0;
    logic        fault_used = 1'b0;

    logic        chk_v = 1'b0;
    addr_t       chk_a = '0;
    logic [31:0] chk_exp = 32'd0;

    logic        rd_pend = 1'b0;
    logic [11:0] rd_a = 12'd0;
    logic        rd_blk = 1'b0;

    logic [31:0] build_word;
    USR_ACCESSE2 u_usr (.DATA(build_word));

    // ---------------- memories ----------------
    logic [31:0] rom [0:DEPTH-1];
    logic [31:0] rom_q;
    initial $readmemh(ROM_INIT_FILE, rom);
    always_ff @(posedge clk) rom_q <= rom[mem_addr];

    logic [31:0] ram [0:DEPTH-1];
    logic [31:0] ram_q;
    logic        ram_we;
    addr_t       ram_a;
    logic [31:0] ram_d;
    initial begin
        for (int i = 0; i < DEPTH; i++) ram[i] = RAM_INIT_BASE + 32'(i);
    end
    always_ff @(posedge clk) begin
        if (ram_we) ram[ram_a] <= ram_d;
        ram_q <= ram[ram_a];
    end

    // ---------------- host decode ----------------
    logic hw_ram, hr_ram, hr_rom, inc;
    assign hw_ram = h_we && (h_addr == A_RAM) && !busy;
    assign hr_ram = h_re && (h_addr == A_RAM) && !busy;
    assign hr_rom = h_re && (h_addr == A_ROM);
    assign inc    = autoinc && (hw_ram || hr_ram || hr_rom);

    // ---------------- engine combinational ----------------
    logic        eng_we, eng_rd, last_pass;
    logic [31:0] eng_d, eng_exp, z, o;
    assign z = bg ? 32'hFFFFFFFF : 32'h00000000;
    assign o = ~z;
    assign last_pass = bg && ((passes_done + 16'd1) >= total);

    always_comb begin
        eng_we  = 1'b0;
        eng_rd  = 1'b0;
        eng_d   = z;
        eng_exp = z;
        if (st == S_RUN) begin
            case (el)
                3'd0: eng_we = 1'b1;
                3'd1, 3'd3: begin
                    if (!k) begin eng_rd = 1'b1; eng_exp = z; end
                    else begin eng_we = 1'b1; eng_d = o; end
                end
                3'd2, 3'd4: begin
                    if (!k) begin eng_rd = 1'b1; eng_exp = o; end
                    else begin eng_we = 1'b1; eng_d = z; end
                end
                default: begin
                    eng_rd = 1'b1;
                    if (last_pass) begin eng_we = 1'b1; eng_d = 32'd0; end
                end
            endcase
        end
    end

    assign ram_we = busy ? eng_we : hw_ram;
    assign ram_a  = busy ? cnt : mem_addr;
    assign ram_d  = busy ? eng_d : h_wdata;

    // compare stage (RAM read latency 1)
    logic        fault_hit;
    logic [31:0] chk_val;
    assign fault_hit = inject && (chk_a == FAULT_A) && !fault_used;
    assign chk_val   = ram_q ^ {31'd0, fault_hit};

    logic pass_end;
    assign pass_end = (st == S_RUN) && (el == 3'd5) && (cnt == LAST);

    // ---------------- sequential ----------------
    always_ff @(posedge clk) begin
        // host read pipeline: capture at h_re (E0), data into h_rdata at E1
        rd_pend <= h_re;
        if (h_re) begin rd_a <= h_addr; rd_blk <= busy; end
        if (rd_pend) begin
            case (rd_a)
                A_ID:      h_rdata <= DESIGN_ID;
                A_BUILD:   h_rdata <= build_word;
                A_SCRATCH: h_rdata <= scratch;
                A_MEMADDR: h_rdata <= 32'(mem_addr);
                A_ROM:     h_rdata <= rom_q;
                A_RAM:     h_rdata <= rd_blk ? 32'd0 : ram_q;
                A_MEMCTRL: h_rdata <= {31'd0, autoinc};
                A_MCTRL:   h_rdata <= {30'd0, inject, 1'b0};
                A_MPASS:   h_rdata <= {16'd0, passes_cfg};
                A_MSTAT:   h_rdata <= {passes_done, 14'd0, done, busy};
                A_MERRS:   h_rdata <= errs;
                A_MFIRST:  h_rdata <= first_err;
                default:   h_rdata <= 32'd0;
            endcase
        end

        // host writes
        if (h_we) begin
            case (h_addr)
                A_SCRATCH: scratch <= h_wdata;
                A_MEMCTRL: autoinc <= h_wdata[0];
                A_MPASS:   passes_cfg <= h_wdata[15:0];
                A_MCTRL:   inject <= h_wdata[1];
                default: ;
            endcase
        end
        if (h_we && h_addr == A_MEMADDR) mem_addr <= h_wdata[ADDR_WIDTH-1:0];
        else if (inc) mem_addr <= mem_addr + 1'b1;

        // March engine
        chk_v   <= (st == S_RUN) && eng_rd;
        chk_a   <= cnt;
        chk_exp <= eng_exp;
        if (chk_v) begin
            if (fault_hit) fault_used <= 1'b1;
            if (chk_val != chk_exp) begin
                errs <= errs + 32'd1;
                if (first_err == 32'hFFFFFFFF) first_err <= 32'(chk_a);
            end
        end

        case (st)
            S_RUN: begin
                case (el)
                    3'd0: begin
                        if (cnt == LAST) begin el <= 3'd1; cnt <= '0; k <= 1'b0; end
                        else cnt <= cnt + 1'b1;
                    end
                    3'd1, 3'd2: begin
                        k <= ~k;
                        if (k) begin
                            if (cnt == LAST) begin
                                el <= el + 3'd1;
                                cnt <= (el == 3'd2) ? LAST : '0;
                            end else cnt <= cnt + 1'b1;
                        end
                    end
                    3'd3, 3'd4: begin
                        k <= ~k;
                        if (k) begin
                            if (cnt == '0) begin
                                el <= el + 3'd1;
                                cnt <= (el == 3'd4) ? '0 : LAST;
                            end else cnt <= cnt - 1'b1;
                        end
                    end
                    default: begin
                        if (cnt == LAST) begin
                            el <= 3'd0; cnt <= '0; k <= 1'b0;
                        end else cnt <= cnt + 1'b1;
                    end
                endcase
                if (pass_end) begin
                    bg <= ~bg;
                    if (bg) begin
                        fault_used <= 1'b0;   // the fault is once per pass (both backgrounds)
                        passes_done <= passes_done + 16'd1;
                        if (last_pass) st <= S_DRAIN;
                    end
                end
            end
            S_DRAIN: begin
                st <= S_IDLE; busy <= 1'b0; done <= 1'b1;
            end
            default: ;
        endcase

        // START (self-clearing: no register holds it)
        if (h_we && h_addr == A_MCTRL && h_wdata[0] && !busy) begin
            errs <= 32'd0;
            passes_done <= 16'd0;
            done <= 1'b0;
            first_err <= 32'hFFFFFFFF;
            busy <= 1'b1;
            st <= S_RUN;
            bg <= 1'b0; el <= 3'd0; k <= 1'b0; cnt <= '0;
            fault_used <= 1'b0;
            total <= (passes_cfg == 16'd0) ? 16'd1 : passes_cfg;
        end

        if (rst) begin
            scratch <= 32'd0; mem_addr <= '0; autoinc <= 1'b0; inject <= 1'b0;
            passes_cfg <= 16'd1; total <= 16'd1; passes_done <= 16'd0; errs <= 32'd0;
            first_err <= 32'hFFFFFFFF; busy <= 1'b0; done <= 1'b0; st <= S_IDLE;
            bg <= 1'b0; el <= 3'd0; k <= 1'b0; cnt <= '0; fault_used <= 1'b0;
            chk_v <= 1'b0; rd_pend <= 1'b0; h_rdata <= 32'd0;
        end
    end

    assign led = {done, busy};
endmodule
