"""Bounded offline tests; no programming, physical ports or lab network."""
import json
import os
from pathlib import Path
import subprocess
import sys
import datetime

ROOT=Path(__file__).resolve().parents[1]
commands=[['python3','-m','unittest','discover','-s','tests','-v'],
          ['cargo','test','--manifest-path','firmware/stm-service/Cargo.toml'],
          ['cargo','test','--manifest-path','firmware/flash-serprog/Cargo.toml'],
          ['cargo','build','--example','stdio_simulator','--manifest-path','firmware/stm-service/Cargo.toml'],
          ['python3','tools/check_reference.py'],
          ['python3','tools/test_rust_wire.py']]
env=os.environ.copy();env['PYTHONPATH']=str(ROOT/'src')+os.pathsep+env.get('PYTHONPATH','')
results=[]
for i,command in enumerate(commands):
    log=ROOT/'evidence'/f'test-{i+1}.log'
    with log.open('w') as stream:
        try:
            code=subprocess.run([sys.executable if c=='python3' else c for c in command],cwd=ROOT,env=env,text=True,stdout=stream,stderr=subprocess.STDOUT,timeout=600).returncode
        except subprocess.TimeoutExpired:
            code=124
            stream.write('\nTIMEOUT after 600 seconds; partial output retained.\n')
        except FileNotFoundError as error:
            code=127
            stream.write(str(error)+'\n')
    results.append({'command':command,'exit_code':code,'log':str(log.relative_to(ROOT))})
    print(f'{code}: {" ".join(command)}',flush=True)
report={'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'hardware_tested':False,'results':results}
(ROOT/'evidence/test-results.json').write_text(json.dumps(report,indent=2)+'\n')
sys.exit(any(r['exit_code'] for r in results))
