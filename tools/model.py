"""Independent instruction-level model. Cycle times are retire timestamps,
not a replacement for RTL simulation or a physical implementation."""
class Engine:
    def __init__(self, words, sample=lambda t,p,d:0xff, host=lambda t:0):
        if not 1 <= len(words) <= 128: raise ValueError('bad program length')
        self.words=words; self.sample=sample; self.host=host
        self.r=[0]*8; self.pc=0; self.pins=0; self.oe=0; self.result=0
        self.time=2; self.done=False; self.fault=False; self.trace=[]
    def step(self):
        if self.done: return
        if not 0<=self.pc<len(self.words):
            self.done=self.fault=True; self.oe=0; return
        w=self.words[self.pc]; op=w>>19; a=(w>>16)&7; m=(w>>8)&255; v=w&255
        before=(self.pins,self.oe); t=self.time; self.pc+=1; self.time+=2
        read=lambda: self.sample(t,self.pins,self.oe)&255
        if op==0: self.done=True
        elif op==1: pass
        elif op==2: self.pins=(self.pins&~m)|(v&m)
        elif op==3: self.oe=(self.oe&~m)|(v&m)
        elif op==4:
            self.pins &= ~m; self.oe=(self.oe&~m)|(~v&m)
        elif op==5: self.time+=w&65535
        elif op==6: self.r[a]=v
        elif op==7: self.r[a]=read()
        elif op==8: self.result=self.r[a]
        elif op==9: self.r[a]&=v
        elif op==10: self.r[a]|=v
        elif op==11: self.r[a]^=v
        elif op==12: self.r[a]=(self.r[a]<<(v&7))&255
        elif op==13: self.r[a]>>=v&7
        elif op==14: self.r[a]=(self.r[a]+v)&255
        elif op==15: self.r[a]|=self.r[v&7]
        elif op==16: self.pc=v
        elif op==17: self.pc=v if self.r[a] else self.pc
        elif op==18: self.pc=v if not self.r[a] else self.pc
        elif op==19:
            if read()&m!=v&m: self.pc-=1; self.time-=1
        elif op==20: self.pins=(self.pins&~m)|(self.r[a]&m)
        elif op==21: self.r[a]=self.host(t)&255
        elif op==22: self.r[a]&=self.r[v&7]
        elif op==23: self.r[a]^=self.r[v&7]
        else: self.done=self.fault=True; self.oe=0
        if before!=(self.pins,self.oe): self.trace.append((t,self.pins,self.oe))
    def run(self,max_steps=100000):
        for _ in range(max_steps):
            if self.done: return self
            self.step()
        raise TimeoutError('instruction budget exhausted')
