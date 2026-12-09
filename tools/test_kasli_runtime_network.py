"""Host C++/ESPHome + actual lwIP + actual published SCF6 RTL. No board/PHY/switch.

Ethernet frames are encapsulated over loopback UDP only. Checks ARP, valid and
bad-checksum UDP, TCP handshake/echo, then a finite burst of status requests.
These are host simulation latency/resources, not measurements of RV32/DDR.
"""
import argparse,json,os,re,socket,struct,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'src'),str(ROOT/'gateware'),str(ROOT/'references/migen'),str(ROOT/'references/misoc'),str(ROOT/'references/litex')]
import yaml
from kasli_runtime_rtl import RuntimeRTL
from test_sampler_esphome import KasliFixture

HOST_MAC=bytes.fromhex('025343000002');DUT_MAC=bytes.fromhex('025343000001')
HOST_IP=socket.inet_aton('192.0.2.1');DUT_IP=socket.inet_aton('192.0.2.2')
def checksum(data):
 if len(data)%2:data+=b'\0'
 n=sum(struct.unpack('!%dH'%(len(data)//2),data));n=(n&65535)+(n>>16);n=(n&65535)+(n>>16)
 return (~n)&65535

def ethernet(kind,data):return (DUT_MAC+HOST_MAC+struct.pack('!H',kind)+data).ljust(60,b'\0')
def ipv4(proto,payload,bad=False):
 header=struct.pack('!BBHHHBBH4s4s',0x45,0,20+len(payload),1,0,64,proto,0,HOST_IP,DUT_IP)
 c=checksum(header)^(1 if bad else 0)
 return ethernet(0x800,header[:10]+struct.pack('!H',c)+header[12:]+payload)
def udp(payload=b'STAT',bad=False):return ipv4(17,struct.pack('!HHHH',32000,6053,8+len(payload),0)+payload,bad)
def tcp(seq,ack,flags,payload=b''):
 header=struct.pack('!HHIIBBHHH',32001,6054,seq,ack,5<<4,flags,4096,0,0)
 c=checksum(HOST_IP+DUT_IP+struct.pack('!BBH',0,6,len(header)+len(payload))+header+payload)
 header=header[:16]+struct.pack('!H',c)+header[18:]
 return ipv4(6,header+payload)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--binary',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 profile=yaml.safe_load((ROOT/'examples/fabric-kasli.yaml').read_text())
 model=RuntimeRTL();fixture=KasliFixture(model);proc=None
 report={'hardware_tested':False,'cpu':'host, not RV32','switch_tested':False,'mac_rtl_tested':False}
 start=time.monotonic()
 try:
  proc=subprocess.Popen([str(a.binary),str(fixture.port)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
  lines=[]
  while True:
   line=proc.stdout.readline();lines.append(line)
   if 'FRAME_PORT=' in line:port=int(line.split('=')[1]);break
   if proc.poll() is not None:raise AssertionError(''.join(lines))
  sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.connect(('127.0.0.1',port));sock.settimeout(1)
  def receive(proto=None,timeout=1):
   until=time.monotonic()+timeout
   while time.monotonic()<until:
    sock.settimeout(max(.001,until-time.monotonic()));frame=sock.recv(2048)
    if proto is None or frame[12:14]==b'\x08\x00' and frame[23]==proto:return frame
   raise AssertionError('no matching frame')
  arp=struct.pack('!HHBBH6s4s6s4s',1,0x800,6,4,1,HOST_MAC,HOST_IP,b'\0'*6,DUT_IP)
  sock.send(ethernet(0x806,arp));frame=receive()
  assert frame[12:14]==b'\x08\x06' and frame[20:22]==b'\x00\x02',frame.hex()
  report['arp']='PASS'
  sock.send(udp());reply=receive(17)
  assert checksum(reply[14:34])==0 and b'ok=1' in reply[42:] and b'seq=1' in reply[42:],reply.hex()
  report['udp_fabric_status']='PASS'
  sock.send(udp(b'WRIT'));sock.send(udp(b'STAT',True));sock.settimeout(.1)
  try:extra=sock.recv(2048);raise AssertionError('unexpected reply '+extra.hex())
  except socket.timeout:pass
  report['invalid_udp_and_checksum_rejected']='PASS'
  sock.send(tcp(100,0,2));syn=receive(6)
  their_seq=struct.unpack('!I',syn[38:42])[0]
  assert syn[47]&0x12==0x12 and struct.unpack('!I',syn[42:46])[0]==101,syn.hex()
  sock.send(tcp(101,their_seq+1,0x10));sock.send(tcp(101,their_seq+1,0x18,b'kasli-lwip'))
  until=time.monotonic()+1
  while True:
   echo=receive(6);header=(echo[46]>>4)*4
   payload=echo[34+header:14+struct.unpack('!H',echo[16:18])[0]]
   if payload:
    assert payload==b'kasli-lwip',payload
    sock.send(tcp(111,their_seq+1+len(payload),0x11));break
   assert time.monotonic()<until
  report['tcp_handshake_and_echo']='PASS'
  # Drain FIN/ACK and collect only UDP replies from the bounded offered burst.
  offered=32
  for _ in range(offered):sock.send(udp())
  found=[];until=time.monotonic()+15
  while len(found)<offered and time.monotonic()<until:
   try:frame=receive(17,until-time.monotonic())
   except socket.timeout:break
   if b'ok=1' in frame[42:]:found.append(int(re.search(rb'seq=(\d+)',frame[42:]).group(1)))
  assert len(found)==offered and len(set(found))==offered,(len(found),found)
  report['finite_burst']={'offered':offered,'received_unique':len(set(found)),'result':'PASS'}
  tail,_=proc.communicate(timeout=35);lines.append(tail)
  assert proc.returncode==0,''.join(lines)
  if 'ESPHome App.setup complete' in ''.join(lines):
   assert int(re.search(r'heartbeat=(\d+)',tail).group(1))>=1,tail
  assert len(model.operations)==4+1+offered,model.operations[-5:]
  assert all(op[1] is None for op in model.operations),'runtime wrote to fabric'
  report.update(result='PASS',fabric_rtl_transactions=len(model.operations),fabric_writes=0,wall_seconds=time.monotonic()-start,stdout=''.join(lines))
  sock.close()
 finally:
  if proc and proc.poll() is None:proc.kill();proc.wait()
  fixture.close();model.shutdown()
 a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
