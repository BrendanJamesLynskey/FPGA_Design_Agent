// I2C address scanner core: probes 0x08..0x77, START, {addr,0}, ACK read, STOP.
// Mirrors model.py: 42 elements per probe, each QUARTER clocks; element order
// START(3) + 9 bits x 4 + STOP(3). Open drain: only "drive low" flags leave the core.
module i2c_scan_core #(
    parameter int QUARTER = 250
) (
    input  logic         clk,
    input  logic         rst,      // synchronous, active high
    input  logic         start,    // one-cycle pulse; ignored while busy
    input  logic         scl_in,   // synchronised SCL pin level
    input  logic         sda_in,   // synchronised SDA pin level
    output logic         scl_low,  // 1 = drive SCL low, 0 = release
    output logic         sda_low,  // 1 = drive SDA low, 0 = release
    output logic         busy,
    output logic         done,
    output logic [7:0]   count,
    output logic [7:0]   lowest,
    output logic [127:0] map
);
    localparam logic [15:0] LAST_CNT = 16'(QUARTER - 1);
    localparam logic [5:0]  LAST_POS = 6'd41;
    localparam logic [5:0]  SAMP_POS = 6'd37;  // ACK clock, SCL high

    logic [5:0]  pos;
    logic [6:0]  addr;
    logic [15:0] cnt;

    // {scl released, sda released} for element p of the probe with address byte a
    function automatic logic [1:0] drv(input logic [5:0] p, input logic [7:0] a);
        logic [5:0] q;
        logic [3:0] k;
        logic [1:0] ph;
        logic       b;
        q  = p - 6'd3;
        k  = q[5:2];
        ph = q[1:0];
        b  = (k == 4'd8) ? 1'b1 : a[~k[2:0]];
        if (p == 6'd0)       drv = 2'b11;
        else if (p == 6'd1)  drv = 2'b10;
        else if (p == 6'd2)  drv = 2'b00;
        else if (p < 6'd39)  drv = {(ph == 2'd1) || (ph == 2'd2), b};
        else if (p == 6'd39) drv = 2'b00;
        else if (p == 6'd40) drv = 2'b10;
        else                 drv = 2'b11;
    endfunction

    logic scl_rel, sda_rel;
    logic stall, adv;
    logic [5:0] npos;
    logic [1:0] nd;

    assign scl_low = ~scl_rel;
    assign sda_low = ~sda_rel;
    // Clock stretching: an element does not end while SCL is released but still
    // reads low (unbounded wait). Checked at the element's last clock, so the
    // input synchroniser latency does not lengthen an unstretched element.
    assign stall = scl_rel && !scl_in;
    assign adv   = (cnt == LAST_CNT) && !stall;
    assign npos  = pos + 6'd1;
    assign nd    = drv(npos, {addr, 1'b0});

    always_ff @(posedge clk) begin
        if (rst) begin
            busy    <= 1'b0;
            done    <= 1'b0;
            count   <= 8'd0;
            lowest  <= 8'hFF;
            map     <= 128'd0;
            pos     <= 6'd0;
            addr    <= 7'h08;
            cnt     <= 16'd0;
            scl_rel <= 1'b1;
            sda_rel <= 1'b1;
        end else if (!busy) begin
            if (start) begin
                busy    <= 1'b1;
                done    <= 1'b0;
                count   <= 8'd0;
                lowest  <= 8'hFF;
                map     <= 128'd0;
                pos     <= 6'd0;
                addr    <= 7'h08;
                cnt     <= 16'd0;
                scl_rel <= 1'b1;
                sda_rel <= 1'b1;
            end
        end else if (cnt != LAST_CNT) begin
            cnt <= cnt + 16'd1;
        end else if (adv) begin
            cnt <= 16'd0;
            if (pos == SAMP_POS && !sda_in) begin
                map[addr] <= 1'b1;
                count     <= count + 8'd1;
                if ({1'b0, addr} < lowest) lowest <= {1'b0, addr};
            end
            if (pos == LAST_POS) begin
                pos     <= 6'd0;
                scl_rel <= 1'b1;
                sda_rel <= 1'b1;
                if (addr == 7'h77) begin
                    busy <= 1'b0;
                    done <= 1'b1;
                end else begin
                    addr <= addr + 7'd1;
                end
            end else begin
                pos     <= npos;
                scl_rel <= nd[1];
                sda_rel <= nd[0];
            end
        end
    end
endmodule
