"""Bounded isolated regression with real process-tree accounting; no hardware."""
import datetime,hashlib,json,os,resource,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    out=ROOT/'evidence/task4-job';out.mkdir(parents=True,exist_ok=True)
    files={}
    for directory in ('src','tests','tools','gateware','firmware','integrations','examples','schemas','references'):
        for p in (ROOT/directory).rglob('*'):
            if p.is_file() and not any(k in p.parts for k in ('__pycache__','.git','target','.esphome')):
                files[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
    (out/'inputs.json').write_text(json.dumps(files,sort_keys=True,indent=2)+'\n')
    start=datetime.datetime.now(datetime.timezone.utc).isoformat();clock=time.monotonic()
    before=resource.getrusage(resource.RUSAGE_CHILDREN)
    command=sys.argv[1:];error=None
    with (out/'run.log').open('w') as log:
        try:result=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=900);code=result.returncode
        except (OSError,subprocess.TimeoutExpired) as e:code=1;error=str(e)
    usage=resource.getrusage(resource.RUSAGE_CHILDREN)
    report=dict(project='unified-sinara-slow-control',job_id='task4-20261209',
        activity_description='Task4 shared ESPHome adapters offline software regression',activity_category='research',
        host=os.uname().nodename,command=command,start=start,end=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        wall_seconds=time.monotonic()-clock,cpu_hours=((usage.ru_utime-before.ru_utime)+(usage.ru_stime-before.ru_stime))/3600,
        peak_child_ram_kib=usage.ru_maxrss,exit_code=code,error=error,hardware_tested=False,
        inputs_sha256=hashlib.sha256((out/'inputs.json').read_bytes()).hexdigest())
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));return code
if __name__=='__main__':raise SystemExit(main())
