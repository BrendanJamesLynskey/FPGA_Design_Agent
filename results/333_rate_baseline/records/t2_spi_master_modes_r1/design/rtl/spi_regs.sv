// spi_regs.sv: register file in the test-shell window (offsets 0x00..0x04).
module spi_regs (
    input  logic        clk,
    input  logic        rst,          // active high, synchronous
    input  logic [6:0]  win_addr,
    input  logic        win_wr,
    input  logic        win_rd,
    input  logic [31:0] win_wdata,
    output logic [31:0] win_rdata,    // valid one cycle after win_rd
    // to / from the SPI engine
    output logic        start,
    output logic [15:0] start_data,
    output logic [5:0]  ctrl,
    output logic [15:0] div,
    input  logic        busy,
    input  logic        done_set,
    input  logic [15:0] rx_data,
    input  logic        cs_n
);
    logic [15:0] txdata;
    logic        done;

    // upper write-data bits are not used by any register
    logic unused_ok;
    assign unused_ok = &{1'b0, win_wdata[31:16]};

    // A TXDATA write while BUSY is ignored entirely (spec assumption).
    assign start      = win_wr && (win_addr == 7'd2) && !busy;
    assign start_data = win_wdata[15:0];

    always_ff @(posedge clk) begin
        if (rst) begin
            ctrl   <= 6'd0;
            div    <= 16'd50;
            txdata <= 16'd0;
            done   <= 1'b0;
        end else begin
            if (win_wr) begin
                case (win_addr)
                    7'd0: ctrl <= win_wdata[5:0];
                    7'd1: if (win_wdata[15:0] >= 16'd2) div <= win_wdata[15:0];
                    7'd2: if (!busy) txdata <= win_wdata[15:0];
                    default: ;
                endcase
            end
            // DONE set and W1C in the same cycle: DONE stays set (set wins).
            if (done_set)
                done <= 1'b1;
            else if (win_wr && (win_addr == 7'd4) && win_wdata[1])
                done <= 1'b0;
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            win_rdata <= 32'd0;
        end else if (win_rd) begin
            case (win_addr)
                7'd0:    win_rdata <= {26'd0, ctrl};
                7'd1:    win_rdata <= {16'd0, div};
                7'd2:    win_rdata <= {16'd0, txdata};
                7'd3:    win_rdata <= {16'd0, rx_data};
                7'd4:    win_rdata <= {29'd0, ~cs_n, done, busy};
                default: win_rdata <= 32'd0;
            endcase
        end
    end
endmodule
