# V2 development status

See [dual-engine architecture and examples](dual.md). The first V2 RTL run passed seven tests, including queue wraparound, conflict recovery, a UART-to-SPI bridge and concurrent JTAG reset with PWM. Run python tools/check_model.py for 13 model tests, including 50 seeded queue sequences. Run sh formal/check.sh for a bounded 12-step FIFO comparison against a shift queue. The bound covers short traces only. Consult the branch workflow for actual results. OpenAI ChatGPT generated V2 code, tests and documentation.

## Historical V1 notes

# Verification write-up

## Strategy

The project separates an instruction-level Python model, a human-readable assembler, protocol firmware generators, and synthesizable Verilog. The model checks instruction semantics and planned event timing. Cocotb tests exercise a second layer at actual external pins, without depending on internal RTL hierarchy, so the same tests can be executed on the gate netlist with the official Tiny Tapeout action.

### Executed locally

Run `python tools/check_model.py`. The checked regression exercises:

- Assembler encoding, nibble ordering, labels, invalid registers/immediates/addresses.
- 250 seeded randomized ALU programs with expected-value comparison.
- Conditional loop behavior, exact WAIT delay, pin-match polling.
- Exhaustive 256-byte UART TX and 256-byte UART RX firmware simulations.
- 20 SPI combinations (4 modes × 5 payloads), checking decoded MOSI, received bits and spacing between SCLK edges.
- Four I²C bytes with independent decoding of SDA enable on SCL release; ACK and NACK cases.
- Custom pulse-width timing and illegal/fall-through instruction faults.

All nine Python unittest methods passed. See model-results.txt. This is **model-level evidence**, not evidence that Verilog simulation or hardware passed.

### Prepared for CI (not executed locally)

The official template's `test` workflow installs Icarus and cocotb; its `gds` workflow performs the CMOS5L flow, precheck, and functional gate-level simulation. The pin-level tests cover:

- Reset, exact loader capacity, overflow, partial and empty load, invalid opcodes, PC fall-through, abort and randomized arithmetic.
- UART TX sampled at center of each bit and UART RX from an external stimulus, plus custom pulse widths.
- All four SPI modes against a simulated target with a varying MISO byte, verifying edge spacing and MOSI decode.
- I²C external pull-up and ACK/NACK response, including a finite externally stretched SCL interval.

No formal proof, CDC signoff, RTL simulation, synthesis, timing analysis, place-and-route or gate-level simulation was available in the local environment. In particular, the 50 MHz and 8×4 fit are design targets, not achieved measurements. The array uses standard-cell memory inference unless synthesis maps it differently; review actual cell utilization and routing congestion.

## Physical sign-off acceptance criteria

1. RTL and functional gate-level cocotb tests pass.
2. No unmapped cells, inferred latches or unintended clocks in synthesis.
3. Fit inside the 8×4 tile boundary with sufficient routing resources; inspect the final GDS.
4. Review DRC/LVS, timing setup/hold reports and Tiny Tapeout precheck; address violations.
5. Review exact clock speed used for protocol examples against achieved timing.
6. Verify test results and cell/area reports against the exact commit before submitting.

## AI usage

OpenAI ChatGPT assisted with architecture exploration, Verilog and Python implementation, protocol generation, test construction, documentation and local model regression. The generated model and RTL were created together and may share conceptual errors; external independent verification is especially important. The author should review all code, run CI, inspect waveforms and hardening reports, and update this disclosure to accurately reflect any subsequent work.
