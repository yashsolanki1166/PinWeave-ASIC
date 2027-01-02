"""Reproducible tests of the firmware and independent ISA model."""
import unittest, random
from assemble import assemble,nibbles
from model import Engine,run_pair
from pathlib import Path

def firmware(name):
    return assemble((Path(__file__).resolve().parents[1]/'examples'/(name+'.asm')).read_text())

from programs import uart,uart_rx,spi,i2c,pulse

def run(source, **kw):
    if isinstance(source,list): source='\n'.join(source)
    return Engine(assemble(source),**kw).run()

class Tests(unittest.TestCase):
    def test_assembler(self):
        w=assemble('MOVI r3 0xab\nloop: ADDI r3 255\nJNZ r3 loop\nHALT')
        self.assertEqual(w[0],(6<<19)|(3<<16)|0xab)
        ns=nibbles(w)
        self.assertEqual([sum(ns[i+j]<<(4*j) for j in range(6)) for i in range(0,len(ns),6)],w)
        for bad in ['JMP 3','WAIT -1','MOVI r8 2','SHL r0 8','HALT 1','a: NOP\na: HALT']:
            with self.assertRaises(ValueError): assemble(bad)

    def test_alu_random(self):
        rng=random.Random(2027)
        for _ in range(250):
            a,b,c=[rng.randrange(256) for _ in range(3)]
            e=run(f'MOVI r0 {a}\nADDI r0 {b}\nXORI r0 {c}\nSHL r0 2\nEMIT r0\nHALT')
            self.assertEqual(e.result, (((a+b)&255)^c)<<2&255)
    def test_branch_wait(self):
        e=run('MOVI r0 3\nloop: ADDI r0 255\nJNZ r0 loop\nDRIVE 1 1\nWAIT 37\nDRIVE 1 0\nHALT')
        self.assertEqual(e.trace[1][0]-e.trace[0][0],41)
        e=run('WAITPIN 1 1\nIN r0\nEMIT r0\nHALT',sample=lambda t,p,d:int(t>=23))
        self.assertEqual(e.result,1)
        self.assertEqual(e.time,31)
    def test_uart(self):
        for byte in range(256):
            e=run(uart(byte))
            transitions={t:p&1 for t,p,d in e.trace}
            start=next(t for t,p,d in e.trace if d&1 and not p&1)
            def level(t): return [v for k,v in transitions.items() if k<=t][-1]
            self.assertEqual([level(start+434*i+217) for i in range(10)],[0]+[(byte>>i)&1 for i in range(8)]+[1])
    def test_uart_rx(self):
        for byte in range(256):
            frame=[0]+[(byte>>i)&1 for i in range(8)]+[1]
            def sample(t,p,d):
                i=(t-100)//434
                return frame[i] if 0<=i<10 else 1
            self.assertEqual(run(uart_rx(),sample=sample).result,byte)
    def test_spi(self):
        for mode in range(4):
            for byte in [0,1,0x3c,0xa5,0xff]:
                e=run(spi(byte,mode),sample=lambda t,p,d:4)
                self.assertEqual(e.result,255)
                idle=mode>>1; prev=idle|8; bits=[]
                edges=[]
                for t,p,d in e.trace:
                    if not p&8 and not prev&8 and (p^prev)&1:
                        edges.append(t)
                        if (p&1)==(idle if mode&1 else idle^1):bits.append((p>>1)&1)
                    prev=p
                self.assertEqual(bits,[(byte>>i)&1 for i in range(7,-1,-1)])
                self.assertEqual([b-a for a,b in zip(edges,edges[1:])],[25]*15)
    def test_i2c(self):
        # Pull-ups and a target that ACKs on the ninth released SCL pulse.
        for byte in [0,0x42,0xa0,255]:
            # NACK run; independently decode from output-enable transitions.
            e=run(i2c(byte),sample=lambda t,p,d:3&~d)
            self.assertEqual(e.result,1)
            prev_d=0; bits=[]
            for t,p,d in e.trace:
                self.assertEqual(p&3,0)
                if prev_d&2 and not d&2: bits.append(int(not d&1))
                prev_d=d
            self.assertEqual(bits[:8],[(byte>>i)&1 for i in range(7,-1,-1)])
            self.assertEqual(e.oe&3,0)
            # ACK target drives SDA low except on initial idle.
            e=run(i2c(byte),sample=lambda t,p,d:(3 if t<5 else 2)&~d)
            self.assertEqual(e.result,0)
    def test_pulse(self):
        e=run(pulse(0xa5)); high=None; widths=[]
        for t,p,d in e.trace:
            if p&1: high=t
            elif high is not None: widths.append(t-high); high=None
        self.assertEqual(widths,[24,12,24,12,12,24,12,24])
    def test_faults(self):
        self.assertTrue(Engine([31<<19]).run().fault)
        self.assertTrue(Engine([1<<19]).run().fault)

    def test_pair_bridge(self):
        payload=[0,0x96,255,0x53]
        frame=[1]*2
        for value in payload:
            frame.extend([0]+[(value>>i)&1 for i in range(8)]+[1])
        def sample(t,p,d):
            return frame[t//434] if t//434<len(frame) else 1
        a,b=run_pair(Engine(firmware('bridge_a'),sample),Engine(firmware('bridge_b')))
        self.assertFalse(a.fault or b.fault)
        bits=[(p>>2)&1 for t,p,d in b.trace if p&2]
        self.assertEqual(bits,[(v>>i)&1 for v in payload for i in reversed(range(8))])
        self.assertEqual((a.result,b.result),(83,83))

    def test_pair_random(self):
        rng=random.Random(312)
        for _ in range(50):
            data=[rng.randrange(256) for i in range(20)]
            src=''.join(f'MOVI r0 {v}\nPUSH r0\nWAIT {rng.randrange(9)}\n' for v in data)
            a=Engine(assemble(src+'SYNC\nHALT'))
            b=Engine(assemble('WAIT 70\n'+''.join(f'POP r0\nXORI r0 {v}\nOR r1 r0\n' for v in data)+'SYNC\nEMIT r1\nHALT'))
            run_pair(a,b)
            self.assertFalse(a.fault or b.fault or b.result or b.inbox)
        a,b=run_pair(*[Engine(assemble('DIR 1 1\nHALT')) for i in range(2)])
        self.assertTrue(a.fault and b.fault and a.oe==b.oe==0)
        with self.assertRaises(TimeoutError):
            run_pair(Engine(assemble('SYNC\nHALT')),Engine([0]),20)

    def test_i2c_write(self):
        for nack in [0,1,2,3]:
            e=Engine(firmware('i2c_write'))
            def bus(t,p,d):
                if e.words[e.pc-1]>>19==7:
                    return int(nack==len(edges)//9)
                return 3&~d
            e.sample=bus
            edges=[]; prev=0
            while not e.done and e.time<25000:
                e.step()
                if prev&2 and not e.oe&2:edges.append(int(not e.oe&1))
                prev=e.oe
            self.assertTrue(e.done and not e.fault and not e.oe)
            self.assertEqual(e.result,int(bool(nack)))
            self.assertEqual(len(edges),9*(nack or 3)+1)
            for i,byte in enumerate([0xa0,0x12,0x34][:(nack or 3)]):
                self.assertEqual(edges[9*i:9*i+8],[(byte>>j)&1 for j in reversed(range(8))])

    def test_manchester(self):
        e=Engine(firmware('manchester'))
        halves=[]
        while not e.done and e.time<1000:
            write=e.words[e.pc]>>19==20
            t=e.time
            e.step()
            if write:halves.append((t,e.pins>>6&1))
        self.assertEqual([v for t,v in halves],[v for i in reversed(range(8)) for v in (1-(0x96>>i&1),0x96>>i&1)])
        self.assertEqual([b[0]-a[0] for a,b in zip(halves,halves[1:])],[25]*15)

if __name__=='__main__':unittest.main(verbosity=2)
