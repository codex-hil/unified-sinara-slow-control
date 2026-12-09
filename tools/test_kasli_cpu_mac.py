"""Actual LiteEth SRAM MAC simulation at the pinned switch CPU stream boundary.

Does not instantiate/test switch forwarding, TCP/IP, a PHY, or the full SoC.
"""
import argparse,json,random,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--upstream',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
sys.path[:0]=[str(ROOT/'gateware')]+[str(a.upstream/n) for n in ('migen','litex','liteeth')]
from migen import Memory, Signal
from migen.sim import run_simulation
from kasli_switch_mac import SwitchCPUMAC
rng=random.Random(92026);d=SwitchCPUMAC();checks=[]
def access(bus,address,value=None):
 yield bus.adr.eq(address//4);yield bus.dat_w.eq(value or 0);yield bus.sel.eq(15)
 yield bus.we.eq(value is not None);yield bus.cyc.eq(1);yield bus.stb.eq(1)
 yield
 for _ in range(20):
  if (yield bus.err):raise AssertionError('Wishbone ERR')
  if (yield bus.ack):break
  yield
 else:raise AssertionError('Wishbone timeout')
 result=(yield bus.dat_r)
 yield bus.cyc.eq(0);yield bus.stb.eq(0);yield
 return result

def bench():
 reader=d.mac.interface.sram.reader;writer=d.mac.interface.sram.writer
 tx=d.phy.sink;rx=d.phy.source
 for n in (60,61,1514):
  payload=bytes((i*37+n)&255 for i in range(n))
  for offset in range(0,n,4):
   yield from access(d.mac.bus_tx,offset,int.from_bytes(payload[offset:offset+4].ljust(4,b'\0'),'little'))
  yield reader._slot.storage.eq(0);yield reader._length.storage.eq(n)
  yield reader._start.wr_stb.eq(1);yield;yield reader._start.wr_stb.eq(0)
  found=bytearray();stalled=None
  for cycle in range(n*10+100):
   ready=int(rng.random()>.35);yield tx.ready.eq(ready);yield
   if (yield tx.valid):
    value=((yield tx.data),(yield tx.last))
    if stalled is not None:assert value==stalled,'stream changed under stall'
    if ready:
     found.append(value[0]);stalled=None
     if value[1]:break
    else:stalled=value
  assert found==payload,(n,len(found),found[:8],payload[:8])
  checks.append({'direction':'TX SRAM to switch CPU ingress','bytes':n,'random_stalls':True})
  for i,byte in enumerate(payload):
   yield rx.valid.eq(1);yield rx.data.eq(byte);yield rx.last.eq(i==n-1);yield rx.error.eq(0)
   yield
   for wait in range(100):
    if (yield rx.ready):break
    yield
   else:raise AssertionError('RX stalled')
  yield rx.valid.eq(0);yield rx.last.eq(0)
  for wait in range(100):
   yield
   if (yield writer.stat_fifo.source.valid):break
  else:raise AssertionError('RX descriptor missing')
  assert (yield writer._length.status)==n,(n,(yield writer._length.status))
  slot=(yield writer._slot.status);found=bytearray()
  for offset in range(0,n,4):
   word=yield from access(d.mac.bus_rx,slot*2048+offset)
   found.extend(word.to_bytes(4,'little'))
  assert found[:n]==payload,(n,found[:8],payload[:8])
  yield writer.ev.pending.wr_data.eq(1);yield writer.ev.pending.wr_stb.eq(1);yield
  yield writer.ev.pending.wr_stb.eq(0);yield
  checks.append({'direction':'switch CPU egress to RX SRAM','bytes':n})
fragment=d.get_fragment()
# Pinned Migen's simulator cannot lower write-only memory ports (dat_r=None).
# Give only those unused read outputs dummy signals; storage/write semantics
# and all real MAC endpoints remain unchanged. No upstream source patch.
normalized=0
for special in fragment.specials:
 if isinstance(special,Memory):
  for port in special.ports:
   if port.dat_r is None:port.dat_r=Signal(special.width);normalized+=1
run_simulation(fragment,bench())
a.output.write_text(json.dumps({'result':'PASS','hardware_tested':False,'switch_tested':False,'unused_read_ports_for_simulator':normalized,'checks':checks},indent=2)+'\n')
print('PASS: six real SRAM MAC paths, including partial words and stalled TX')
