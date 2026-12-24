"""Portable host loader. Works with callbacks, e.g. MicroPython GPIO.
Provide write_ui(byte), read_uo()->byte and sleep_us(us).
The ASIC clock must already be running. Pin numbering is board-specific.
"""
def load(words,write_ui,read_uo,sleep_us,settle_us=10):
    words=list(words)
    if not 1<=len(words)<=128 or any(not 0<=w<1<<24 for w in words):
        raise ValueError('expected 1..128 24-bit words')
    def write(byte):
        write_ui(byte);sleep_us(settle_us)
    write(0x20)
    for w in words:
        for shift in range(0,24,4):
            n=(w>>shift)&15
            write(0x20|n);write(0x30|n);write(0x20|n)
    write(0xa0)
    count=read_uo()
    if count!=len(words):
        raise RuntimeError('load length mismatch; keep LOAD_MODE high')
    write(0x40) # falling LOAD_MODE starts execution, status selected
    return count

def read_status(write_ui,read_uo,sleep_us,settle_us=10):
    write_ui(0x40);sleep_us(settle_us)
    v=read_uo()
    return dict(running=bool(v&1),loading=bool(v&2),done=bool(v&4),fault=bool(v&8))

def read_result(write_ui,read_uo,sleep_us,settle_us=10):
    write_ui(0);sleep_us(settle_us)
    return read_uo()
