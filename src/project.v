// SPDX-License-Identifier: Apache-2.0
`default_nettype none
module tt_um_yash_pinweave (
    input wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input wire ena, clk, rst_n
);
    // 128 x 24 writable instruction store. Never read an unloaded word.
    reg [23:0] mem [0:127];
    reg [23:0] ir, load_shift;
    reg [7:0] pc, length;
    reg [2:0] nibble;
    reg [7:0] regs [0:7];
    reg [7:0] pins, direction, result;
    reg [15:0] delay_left;
    reg [7:0] host_meta, host_sync, pad_meta, pad_sync;
    reg prev_strobe, loading, running, done, fault;
    localparam FETCH=2'd0, EXEC=2'd1, DELAY=2'd2;
    reg [1:0] state;
    wire mode = host_sync[5];
    wire strobe = host_sync[4] & ~prev_strobe;
    wire [4:0] op = ir[23:19];
    wire [2:0] a = ir[18:16];
    wire [7:0] mask = ir[15:8];
    wire [7:0] imm = ir[7:0];
    wire [15:0] arg = ir[15:0];
    wire [7:0] status = {4'b0,fault,done,loading,running};
    assign uo_out = host_sync[7] ? length : (host_sync[6] ? status : result);
    assign uio_out = pins;
    assign uio_oe = (rst_n && ena && !loading && !mode) ? direction : 8'b0;

    // Host holds nibble stable across synchronized rising strobe.
    // Memory is intentionally not reset: length is cleared on every load.
    always @(posedge clk) begin
        if (rst_n && ena) begin
            if (loading && mode && strobe && nibble == 3'd5 && length < 8'd128 && !fault)
                mem[length[6:0]] <= {host_sync[3:0],load_shift[23:4]};
            if (!loading && !mode && running && state == FETCH && pc < length)
                ir <= mem[pc[6:0]];
        end
    end

    integer i;
    always @(posedge clk) begin
        if (!rst_n || !ena) begin
            host_meta <= 0; host_sync <= 0;
            pad_meta <= 0; pad_sync <= 0; prev_strobe <= 0;
            loading <= 0; running <= 0; done <= 0; fault <= 0;
            length <= 0; nibble <= 0; load_shift <= 0;
            pc <= 0; state <= FETCH; delay_left <= 0;
            pins <= 0; direction <= 0; result <= 0;
            for (i=0;i<8;i=i+1) regs[i] <= 0;
        end else begin
            host_meta <= ui_in; host_sync <= host_meta;
            pad_meta <= uio_in; pad_sync <= pad_meta;
            prev_strobe <= host_sync[4];
            if (mode) begin
                if (!loading) begin
                    loading <= 1; running <= 0; done <= 0; fault <= 0;
                    length <= 0; nibble <= 0; load_shift <= 0;
                    pc <= 0; state <= FETCH; delay_left <= 0;
                    pins <= 0; direction <= 0; result <= 0;
                    for (i=0;i<8;i=i+1) regs[i] <= 0;
                end else if (strobe && !fault) begin
                    load_shift <= {host_sync[3:0],load_shift[23:4]};
                    if (nibble == 3'd5) begin
                        nibble <= 0;
                        if (length < 8'd128) length <= length + 1'b1;
                        else fault <= 1;
                    end else nibble <= nibble + 1'b1;
                end
            end else if (loading) begin
                loading <= 0;
                if (fault || nibble != 0 || length == 0) begin
                    fault <= 1; done <= 1; running <= 0; direction <= 0;
                end else begin
                    running <= 1; pc <= 0; state <= FETCH;
                end
            end else if (running) begin
                case (state)
                FETCH: begin
                    if (pc < length) state <= EXEC;
                    else begin fault <= 1; done <= 1; running <= 0; direction <= 0; end
                end
                EXEC: begin
                    // Unless overwritten, retire and fetch next instruction.
                    pc <= pc + 1'b1;
                    state <= FETCH;
                    case (op)
                    5'd0: begin running <= 0; done <= 1; end // HALT holds outputs
                    5'd1: ; // NOP
                    5'd2: pins <= (pins & ~mask) | (imm & mask); // DRIVE
                    5'd3: direction <= (direction & ~mask) | (imm & mask); // DIR
                    5'd4: begin // OD: atomic low or high-Z, no driven high
                        pins <= pins & ~mask;
                        direction <= (direction & ~mask) | (~imm & mask);
                    end
                    5'd5: if (arg != 0) begin delay_left <= arg; state <= DELAY; end
                    5'd6: regs[a] <= imm; // MOVI
                    5'd7: regs[a] <= pad_sync; // IN
                    5'd8: result <= regs[a]; // EMIT
                    5'd9: regs[a] <= regs[a] & imm;
                    5'd10: regs[a] <= regs[a] | imm;
                    5'd11: regs[a] <= regs[a] ^ imm;
                    5'd12: regs[a] <= regs[a] << imm[2:0];
                    5'd13: regs[a] <= regs[a] >> imm[2:0];
                    5'd14: regs[a] <= regs[a] + imm;
                    5'd15: regs[a] <= regs[a] | regs[imm[2:0]];
                    5'd16: pc <= imm; // JMP
                    5'd17: if (regs[a] != 0) pc <= imm; // JNZ
                    5'd18: if (regs[a] == 0) pc <= imm; // JZ
                    5'd19: if ((pad_sync & mask) != (imm & mask)) begin
                        pc <= pc; state <= EXEC; // WAITPIN polls every cycle
                    end
                    5'd20: pins <= (pins & ~mask) | (regs[a] & mask); // WRITE
                    5'd21: regs[a] <= host_sync; // HOST: read synchronized dedicated inputs
                    5'd22: regs[a] <= regs[a] & regs[imm[2:0]];
                    5'd23: regs[a] <= regs[a] ^ regs[imm[2:0]];
                    default: begin fault <= 1; done <= 1; running <= 0; direction <= 0; end
                    endcase
                end
                DELAY: begin
                    if (delay_left == 16'd1) begin delay_left <= 0; state <= FETCH; end
                    else delay_left <= delay_left - 1'b1;
                end
                default: begin fault <= 1; done <= 1; running <= 0; direction <= 0; end
                endcase
            end
        end
    end
endmodule
`default_nettype wire
