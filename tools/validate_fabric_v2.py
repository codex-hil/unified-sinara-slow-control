"""Offline generated RTL/family synthesis validation; run on approved worker."""
from pathlib import Path
import subprocess,sys,os
ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
OUT=ROOT/'work/fabric-v2'
BIN=Path('/srv/codex-hil-data/toolchains/gatemate/oss-cad-suite/bin')
def run(args,log):
    with (OUT/log).open('w') as f:
        rc=subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,timeout=300).returncode
    print(log,rc,flush=True)
    if log=='rtl-sim.log' and 'SCF6 GENERATED RTL PASS' not in (OUT/log).read_text():rc=1
    if rc:
        print((OUT/log).read_text()[-5000:]);sys.exit(rc)
subprocess.run([sys.executable,'tools/build_fabric_v2.py'],check=True)
run([str(BIN/'yosys'),'-Q','-T','-p',f'read_verilog {OUT}/core.v; hierarchy -top fabric_v2_core; proc; opt; check -assert; scc -expect 0; write_verilog -noattr {OUT}/normalized.v'],'normalize.log')
run([str(BIN/'iverilog'),'-g2012','-s','fabric_v2_tb','-o',str(OUT/'sim'),str(OUT/'normalized.v'),'tests/fabric_v2_tb.v'],'iverilog.log')
run([str(BIN/'vvp'),'-i',str(OUT/'sim')],'rtl-sim.log')
run([str(BIN/'iverilog'),'-g2012','-s','sampler_fabric_v2_tb','-o',str(OUT/'sampler-sim'),str(OUT/'normalized.v'),'tests/sampler_fabric_v2_tb.v'],'sampler-iverilog.log')
run([str(BIN/'vvp'),'-i',str(OUT/'sampler-sim')],'sampler-rtl-sim.log')
if 'SCF6 SAMPLER RTL PASS' not in (OUT/'sampler-rtl-sim.log').read_text():sys.exit(1)
if '--rtl-only' in sys.argv:sys.exit(0)
for family in ['ecp5','xc7']:
    synth='synth_ecp5' if family=='ecp5' else 'synth_xilinx -family xc7'
    # The exact same core.v is compiled for both architectures.
    run([str(BIN/'yosys'),'-p',f'read_verilog {OUT}/core.v; {synth} -top fabric_v2_core; check -assert; stat; write_json {OUT}/{family}-core.json'],family+'-core-synth.log')
    synth_top='fabric_v2_'+family
    run([str(BIN/'yosys'),'-p',f'read_verilog {OUT}/{family}.v; {synth} -top {synth_top}; check -assert; stat; write_json {OUT}/{family}-wrapper.json'],family+'-wrapper-synth.log')
print('SCF6 generated RTL + both families synthesis PASS (no P&R/HIL)',flush=True)
