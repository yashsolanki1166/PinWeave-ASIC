# Testing

Install Icarus Verilog, then `pip install -r requirements.txt` and run `make` in this directory. Check results with `python -m cocotb_tools.check_results results.xml`. Open tb.fst with GTKWave or Surfer. Official GDS action supplies the cell models and gate_level_netlist.v for `make GATES=yes`.

Python firmware/model checks: `python ../tools/check_model.py`.

See docs/verification.md for actual executed checks and limitations.
