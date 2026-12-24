"""Reproducible tests of the firmware and independent ISA model."""
import unittest, random
from assemble import assemble,nibbles
from model import Engine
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
            class Bus:
                def __init__(self):self.prev=3;self.rises=0
                def sample(self,t,p,d):
                    # WAITPIN calls on high SCL once per bit. Initial idle ignored.
                    if d&2==0 and self.prev!=t and self.rises<10:
                        self.rises+=1; self.prev=t
                    return 2 | (0 if self.rises>=10 else 1)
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

if __name__=='__main__':unittest.main(verbosity=2)
