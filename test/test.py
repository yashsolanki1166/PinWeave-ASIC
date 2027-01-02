"""Pin-level tests for RTL and post-synthesis netlist. No hierarchical probes."""
import sys
from pathlib import Path
import random
import cocotb
from cocotb.triggers import Timer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from assemble import assemble,nibbles
from programs import uart,uart_rx,spi,i2c,pulse

class Harness:
    def __init__(self,dut):
        self.d=dut; self.t=0
    async def tick(self, host=None, pins=None):
        if host is not None:self.d.ui_in.value=host
        if pins is not None:self.d.uio_in.value=pins
        self.d.clk.value=0
        await Timer(10,unit='ns')
        self.d.clk.value=1
        await Timer(10,unit='ns')
        self.t+=1
        return int(self.d.uio_out.value),int(self.d.uio_oe.value),int(self.d.uo_out.value)
    async def hold(self,n,host=None,pins=None):
        for _ in range(n):res=await self.tick(host,pins)
        return res
    async def reset(self):
        self.d.ena.value=1;self.d.rst_n.value=0
        await self.hold(5,0,0)
        self.d.rst_n.value=1
        await self.hold(5)
    async def load(self,words,partial=0,pins=0):
        await self.hold(5,0x20,pins)
        for n in nibbles(words)+[0]*partial:
            await self.hold(4,0x20|n)
            await self.hold(4,0x30|n)
        await self.hold(5,0x20|0x80)
        count=int(self.d.uo_out.value)
        await self.hold(4,0x40)
        return count
    async def finish(self,limit=20000,pins=None):
        for _ in range(limit):
            _,_,status=await self.tick(0x40,pins)
            if status&4:
                assert status&8==0, f'unexpected fault {status}'
                _,_,result=await self.hold(4,0,pins)
                return result
        raise AssertionError('program did not halt')

def code(p):return assemble('\n'.join(p))

@cocotb.test()
async def loader_alu_and_faults(dut):
    h=Harness(dut);await h.reset()
    rng=random.Random(311)
    for _ in range(24):
        a,b,c=[rng.randrange(256) for _ in range(3)]
        source=f'MOVI r3 {a}\nADDI r3 {b}\nXORI r3 {c}\nSHL r3 2\nEMIT r3\nHALT'
        words=assemble(source)
        assert await h.load(words)==len(words)
        assert await h.finish()==(((a+b)&255)^c)<<2&255
    assert await h.load(assemble('DRIVE 1 1\nDIR 1 1\nHALT'),partial=1)==3
    _,oe,status=await h.hold(10,0x40);assert status==12 and oe==0
    # Exact capacity, and overflow: writes past end are rejected.
    assert await h.load([1<<19]*127+[0])==128;await h.finish()
    assert await h.load([0]*129)==128
    _,oe,status=await h.hold(10,0x40);assert status==12 and oe==0
    for bad in ([1<<19],[31<<19]):
        await h.load(bad)
        _,oe,status=await h.hold(12,0x40);assert status==12 and oe==0
    # Abort a WAITPIN and return pads to high-Z on reload.
    await h.load(assemble('DRIVE 1 1\nDIR 1 1\nWAITPIN 2 2\nHALT'))
    _,oe,status=await h.hold(16,0x40);assert oe==1 and status==1
    _,oe,_=await h.hold(5,0x20);assert oe==0
    # Empty program must fault; reset releases pads and clears state.
    _,oe,status=await h.hold(8,0x40);assert status==12 and oe==0
    await h.reset()
    _,oe,status=await h.hold(4,0x40);assert status==0 and oe==0

@cocotb.test()
async def uart_and_custom_waveforms(dut):
    h=Harness(dut);await h.reset()
    for byte in [0,0x55,0xa5,0xff]:
        await h.load(code(uart(byte)))
        levels=[]
        for _ in range(5000):
            p,d,s=await h.tick(0x40)
            levels.append(p&1)
            if s&4:break
        start=next(i for i in range(1,len(levels)) if levels[i-1]==1 and levels[i]==0)
        assert [levels[start+434*i+217] for i in range(10)]==[0]+[(byte>>i)&1 for i in range(8)]+[1]
        assert s==4
    for byte in [0,0x55,0xa5,0xff]:
        await h.load(code(uart_rx()),pins=1)
        await h.hold(20,0x40,1)
        frame=[0]+[(byte>>i)&1 for i in range(8)]+[1]
        for bit in frame: await h.hold(434,0x40,bit)
        assert await h.finish(pins=1)==byte
    await h.load(code(pulse()))
    start=None; widths=[]
    for _ in range(1000):
        p,d,s=await h.tick(0x40)
        if p&1 and start is None:start=h.t
        elif not p&1 and start is not None:widths.append(h.t-start);start=None
        if s&4:break
    assert widths==[24,12,24,12,12,24,12,24]

@cocotb.test()
async def spi_all_modes(dut):
    h=Harness(dut);await h.reset()
    for mode in range(4):
        tx=0xa5;rx=0x96;idle=mode>>1
        await h.load(code(spi(tx,mode)))
        prev=idle|8; idx=7; bits=[];edges=[]
        miso=(rx>>idx)&1
        for _ in range(1000):
            p,d,s=await h.tick(0x40,miso<<2)
            if not p&8 and not prev&8 and (p^prev)&1:
                edges.append(h.t)
                sample=(p&1)==(idle if mode&1 else idle^1)
                if sample:bits.append((p>>1)&1)
                if mode&1:
                    if sample:idx-=1
                    else:miso=(rx>>max(idx,0))&1
                elif not sample:
                    idx-=1;miso=(rx>>max(idx,0))&1
            prev=p
            if s&4:break
        assert s==4 and bits==[(tx>>i)&1 for i in range(7,-1,-1)]
        assert [b-a for a,b in zip(edges,edges[1:])]==[25]*15
        assert await h.finish()==rx

@cocotb.test()
async def i2c_open_drain_and_stretch(dut):
    h=Harness(dut);await h.reset()
    for ack in [False,True]:
        await h.load(code(i2c()),pins=3)
        prev=0; rises=0; bits=[]; stretch=0; stretched=False
        for _ in range(15000):
            # Resolve wire-AND from ASIC OE, pullups and target ACK.
            old=int(dut.uio_oe.value)
            if old&2 and rises==0 and not stretched:
                stretch=330;stretched=True
            target_ack=ack and (rises==8 and old&2 or rises==9 and not old&2)
            drive=(1 if target_ack else 0)|(2 if stretch else 0)
            if stretch:stretch-=1
            p,d,s=await h.tick(0x40,3&~(old|drive))
            assert p&3==0
            if prev&2 and not d&2:
                rises+=1;bits.append(int(not d&1))
            prev=d
            if s&4:break
        assert s==4 and bits[:8]==[(0xa0>>i)&1 for i in range(7,-1,-1)]
        assert rises==10 and d&3==0
        assert await h.finish()==(0 if ack else 1)


def example(name):
    return assemble((Path(__file__).resolve().parents[1]/'examples'/(name+'.asm')).read_text())

async def pair(h,a,b,pins=0,partial=False):
    await h.hold(5,0x20,pins)
    for bank,words in enumerate((a,b)):
        mode=0x20 | (bank<<6)
        for n in nibbles(words)+([1] if partial and bank else []):
            await h.hold(4,mode|n)
            await h.hold(4,mode|n|16)
        _,oe,count=await h.hold(5,mode|128)
        assert oe==0 and count==len(words)
    await h.hold(4,0x40)

@cocotb.test()
async def dual_fifo_and_faults(dut):
    h=Harness(dut)
    await h.reset()
    # First fill four slots. B delays, then drains 19 bytes across pointer wraps.
    b=assemble("""WAIT 80
    FLAGS r4
    MOVI r1 19
    loop: POP r0
    XOR r0 r1
    OR r3 r0
    LOOP r1 loop
    PUSH r3
    SYNC
    DIR 2 2
    HALT""")
    # Expect descending sequence, with any mismatch latched by OR.
    a=assemble("""MOVI r1 19
    loop: PUSH r1
    LOOP r1 loop
    POP r2
    EMIT r2
    SYNC
    DIR 1 1
    HALT""")
    await pair(h,a,b)
    for _ in range(500):
        _,oe,status=await h.tick(0x40)
        assert oe in (0,3)
        if status&4:break
    assert status==4 and oe==3 and await h.finish()==0
    for ca,cb in [('DIR 1 1\nHALT','DIR 1 1\nHALT'),
                  ('RET','HALT'),('HALT','CALL sub\nsub: CALL sub')]:
        await pair(h,assemble(ca),assemble(cb))
        _,oe,s=await h.hold(20,0x40)
        assert oe==0 and s==(44 if ca.startswith('DIR') else 12)
    await pair(h,assemble('DIR 1 1\nHALT'),[0],partial=True)
    _,oe,s=await h.hold(12,0x40)
    assert oe==0 and s==12
    await pair(h,assemble('POP r0\nHALT'),[0])
    _,oe,s=await h.hold(25,0x40)
    assert s==1 and oe==0
    await pair(h,[0],[0])
    assert await h.finish()==0

@cocotb.test()
async def uart_to_spi_bridge(dut):
    h=Harness(dut)
    await h.reset()
    await pair(h,example('bridge_a'),example('bridge_b'),1)
    expected=[0x00,0x96,0xff,0x53]
    bits=[]; prev=0; selects=0
    async def drive(level,n):
        nonlocal prev,selects
        for _ in range(n):
            p,d,s=await h.tick(0x40,level)
            assert not (s&8) and not (d&1)
            if prev&8 and not p&8: selects+=1
            if p&2 and not prev&2:
                assert d==14 and not p&8
                bits.append((p>>2)&1)
            prev=p
    await drive(1,40)
    for byte in expected:
        for b in [0]+[(byte>>i)&1 for i in range(8)]+[1]:
            await drive(b,434)
    await drive(1,700)
    assert bits==[(x>>i)&1 for x in expected for i in range(7,-1,-1)]
    assert selects==1 and prev&8
    assert await h.finish(50)==expected[-1]
    assert (await h.hold(5,1))[2]==expected[-1]

@cocotb.test()
async def concurrent_jtag_pwm(dut):
    h=Harness(dut)
    await h.reset()
    await pair(h,example('pwm'),example('jtag_reset'))
    prev=0; tms=[]; rises=[]
    for i in range(650):
        p,d,s=await h.tick(0x40)
        if p&16 and not prev&16:tms.append((p>>5)&1)
        if p&128 and not prev&128:rises.append(i)
        prev=p
    assert s==1 and tms==[1]*5+[0]
    assert len(rises)>=3 and all(b-a==200 for a,b in zip(rises,rises[1:]))
    await h.reset()

@cocotb.test()
async def i2c_three_bytes_and_early_nack(dut):
    h=Harness(dut)
    await h.reset()
    for nack in (0,1,2,3):
        await h.load(example('i2c_write'),pins=3)
        bits=[]
        old=0
        for _ in range(21000):
            # Change target SDA only in the low phase and hold through SCL high.
            i=len(bits)+(0 if old&2 else -1)
            ack=i>=0 and i%9==8 and (i//9+1)!=nack
            p,d,s=await h.tick(0x40,3&~(old|int(ack)))
            assert p&3==0 and not s&8
            if old&2 and not d&2:bits.append(int(not d&1))
            old=d
            if s&4:break
        assert s==4 and d==0 and len(bits)==9*(nack or 3)+1
        for j,v in enumerate([0xa0,0x12,0x34][:(nack or 3)]):
            assert bits[9*j:9*j+8]==[(v>>k)&1 for k in reversed(range(8))]
        assert await h.finish()==int(bool(nack))

@cocotb.test()
async def manchester_symbols(dut):
    h=Harness(dut)
    await h.reset()
    await h.load(example('manchester'))
    levels=[]
    for _ in range(500):
        p,d,s=await h.tick(0x40)
        if d&64:levels.append((p>>6)&1)
        if s&4:break
    # DIR to first WRITE = five ordinary instructions = ten clocks.
    halves=[v for i in reversed(range(8)) for v in (1-(0x96>>i&1),0x96>>i&1)]
    assert s==4 and len(levels)>=410
    assert levels[10:410]==[v for v in halves for _ in range(25)]
