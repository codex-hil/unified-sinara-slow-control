"""Generate identical portable core and logical family wrappers; no board pinout."""
from pathlib import Path
import sys,hashlib,json
ROOT=Path(__file__).resolve().parents[1]
for p in ['gateware','work/upstream-stm/deps/misoc','references/misoc','references/migen','references/litex']:
    sys.path.insert(0,str(ROOT/p))
from migen.fhdl import verilog
from fabric_v2 import StaticFabricV2
from fabric_v2_wrappers import STMStaticV2,KasliStaticV2
out=Path(sys.argv[1] if len(sys.argv)>1 else ROOT/'work/fabric-v2')
out.mkdir(parents=True,exist_ok=True)
manifest={}
for target,make in [('core',StaticFabricV2),('ecp5',STMStaticV2),('xc7',KasliStaticV2)]:
    d=make(depth=16);f=d if target=='core' else d.fabric;b=f.bus
    io=set(f.inputs+d.outputs+d.oes+[f.trigger_external,f.ready,f.interlock_ok,
        b.adr,b.dat_w,b.dat_r,b.we,b.cyc,b.stb,b.ack,b.err,b.sel])
    if target=='core':io.update([f.pad_ready,f.quiescent])
    if target=='ecp5':io.update([d.apply,d.apply_error,d.directions.sck,d.directions.mosi,d.directions.latch])
    path=out/(target+'.v')
    path.write_text(str(verilog.convert(d,ios=io,name='fabric_v2_'+target)))
    manifest[target]=hashlib.sha256(path.read_bytes()).hexdigest()
manifest.update(abi='0x00020000',hardware_tested=False,physical_pinout=None,programming_ready=False)
(out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps(manifest))
