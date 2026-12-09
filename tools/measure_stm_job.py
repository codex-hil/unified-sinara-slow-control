"""Measure an actual child job, including failures; no SSH attendance records."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--id', required=True)
p.add_argument('--source-version', required=True)
p.add_argument('--activity-description', required=True)
p.add_argument('--report', type=Path, required=True)
p.add_argument('--log', type=Path)
p.add_argument('command', nargs=argparse.REMAINDER)
a = p.parse_args()
command = a.command[1:] if a.command[:1] == ['--'] else a.command
start = datetime.datetime.now(datetime.timezone.utc).isoformat()
t = time.monotonic()
if a.log:
    a.log.parent.mkdir(parents=True, exist_ok=True)
    with a.log.open('w') as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
else:
    result = subprocess.run(command)
usage = resource.getrusage(resource.RUSAGE_CHILDREN)
files = {}
for folder in ['firmware/stm-runtime', 'firmware/fabric_v2', 'tests', 'tools',
               'gateware', 'src', 'schemas', 'integrations/esphome/components/sinara_fpga']:
    for path in Path(folder).rglob('*'):
        if path.is_file() and (path.name=='Makefile' or path.suffix in {'.h', '.cpp', '.c', '.rs', '.ld', '.py', '.json', '.v'}):
            files[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
artifacts = {}
for folder in ['work/stm-runtime', 'work/linked-esphome']:
    for path in Path(folder).glob('*'):
        if path.suffix in {'.elf', '.bin', '.map'}:
            artifacts[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
a.report.parent.mkdir(parents=True, exist_ok=True)
a.report.write_text(json.dumps(dict(
    project='unified-sinara-slow-control', job_id=a.id, source_version=a.source_version,
    input_sha256=files, start=start,
    artifacts_sha256=artifacts,
    end=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    wall_seconds=time.monotonic()-t, cpu_hours=(usage.ru_utime+usage.ru_stime)/3600,
    peak_ram_kib=usage.ru_maxrss, exit_code=result.returncode, command=command,
    activity_description=a.activity_description, activity_category='research',
    log=str(a.log) if a.log else None,
    hardware_tested=False), indent=2)+'\n')
raise SystemExit(result.returncode)
