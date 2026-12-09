"""Build/link STM runtime and run regressions on an authorized compute worker."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--sdk', required=True)
p.add_argument('--toolchain', required=True, help='Absolute arm-none-eabi- prefix')
p.add_argument('--source-version', required=True)
a = p.parse_args()
jobs = [
    ('sdk', [sys.executable, 'tools/prepare_stm_sdk.py', '--sdk', a.sdk]),
    ('link', ['make', '-C', 'firmware/stm-runtime', 'SDK='+a.sdk,
              'TOOLCHAIN='+a.toolchain, '-j4']),
    ('regression', [sys.executable, 'tools/test_all.py']),
]
results = {}
for name, command in jobs:
    result = subprocess.run([
        sys.executable, 'tools/measure_stm_job.py', '--id', 'stm-v11-'+name,
        '--source-version', a.source_version,
        '--activity-description', 'STM v1.1 '+name,
        '--report', 'evidence/stm-runtime-'+name+'-job.json',
        '--log', 'evidence/stm-runtime-'+name+'.log', '--', *command], cwd=ROOT)
    results[name] = result.returncode
    print(name, result.returncode, flush=True)
# Continue independent regressions after a build failure; report every failure.
(ROOT/'evidence/stm-runtime-validation.json').write_text(json.dumps({
    'results': results, 'hardware_tested': False, 'synthesis': 'NOT_RUN',
    'place_and_route': 'NOT_RUN', 'hil': 'NOT_RUN'}, indent=2)+'\n')
raise SystemExit(any(results.values()))
