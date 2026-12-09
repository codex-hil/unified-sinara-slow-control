"""Real Migen RTL simulation; no physical transports or peripherals."""
import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for p in ['gateware','work/upstream-stm/deps/misoc','references/misoc','references/migen','references/litex']:
    sys.path.insert(0,str(ROOT/p))
from migen import Module
from migen.sim import run_simulation
from fabric_v2 import StaticFabricV2,role_word,MAGIC
from fabric_v2_wrappers import STMStaticV2
from queued_spi import command,XFER,WRITE,READ,CS_ASSERT,CS_RELEASE,WAIT_TRIGGER,PULSE

ADC=[1,2,3,4,0,0,0,0]
PGIA=[0,0,0,0,1,2,3,4]
UPPER=[9,10,11,12,13,0,0,0]

class FabricV2Tests(unittest.TestCase):
    def access(self,d,address,value=None,error=False,hold=0):
        b=d.bus
        yield b.adr.eq(address//4);yield b.dat_w.eq(0 if value is None else value)
        yield b.we.eq(value is not None);yield b.sel.eq(15);yield b.cyc.eq(1);yield b.stb.eq(1)
        yield
        self.assertEqual((yield b.err),int(error),hex(address))
        self.assertEqual((yield b.ack),int(not error),hex(address))
        result=(yield b.dat_r)
        yield
        for _ in range(hold):
            self.assertEqual((yield b.ack),0);self.assertEqual((yield b.err),0);yield
        yield b.cyc.eq(0);yield b.stb.eq(0);yield
        return result
    def config(self,d,slot=0,roles=ADC,upper=UPPER,mode=0,n=1,cpol=0,cpha=0,timeout=5000):
        base=0x100+slot*0x100
        for off,value in [(0,1),(0x14,4|(cpol<<8)|(cpha<<9)|(mode<<10)|(n<<12)),
                          (0x28,role_word(roles)),(0x2c,role_word(upper)),(0x44,timeout),(0x30,1)]:
            yield from self.access(d,base+off,value)
    def idle(self,d,limit=3000):
        for _ in range(limit):
            if not (yield d.owned):
                # Cover scheduler scan and delayed grant.
                for _ in range(12):yield
                if not (yield d.owned):return
            yield
        self.fail('owner did not finish')
    def test_gpio_only_capabilities_and_fault_safe_state(self):
        d=StaticFabricV2(depth=4,output_capable=[0xfffe]+[65535]*7)
        def bench():
            # Output-only constraints reject a route before any active update.
            yield from self.access(d,0x114,0x1004)
            yield from self.access(d,0x128,role_word(ADC))
            yield from self.access(d,0x130,1,error=True)
            self.assertEqual((yield from self.access(d,0x148)),0)
            yield from self.access(d,0x114,0xc04)  # GPIO-only, zero SPI roles
            yield from self.access(d,0x128,0)
            yield from self.access(d,0x11c,0x00fe)
            yield from self.access(d,0x124,0x0100)  # Cannot turn an input into a safe output via 595.
            yield from self.access(d,0x130,1,error=True)
            yield from self.access(d,0x124,0)
            yield from self.access(d,0x130,1)
            yield from self.access(d,0x118,0xaa)
            self.assertEqual((yield d.outputs[0]),0xaa)
            self.assertEqual((yield d.oes[0]),0xfe)
            yield from self.access(d,0x100,2)
            yield from self.access(d,0x108,command(READ,length=1))
            for _ in range(40):yield
            self.assertEqual((yield from self.access(d,0x104))>>4,1)
            self.assertEqual((yield d.oes[0]),0)  # Explicit safe OE after malformed SPI
        run_simulation(d,bench())
    def test_routes_modes_and_atomic_rejection(self):
        d=StaticFabricV2(depth=8)
        def bench():
            self.assertEqual((yield from self.access(d,0)),MAGIC)
            for mode in range(4):
                for route,mosi,miso in [(ADC,1,2),(PGIA,5,6)]:
                    yield from self.config(d,roles=route,cpol=mode>>1,cpha=mode&1)
                    # Permanently high MISO produces FF, exercises input routing.
                    yield d.inputs[0].eq(1<<miso)
                    yield from self.access(d,0x100,2)
                    yield from self.access(d,0x108,command(XFER,0,1,tag=mode),hold=3)
                    yield from self.access(d,0x108,0xa5)
                    # Block new submissions; queued/master busy prevents config.
                    yield from self.access(d,0x100,3)
                    yield from self.access(d,0x128,0,error=True)
                    yield from self.access(d,0x130,1,error=True)
                    yield from self.idle(d)
                    result=yield from self.access(d,0x10c)
                    self.assertEqual(result,0xff|(mode<<8)|(1<<16))
                    self.assertEqual((yield from self.access(d,0x148)),role_word(route))
            yield from self.access(d,0x100,1)
            # Duplicate clock, SPI on upper line, illegal GPIO OE and mode/count.
            for lower,upper,oe,cfg in [(role_word([1,1,3,4,0,0,0,0]),0,0,0x1004),
                    (role_word(ADC),1,0,0x1004),(role_word(ADC),0,1,0x1004),
                    (role_word(ADC),0,0,0x7c04)]:
                for off,val in [(0x28,lower),(0x2c,upper),(0x1c,oe),(0x14,cfg)]:
                    yield from self.access(d,0x100+off,val)
                yield from self.access(d,0x130,1,error=True)
                self.assertEqual((yield from self.access(d,0x148)),role_word(PGIA))
            # Queue held while execute disabled: reject configuration, no partial write.
            yield from self.access(d,0x100,0)
            yield from self.access(d,0x108,command(WRITE,0,1))
            yield from self.access(d,0x100,1)
            yield from self.access(d,0x128,0,error=True)
            yield from self.access(d,0x134,1)
        run_simulation(d,bench())
    def test_sessions_timeout_and_eight_queues(self):
        d=StaticFabricV2(depth=8)
        def bench():
            for i in range(8):
                yield from self.config(d,i,timeout=1000)
                yield from self.access(d,0x100+i*0x100,0)
                yield from self.access(d,0x108+i*0x100,command(READ,0,1,tag=i))
                yield d.inputs[i].eq(4)
            for i in range(8):yield from self.access(d,0x100+i*0x100,2)
            yield from self.idle(d,10000)
            for i in range(8):
                self.assertEqual((yield from self.access(d,0x10c+i*0x100)),0x100ff|(i<<8))
                self.assertEqual((yield from self.access(d,0x104+i*0x100))>>4,0)
            yield from self.config(d,timeout=200)
            yield from self.access(d,0x100,2)
            yield from self.access(d,0x108,command(CS_ASSERT))
            for _ in range(40):yield
            self.assertTrue((yield d.master.session))
            yield from self.access(d,0x100,3)
            yield from self.access(d,0x130,1,error=True)
            for _ in range(220):yield
            self.assertEqual((yield from self.access(d,0x104))>>4,3)
            self.assertFalse((yield d.master.selected))
            yield from self.access(d,0x100,1)
            yield from self.access(d,0x134,1)
            self.assertEqual((yield from self.access(d,0x104))>>4,0)
        run_simulation(d,bench())
    def test_addressing_and_interlock(self):
        d=StaticFabricV2(depth=8)
        def bench():
            for mode,roles,selector in [(0,[1,2,3,4,5,0,0,0],1),
                    (1,[1,2,3,4,5,8,0,0],2),(2,[1,2,3,4,5,0,0,0],3)]:
                yield from self.config(d,roles=roles,mode=mode,n=2)
                yield from self.access(d,0x100,2)
                yield from self.access(d,0x108,command(CS_ASSERT,selector))
                for _ in range(45):yield
                self.assertTrue((yield d.master.selected))
                expected={0:1,1:2,2:3}[mode]
                self.assertEqual(((yield d.outputs[0])>>3)&3,expected)
                if mode==1:self.assertEqual(((yield d.outputs[0])>>5)&1,0)
                yield from self.access(d,0x108,command(CS_RELEASE))
                yield from self.idle(d)
            # Qualified AND and sticky trip, safe OE all zero.
            yield from self.config(d)
            yield d.inputs[0].eq((1<<11)|(1<<12))
            yield from self.access(d,0x10,1)
            for _ in range(10):yield
            yield from self.access(d,0x20,1)
            self.assertTrue((yield d.safety.permit))
            yield from self.access(d,0x100,2)
            yield from self.access(d,0x108,command(CS_ASSERT))
            for _ in range(35):yield
            yield d.inputs[0].eq(0)
            for _ in range(12):yield
            self.assertTrue((yield d.safety.tripped))
            self.assertEqual((yield d.oes[0]),0)
            self.assertFalse((yield d.master.selected))
            yield d.inputs[0].eq(1<<11)
            for _ in range(12):yield
            self.assertFalse((yield d.safety.permit))
            yield from self.access(d,0x100,1)
            yield from self.access(d,0x134,1)
            yield from self.access(d,0x20,1)
            for _ in range(3):yield
            self.assertTrue((yield d.safety.permit))
            yield from self.config(d,slot=1)
            yield from self.access(d,0x10,3)
            for _ in range(8):yield
            self.assertFalse((yield d.safety.permit))
            yield d.inputs[1].eq(1<<11)
            for _ in range(8):yield
            yield from self.access(d,0x20,1)
            for _ in range(3):yield
            self.assertTrue((yield d.safety.permit))
            yield from self.access(d,0x14,2)
            yield d.inputs[1].eq(0)
            for _ in range(8):yield
            yield from self.access(d,0x20,1)
            for _ in range(3):yield
            self.assertTrue((yield d.safety.permit))
        run_simulation(d,bench())
    def test_trigger_pulse_and_ready(self):
        d=StaticFabricV2(depth=8)
        def bench():
            yield from self.config(d)
            yield from self.access(d,0x18,1)
            yield from self.access(d,0x1c,3)
            yield from self.access(d,0x24,1)
            yield from self.access(d,0x20,2,error=True)
            yield d.inputs[0].eq(1<<12)
            yield from self.access(d,0x100,2)
            yield from self.access(d,0x108,command(WAIT_TRIGGER))
            yield from self.access(d,0x108,command(PULSE,length=5))
            for _ in range(40):yield
            self.assertTrue((yield d.ready))
            yield from self.access(d,0x20,2)
            pulses=0;triggers=0
            for _ in range(100):
                pulses+=((yield d.outputs[0])>>8)&1
                triggers+=((yield d.outputs[0])>>9)&1
                yield
            self.assertEqual(pulses,5)
            # Trigger may already have begun during WB completion.
            self.assertGreater((yield d.safety.trigger_count),0)
            yield from self.idle(d)
            yield from self.access(d,0x100,3)
            yield from self.access(d,0x1c,80)
            yield from self.access(d,0x100,2)
            yield from self.access(d,0x108,command(WAIT_TRIGGER))
            for _ in range(30):yield
            yield from self.access(d,0x20,2)
            yield from self.access(d,0x100,3)
            for _ in range(15):yield
            self.assertFalse((yield d.owned))
            self.assertTrue((yield d.safety.trigger))
            yield from self.access(d,0x128,role_word(ADC),error=True)
            yield from self.access(d,0x18,1,error=True)
            for _ in range(100):yield
            yield from self.access(d,0x128,role_word(ADC))
            # Common fanout works without any SPI owner or queued WAIT barrier.
            yield from self.config(d,slot=1)
            yield from self.access(d,0x18,3)
            yield from self.access(d,0x1c,8)
            self.assertTrue((yield d.ready))
            self.assertFalse((yield d.owned))
            yield from self.access(d,0x20,2)
            self.assertEqual(((yield d.outputs[0])>>9)&1,1)
            self.assertEqual(((yield d.outputs[1])>>9)&1,1)
            for _ in range(10):yield
            self.assertEqual(((yield d.outputs[0])>>9)&1,0)
            self.assertEqual(((yield d.outputs[1])>>9)&1,0)
        run_simulation(d,bench())
    def test_595_boot_apply_and_directions(self):
        w=STMStaticV2(depth=4,direction_half_period=1)
        d=w.fabric
        def bench():
            for _ in range(110):
                if (yield w.directions.busy):self.assertEqual((yield w.oes[0]),0)
                yield
            self.assertTrue((yield w.directions.valid))
            yield from self.config(d)
            yield from self.config(d,slot=5,upper=[0]*8)
            yield from self.access(d,0x61c,0x8000)
            yield from self.access(d,0x630,1)
            # Upper pulse/trigger/ready output, interlock and ready remain input.
            self.assertEqual((yield w.oes[0])>>8,0)
            yield from self.access(d,0x30,1)
            shifted=0;edges=0;previous=0
            for _ in range(115):
                if (yield w.directions.sck) and not previous:
                    shifted=(shifted<<1)|(yield w.directions.mosi);edges+=1
                previous=(yield w.directions.sck)
                if (yield w.directions.busy):
                    for oe in w.oes:self.assertEqual((yield oe),0)
                yield
            self.assertEqual(edges,48)
            self.assertEqual(shifted,0x800000000007)
            self.assertEqual((yield w.directions.active),shifted)
            self.assertEqual((yield w.directions.active)&255,7)
            self.assertEqual((yield w.oes[0])>>8,7)
            yield from self.access(d,0x100,0)
            yield from self.access(d,0x108,command(READ,length=1))
            yield w.apply.eq(1);yield
            self.assertTrue((yield w.apply_error))
            self.assertFalse((yield w.directions.busy))
        run_simulation(w,bench())

if __name__=='__main__':unittest.main()
