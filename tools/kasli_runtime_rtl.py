"""Bounded threaded Wishbone driver for the published SCF6 core, no pin models."""
import queue,threading,time
from migen.sim import run_simulation
from fabric_v2 import StaticFabricV2
class RuntimeRTL:
 def __init__(self):
  self.requests=queue.Queue();self.operations=[];self.failure=None;self.stop=False
  self.fabric=StaticFabricV2(depth=64)
  self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
 def open(self):pass
 def close(self):pass
 def read(self,address,length=None,burst='incr'):
  def one(address):
   if address>=0x81000000:address-=0x81000000
   response=queue.Queue();self.requests.put((address,response))
   try:ok,value=response.get(timeout=5)
   except queue.Empty:raise OSError('RTL timeout '+str(self.failure))
   self.operations.append((address,None,ok,value))
   if not ok:raise OSError('Wishbone ERR')
   return value
  return one(address) if length is None else [one(address+i*4) for i in range(length)]
 def write(self,address,data):raise OSError('Read-only test transport')
 def shutdown(self):
  self.stop=True;self.thread.join(5)
  if self.thread.is_alive():raise RuntimeError('RTL thread did not stop')
  if self.failure:raise self.failure
 def run(self):
  try:run_simulation(self.fabric,self.bench())
  except BaseException as e:self.failure=e
 def bench(self):
  bus=self.fabric.bus;pending=None;release=0
  while not self.stop:
   if release:release-=1
   elif pending is None:
    try:address,response=self.requests.get_nowait()
    except queue.Empty:time.sleep(.0005)
    else:
     pending=response
     yield bus.adr.eq(address//4);yield bus.sel.eq(15);yield bus.we.eq(0)
     yield bus.cyc.eq(1);yield bus.stb.eq(1)
   elif (yield bus.ack) or (yield bus.err):
    pending.put((not (yield bus.err),(yield bus.dat_r)));pending=None
    yield bus.cyc.eq(0);yield bus.stb.eq(0);release=2
   yield
