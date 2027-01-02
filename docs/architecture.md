# Architecture and ISA

For the dual-engine loader, readback and instructions 24–30, see [V2 extensions](dual.md). The following describes each engine in isolation and the legacy A-only interface.

## Execution model

The instruction store has 128 writable 24-bit words. Fetch and execute each require one rising clock edge. The 8-bit PC and length counter can represent the sentinel 128 and do not wrap back into valid memory. A fetch outside the loaded range causes a fault, stops the engine and releases all pads. The instruction register need not reset because it is only consumed after a valid fetch. The program array is intentionally not reset: no access is allowed beyond the committed length.

Eight 8-bit registers are initialized on reset and new load. GPIO data (pins), GPIO direction (OE, active high), and readback have their own registers. Each input is synchronized through two flops; timing is measured at the core clock, not at the external cable. Firmware must account for input synchronization and pad/board delay. For bidirectional lines, only firmware controls which pins are driven; do not connect multiple push-pull drivers to the same signal.

The clock target is 50 MHz (20 ns). It is not a measured or timing-closed frequency. No generated clocks or asynchronous memories are required.

## Encoding

All words are 24 bits:

| Bits | Field |
|---|---|
| 23:19 | Opcode, 0–31 |
| 18:16 | Register index, 0–7 |
| 15:8 | GPIO mask / high half of WAIT |
| 7:0 | Immediate or second register / low half of WAIT |

Unspecified fields are zero in assembler output. Arithmetic wraps modulo 256. Shifts take 0–7 positions. Register-register instructions use the low three immediate bits. Branches hold an absolute word address; assembler rejects out-of-program targets.

| Opcode (dec) | Assembly | Effect |
|---:|---|---|
| 0 | HALT | Stop and preserve GPIO state |
| 1 | NOP | No effect |
| 2 | DRIVE mask,value | Replace masked data bits |
| 3 | DIR mask,value | Replace masked enable bits (1=output) |
| 4 | OD mask,value | For masked pins set data=0, OE=NOT value; 1 releases, 0 sinks |
| 5 | WAIT cycles | Delay by exactly 0–65535 extra clocks |
| 6 | MOVI rN,value | Load 8-bit immediate |
| 7 | IN rN | Capture synchronized bidirectional pads |
| 8 | EMIT rN | Copy register to dedicated readback latch |
| 9 | ANDI rN,value | Bitwise AND |
| 10 | ORI rN,value | Bitwise OR |
| 11 | XORI rN,value | Bitwise XOR |
| 12 | SHL rN,count | Logical left shift |
| 13 | SHR rN,count | Logical right shift |
| 14 | ADDI rN,value | Modular addition |
| 15 | OR rN,rM | Register OR |
| 16 | JMP target | Unconditional branch |
| 17 | JNZ rN,target | Branch if nonzero |
| 18 | JZ rN,target | Branch if zero |
| 19 | WAITPIN mask,value | Stall until synchronized masked pins equal masked value |
| 20 | WRITE rN,mask | Copy masked register bits to GPIO data |
| 21 | HOST rN | Read synchronized dedicated input bus |
| 22 | AND rN,rM | Register AND |
| 23 | XOR rN,rM | Register XOR |
| 24–30 | V2 | See dual.md |
| 31 | invalid | Fault, halt and release outputs |

All ordinary instructions retire on every other clock. WAIT N adds N cycles to normal execution, and WAITPIN stays in EXEC until the input condition is met (no timeout). Between adjacent DRIVE instructions there are 2 cycles; if a WAIT N is inserted, there are 4+N. If k ordinary instructions occur between the two transitions along with WAIT N, separation is 4+2k+N. Branches have no additional penalty. At 50 MHz the theoretical minimum consecutive pin-update spacing is 40 ns; actual performance is subject to timing closure and external pad limits.

Example: a repetitive waveform uses just five instructions and the same hardware as all built-in demos:

```asm
DIR 1 1
loop: DRIVE 1 1
WAIT 96
DRIVE 1 0
WAIT 94
JMP loop
```

Here the high time is 100 cycles and the low time is also 100 cycles (includes branch), yielding 250 kHz at 50 MHz. Enter load mode to abort the infinite loop.

## Host protocol

The clock must run during loading. Inputs are ordinary 3.3-V demo-board GPIO; follow the board's pinout and power guidance.

| Signal | Function |
|---|---|
| ui[3:0] | Nibble (four data bits) |
| ui[4] | LOAD_STROBE, rising edge commits nibble |
| ui[5] | LOAD_MODE, high enters load/aborts execution, falling starts |
| ui[6] | STATUS_SELECT when LENGTH_SELECT=0 |
| ui[7] | LENGTH_SELECT, overrides status selector |
| uo[7:0] | Result (selectors 0), status (ui6=1) or loaded word count (ui7=1) |
| uio[7:0] | General-purpose protocol lines |

1. Hold reset low for at least 4 clocks with enable selected; deassert reset.
2. Set LOAD_MODE=1 and strobe=0. Hold for at least four clocks. The engine halts, clears metadata/registers and makes all GPIO inputs.
3. Send each 24-bit word least-significant nibble first (six nibbles). With LOAD_MODE high, keep nibble stable while strobe is low for at least four clocks, then high for at least four clocks, then low again. The control/data bus crosses two synchronizer stages; holding the nibble stable across the strobe prevents incoherent capture. This is a bundled-data interface, not an asynchronous FIFO.
4. If desired set ui7 high while loading and check the committed word count. Maximum 128. An incomplete final word or overflow causes a fault; no partial firmware runs.
5. Lower LOAD_MODE and strobe; allow four clocks for synchronization and fetch. Execution begins at PC 0. To halt a stalled/infinite program enter LOAD_MODE again.
6. Read status with ui6=1 (ui7=0). Bits 0–3 are running, loading, done, fault. A successful HALT gives 0x04; a fault gives 0x0C after leaving load. If both selectors are 0, read the EMIT result. During a load that overflows, loading and fault may both be set while done remains 0 until load finishes.

Reset or deselection invalidates loaded length; reload after selecting the design again. HALT preserves outputs by design; reset, load and faults release all pins. Keep the program in external host storage. See `tools/load_host.py` for a callback-based loader.

## Protocol examples and electrical interface

UART: GPIO0 TX or RX according to assembly. Use logic-level UART, not direct RS-232 voltage. TX sends a start bit, 8 LSB-first data bits, then stop. RX waits for idle high then low, samples eight bit centers, checks a high stop bit and emits the assembled byte only on a valid stop. The illustrative RX does not distinguish bad frames from a zero result except by external observation.

SPI: GPIO0 SCLK, GPIO1 MOSI, GPIO2 MISO input, GPIO3 active-low CS. One byte MSB-first, CPOL/CPHA modes 0–3. Connect common ground. Choose a compatible 3.3-V target. The generator has a minimum feasible half-period due to input sync and sample processing; it rejects too-small timing gaps.

I²C: GPIO0 SDA, GPIO1 SCL. Both require external pull-up resistors to compatible 3.3-V logic; choose values for bus capacitance and speed. OD instructions never drive those selected lines high. Firmware releases each SCL high and waits for observed high, permitting target stretching. Readback 0=ACK and 1=NACK. The example always emits a STOP; it does not include arbitration, repeated START or multi-byte transfers. Hold times are conservative; 100 kHz is a nominal rate target, not measured exact throughput. A stuck-low line requires host abort.

Custom pulse telemetry: GPIO0. An eight-bit LSB-first pulse train with 12-clock low gaps and 12 or 24 clocks high. This deliberately nonstandard format demonstrates reprogrammability beyond conventional interfaces.
