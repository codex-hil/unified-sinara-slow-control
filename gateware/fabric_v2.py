"""SCF6 static runtime-routed, single-master Wishbone fabric. See CONTRACTS.md."""
from functools import reduce
from operator import and_, or_
from migen import Module, Signal, If, Cat, Mux, Array, Constant, ResetInserter
from litex.soc.interconnect import wishbone
from queued_spi import QueuedSPI, compatible_fifo
from control_signals import ControlSignals

MAGIC = 0x53434636
ABI = 0x00020000


def role_word(roles):
    if len(roles) != 8 or any(type(r) is not int or not 0 <= r <= 13 for r in roles):
        raise ValueError('eight role nibbles required')
    return sum(r << (4*i) for i, r in enumerate(roles))


def both(values):
    return reduce(and_, values, Constant(1))


def either(values):
    return reduce(or_, values, Constant(0))


class StaticFabricV2(Module):
    def __init__(self, depth=16, output_capable=None, input_capable=None,
                 watchdog_cycles=100000000, direction_service=False):
        if depth < 4 or watchdog_cycles < 16:
            raise ValueError('invalid depth/watchdog')
        oc = [65535]*8 if output_capable is None else list(output_capable)
        ic = [65535]*8 if input_capable is None else list(input_capable)
        if len(oc)!=8 or len(ic)!=8 or any(not 0<=v<=65535 for v in oc+ic):
            raise ValueError('eight 16-bit electrical masks required')
        self.bus = b = wishbone.Interface(data_width=32, adr_width=22)
        self.inputs = [Signal(16, name=f'slot{i+1}_input') for i in range(8)]
        self.outputs = [Signal(16, name=f'slot{i+1}_output') for i in range(8)]
        self.oes = [Signal(16, name=f'slot{i+1}_oe') for i in range(8)]
        self.trigger_external = Signal()
        self.pad_ready = Signal(reset=1)
        self.quiescent = Signal()
        self.direction_apply=Signal()
        self.direction_ready=Signal()
        self.direction_busy=Signal()
        self.direction_valid=Signal()
        self.direction_active=Signal(48)
        self.requested_oe = [Signal(16) for _ in range(8)]
        self.submodules.safety = s = ControlSignals(8)
        self.ready = s.ready
        self.interlock_ok = s.interlock_ok
        self.submodules.master = q = QueuedSPI(depth=depth, runtime_select=True)
        self.owner = owner = Signal(3)
        self.owned = owned = Signal()
        cursor = Signal(3)
        release = Signal()
        self.age = age = Signal(32)
        abort = Signal()
        engine_flush = Signal()
        started = Signal(3)
        # STB may stay high: neither a successful access nor an error repeats.
        seen = Signal()
        fire = Signal()
        err = Signal()
        data = Signal(32)
        self.comb += [fire.eq(b.cyc & b.stb & ~seen), b.ack.eq(fire & ~err),
                      b.err.eq(fire & err), b.dat_r.eq(data), err.eq(1), data.eq(0)]
        self.sync += If(~b.cyc | ~b.stb, seen.eq(0)).Elif(fire, seen.eq(1))
        configs=[]; enables=[]; blocked=[]; faults=[]; txs=[]; rxs=[]; flushes=[]
        self.slot_faults=faults
        active=[]; routes=[]; waits=[]
        for i in range(8):
            block=Signal(reset=1); enable=Signal(); valid=Signal(); fault=Signal(4)
            flush=Signal(); out=Signal(16)
            shadow=[Signal(32,reset=r) for r in [4,0,0,0,0,0,watchdog_cycles]]
            cfg=[Signal(32,reset=r) for r in [4,0,0,0,0,0,watchdog_cycles]]
            clock,oe,safe_out,safe_oe,lo,hi,timeout=cfg
            roles=[Cat(lo,hi)[4*j:4*j+4] for j in range(16)]
            sr=[Cat(shadow[4],shadow[5])[4*j:4*j+4] for j in range(16)]
            tx=ResetInserter()(compatible_fifo(32,depth))
            rx=ResetInserter()(compatible_fifo(32,depth))
            self.submodules += tx,rx
            txs.append(tx);rxs.append(rx);flushes.append(flush)
            configs.append(cfg);enables.append(enable);blocked.append(block);faults.append(fault)
            routes.append(roles)
            selected=owned & (owner==i)
            idle=block & ~selected & (tx.level==0) & self.pad_ready & ~s.trigger
            base=(0x100+i*0x100)//4
            accept=fire & ~err & b.we
            commit=accept & (b.adr==base+12)
            n=shadow[0][12:15]; mode=shadow[0][10:12]
            # Full shadow validation precedes a single simultaneous commit.
            checks=[(shadow[0] & 0xffff8000)==0,shadow[0][:8]>=2,n<=4,((mode!=3)|(n==0)),
                    ((mode==0)|(mode==3)|(n!=0)),
                    shadow[1][16:]==0,shadow[2][16:]==0,shadow[3][16:]==0,shadow[6]>=16]
            for role in range(1,14):
                count=sum((r==role) for r in sr)
                if role==1: checks.append(count==Mux(mode==3,0,1))
                elif role<=3: checks.append(count<=Mux(mode==3,0,1))
                elif role<=7: checks.append(count==Mux(n>(role-4),1,0))
                elif role==8: checks.append(count==Mux(mode==1,1,0))
                else: checks.append(count<=1)
            for j,r in enumerate(sr):
                inp=(r==3)|(r==12)|(r==13)
                output=(r!=0)&~inp
                checks += [r<=13,~shadow[1][j] | (r==0),
                           ~shadow[3][j] | (~inp & ((r!=0) | shadow[1][j])),
                           ~output | ((oc[i]>>j)&1),
                           ~inp | ((ic[i]>>j)&1)]
                if not ((oc[i]>>j)&1): checks += [~shadow[1][j],~shadow[3][j]]
                if not ((ic[i]>>j)&1): checks.append((r!=0)|shadow[1][j])
                if j>=8: checks.append((r==0)|(r>=9))
            checks += [(mode==3) | either((r==2)|(r==3) for r in sr)]
            checks += [~s.interlock_mask[i] | either(r==12 for r in sr),
                       ~s.ready_mask[i] | either(r==13 for r in sr)]
            config_valid=both(checks)
            self.sync += [If(commit,*[a.eq(v) for a,v in zip(cfg,shadow)],valid.eq(1)),
                If(accept & (b.adr==base),block.eq(b.dat_w[0]),enable.eq(b.dat_w[1])),
                If(accept & (b.adr==base+6),out.eq(b.dat_w[:16])),
                If(flush,fault.eq(0)).Elif(selected & abort,
                    fault.eq(Mux(s.permit==0,2,Mux(q.fault!=0,q.fault,3))))]
            for offset,sh in zip([5,7,8,9,10,11,17],shadow):
                self.sync += If(accept & (b.adr==base+offset),sh.eq(b.dat_w))
            self.comb += [tx.reset.eq(flush),rx.reset.eq(flush),flush.eq(0),
                tx.din.eq(b.dat_w),tx.we.eq(accept & (b.adr==base+2)),
                rx.re.eq(fire & ~b.we & ~err & (b.adr==base+3)),
                tx.re.eq(selected & tx.readable & q.tx_ready & ~abort),
                rx.din.eq(q.rx_data),rx.we.eq(selected & q.rx_ready & rx.writable & ~abort)]
            self.comb += If((b.adr>=base)&(b.adr<base+64),
                If(b.we,
                    If(b.sel!=15,err.eq(1))
                    .Elif(b.adr==base,err.eq((b.dat_w>3)| (selected & ~b.dat_w[1]) | (b.dat_w[1] & ~valid)))
                    .Elif(b.adr==base+2,err.eq(block | ~tx.writable | (fault!=0) | ~self.pad_ready))
                    .Elif(b.adr==base+6,err.eq(b.dat_w[16:]!=0))
                    .Elif(b.adr==base+12,err.eq(~idle | ~config_valid | (b.dat_w!=1)))
                    .Elif(b.adr==base+13,err.eq(enable | (b.dat_w!=1)),flush.eq(fire & ~enable & (b.dat_w==1)))
                    .Elif(either(b.adr==base+k for k in [5,7,8,9,10,11,17]),err.eq(~idle))
                ).Else(
                    If(b.adr==base,err.eq(0),data.eq(Cat(block,enable)))
                    .Elif(b.adr==base+1,err.eq(0),data.eq(Cat(~block & tx.writable,rx.readable,selected,selected & q.session,fault,selected & q.waiting)))
                    .Elif(b.adr==base+3,err.eq(~rx.readable),data.eq(rx.dout))
                    .Elif(b.adr==base+4,err.eq(0),data.eq(tx.level | (rx.level<<16)))
                    .Elif(b.adr==base+6,err.eq(0),data.eq(out))
                    .Elif(b.adr==base+14,err.eq(0),data.eq(self.inputs[i]))
                    .Elif(b.adr==base+15,err.eq(0),data.eq(oc[i]))
                    .Elif(b.adr==base+16,err.eq(0),data.eq(ic[i]))
                    .Elif(b.adr==base+18,err.eq(0),data.eq(lo))
                    .Elif(b.adr==base+19,err.eq(0),data.eq(hi))
                    .Elif(b.adr==base+20,err.eq(0),data.eq(self.outputs[i]))
                    .Elif(b.adr==base+21,err.eq(0),data.eq(self.oes[i]))))
            for offset,sh in zip([5,7,8,9,10,11,17],shadow):
                self.comb += If(~b.we & (b.adr==base+offset),err.eq(0),data.eq(sh))
            # Every pin has exactly one selected source; no physical pads here.
            for j,r in enumerate(roles):
                normal=Signal(); drive=Signal()
                values=[out[j],q.clk,q.mosi,Constant(0),*[q.select_out[k] for k in range(4)],
                        q.enable_n,q.pulse & selected,s.trigger & s.trigger_mask[i],s.ready,Constant(0),Constant(0),Constant(0),Constant(0)]
                spi_role=(r>=1)&(r<=8)
                inp=(r==3)|(r==12)|(r==13)
                self.comb += [normal.eq(Array(values)[r]),
                    drive.eq(Mux(r==0,oe[j],~inp) & (~spi_role | enable)),
                    self.requested_oe[i][j].eq(drive),
                    self.outputs[i][j].eq(Mux(s.permit & valid & (fault==0),
                        Mux(spi_role & ~selected,Mux(r==1,clock[8],Mux((r>=4)&(r<=7),Mux(clock[10:12]==0,1,0),Mux(r==8,1,0))),normal),safe_out[j])),
                    self.oes[i][j].eq(Mux(self.pad_ready,Mux(s.permit & valid & (fault==0),drive,safe_oe[j]),0) & ((oc[i]>>j)&1))]
            self.comb += [s.raw_good[i].eq(either((r==12)&self.inputs[i][j] for j,r in enumerate(roles))),
                s.raw_ready[i].eq(either((r==13)&self.inputs[i][j] for j,r in enumerate(roles))),
                # SCF6 ready is the external-input AND, independent of FIFO wait states.
                s.slot_waiting[i].eq(self.pad_ready)]
        self.comb += [self.quiescent.eq(both(blocked) & ~owned & both(tx.level==0 for tx in txs) & ~s.trigger),
            self.direction_apply.eq(0),
            s.trigger_raw.eq(self.trigger_external),s.clear.eq(0),s.software_trigger.eq(0),
            q.enable.eq(owned),q.permit.eq(s.permit & self.pad_ready),
            q.trigger.eq(s.trigger),q.flush.eq(engine_flush),
            q.tx_write.eq(owned & Array([tx.readable for tx in txs])[owner] & q.tx_ready & ~abort),
            q.tx_data.eq(Array([tx.dout for tx in txs])[owner]),
            q.rx_read.eq(owned & q.rx_ready & Array([rx.writable for rx in rxs])[owner] & ~abort),
            q.divider.eq(Array([c[0][:8] for c in configs])[owner]),
            q.cpol.eq(Array([c[0][8] for c in configs])[owner]),q.cpha.eq(Array([c[0][9] for c in configs])[owner]),
            q.address_mode.eq(Array([c[0][10:12] for c in configs])[owner]),
            q.select_count.eq(Array([c[0][12:15] for c in configs])[owner]),
            q.has_pulse.eq(Array([either(r==9 for r in rr) for rr in routes])[owner]),
            q.has_mosi.eq(Array([either(r==2 for r in rr) for rr in routes])[owner]),
            q.has_miso.eq(Array([either(r==3 for r in rr) for rr in routes])[owner]),
            q.miso.eq(Array([either((r==3)&self.inputs[i][j] for j,r in enumerate(rr)) for i,rr in enumerate(routes)])[owner]),
            abort.eq(owned & ((q.fault!=0)|~s.permit|~self.pad_ready|(age>=Array([c[6] for c in configs])[owner]))),
            release.eq(owned & (started==7) & ~q.busy & (q.tx_level==0) & ~q.rx_ready &
                       ~Array([tx.readable for tx in txs])[owner]),
            engine_flush.eq(~owned | abort)]
        self.sync += If(~owned,
            age.eq(0),started.eq(0),
            # Scan one slot each cycle: bounded and small combinational priority.
            cursor.eq(cursor+1),
            If(Array(enables)[cursor] & Array([tx.readable for tx in txs])[cursor] &
               (Array(faults)[cursor]==0) & s.permit & self.pad_ready,
                owned.eq(1),owner.eq(cursor)))
        self.sync += If(owned,age.eq(age+1),If(started!=7,started.eq(started+1)),
                        If(abort|release,owned.eq(0),cursor.eq(owner+1)))
        global_regs={4:s.interlock_mask,5:s.active_low,6:s.trigger_mask,7:s.width,
                     9:s.ready_mask,10:s.ready_active_low}
        self.comb += If(b.adr<64,
            If(b.we,
                If(b.sel==15,
                    If(b.adr==8,err.eq(((b.dat_w!=1)&(b.dat_w!=2)) | ((b.dat_w==2)&~s.ready)),
                        s.clear.eq(fire & (b.dat_w==1)),s.software_trigger.eq(fire & (b.dat_w==2) & s.ready))
                    .Elif(either(b.adr==k for k in global_regs),err.eq(~self.quiescent |
                        Mux(b.adr==7,(b.dat_w==0)|(b.dat_w>65535),b.dat_w>255) |
                        ((b.adr==4) & either(b.dat_w[i] & ~either(r==12 for r in rr) for i,rr in enumerate(routes))) |
                        ((b.adr==9) & either(b.dat_w[i] & ~either(r==13 for r in rr) for i,rr in enumerate(routes))))))
            ).Else(
                If(b.adr==0,err.eq(0),data.eq(MAGIC))
                .Elif(b.adr==1,err.eq(0),data.eq(ABI))
                .Elif(b.adr==2,err.eq(0),data.eq(223|(int(direction_service)<<5)|(8<<8)|(16<<16)))
                .Elif(b.adr==3,err.eq(0),data.eq(Cat(s.permit,s.ready,s.tripped,s.trigger_rejected,Constant(0,4),owned,owner)))
                .Elif(b.adr==11,err.eq(0),data.eq(depth))
                .Elif(b.adr==16,err.eq(0),data.eq(s.trigger_count))))
        for addr,reg in global_regs.items():
            self.comb += If(~b.we & (b.adr==addr),err.eq(0),data.eq(reg))
            self.sync += If(fire & b.we & ~err & (b.adr==addr),reg.eq(b.dat_w))

        if direction_service:
            self.comb += If(b.adr==12,
                If(b.we,err.eq((b.sel!=15)|(b.dat_w!=1)|~self.quiescent|~self.direction_ready),
                    self.direction_apply.eq(fire & (b.sel==15) & (b.dat_w==1) & self.quiescent & self.direction_ready)))
            self.comb += If(~b.we,
                If(b.adr==13,err.eq(0),data.eq(Cat(self.direction_busy,self.direction_valid,self.direction_ready)))
                .Elif(b.adr==14,err.eq(0),data.eq(self.direction_active[:32]))
                .Elif(b.adr==15,err.eq(0),data.eq(self.direction_active[32:])))
