#!/usr/bin/env python3
"""Generate ordinary PinWeave assembly; no protocol-specific RTL."""
import argparse
from pathlib import Path

def wait_gap(cycles, intervening=0):
    # Two cycles per instruction, plus WAIT's explicit delay.
    n=cycles-2*(intervening+2)
    if not 0 <= n <= 65535: raise ValueError('requested gap is outside timing range')
    return f'WAIT {n}'

def uart(byte=0xa5, clock=50_000_000, baud=115200):
    bit=round(clock/baud); p=['DRIVE 1 1','DIR 1 1',wait_gap(bit)]
    for b in [0]+[(byte>>i)&1 for i in range(8)]+[1]:
        p += [f'DRIVE 1 {b}',wait_gap(bit)]
    return p+['HALT']

def uart_rx(clock=50_000_000, baud=115200):
    # GPIO0 input; wait for idle and then falling start; sample centers.
    bit=round(clock/baud)
    p=['DIR 1 0','MOVI r1 0','WAITPIN 1 1','WAITPIN 1 0',wait_gap(round(1.5*bit))]
    for i in range(8):
        p += ['IN r0','ANDI r0 1','SHL r0 7','SHR r1 1','OR r1 r0',wait_gap(bit,4)]
    # r2=stop bit; result byte on output. Fault framing reported as 0xff
    # only by separate status-aware firmware; this example drops bad frames.
    p += ['IN r2','ANDI r2 1','JZ r2 bad','EMIT r1','HALT','bad: HALT']
    return p

def spi(byte=0xa5, mode=0, clock=50_000_000, rate=1_000_000):
    # GPIO0=SCLK, GPIO1=MOSI, GPIO2=MISO, GPIO3=CS_N, one full-duplex byte.
    half=round(clock/(2*rate)); idle=(mode>>1)&1; active=idle^1
    p=[f'DRIVE 11 {idle|8}','DIR 11 11','MOVI r1 0','DRIVE 8 0']
    sample=['IN r0','ANDI r0 4','SHR r0 2','SHL r1 1','OR r1 r0']
    for i in range(7,-1,-1):
        bit=((byte>>i)&1)<<1
        if mode&1:
            p += [f'DRIVE 3 {active|bit}',wait_gap(half),f'DRIVE 1 {idle}','NOP']+sample+[wait_gap(half,6)]
        else:
            # Set MOSI while clock is idle. Then leading edge samples it.
            p += [f'DRIVE 2 {bit}',wait_gap(half-2),f'DRIVE 1 {active}','NOP']+sample+[wait_gap(half,6),f'DRIVE 1 {idle}']
            # Next MOSI update follows 2 clocks later; next leading edge is half later.
    p += [wait_gap(half),'DRIVE 8 8','EMIT r1','HALT']
    return p

def i2c(byte=0xa0, clock=50_000_000, rate=100_000):
    # GPIO0=SDA, GPIO1=SCL; an address/write byte, ACK read, STOP.
    half=round(clock/(2*rate))
    pause=f'WAIT {max(1,half)}'
    p=['OD 3 3','WAITPIN 3 3',pause,'OD 1 0',pause,'OD 2 0']
    for i in range(7,-1,-1):
        p += [f'OD 1 {(byte>>i)&1}',pause,'OD 2 2','WAITPIN 2 2',pause,'OD 2 0']
    p += ['OD 1 1',pause,'OD 2 2','WAITPIN 2 2',pause,'IN r0','ANDI r0 1','EMIT r0','OD 2 0','OD 1 0',pause,'OD 2 2','WAITPIN 2 2',pause,'OD 1 1',pause,'HALT']
    return p

def pulse(byte=0xa5):
    # Custom pulse-width telemetry: zero=12 clocks high, one=24, low=12.
    p=['DRIVE 1 0','DIR 1 1','WAIT 12']
    for i in range(8):
        p += ['DRIVE 1 1',wait_gap(24 if (byte>>i)&1 else 12),'DRIVE 1 0',wait_gap(12)]
    return p+['HALT']

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('protocol',choices=['uart','uart_rx','spi','i2c','pulse'])
    ap.add_argument('--byte',type=lambda s:int(s,0),default=None)
    ap.add_argument('--mode',type=int,choices=range(4),default=0)
    ap.add_argument('--clock',type=int,default=50_000_000)
    ap.add_argument('--rate',type=int)
    ap.add_argument('-o',type=Path)
    a=ap.parse_args()
    b=a.byte if a.byte is not None else (0xa0 if a.protocol=='i2c' else 0xa5)
    if not 0<=b<=255: ap.error('byte must be 0..255')
    if a.protocol=='uart': p=uart(b,a.clock,a.rate or 115200)
    elif a.protocol=='uart_rx': p=uart_rx(a.clock,a.rate or 115200)
    elif a.protocol=='spi': p=spi(b,a.mode,a.clock,a.rate or 1_000_000)
    elif a.protocol=='i2c': p=i2c(b,a.clock,a.rate or 100_000)
    else: p=pulse(b)
    src='\n'.join(p)+'\n'
    if a.o: a.o.write_text(src)
    else: print(src,end='')
if __name__=='__main__': main()
