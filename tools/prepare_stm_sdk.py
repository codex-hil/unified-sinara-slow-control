"""Fetch pinned upstream sources into disposable work/sdk, or verify them.

No package installation, firmware upload, or changes to shared SDKs.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--sdk', type=Path, default=ROOT/'work/sdk')
p.add_argument('--fetch', action='store_true')
a = p.parse_args()
manifest = json.loads((ROOT/'evidence/stm-runtime-sdk.json').read_text())
if a.fetch:
    for package in manifest['packages']:
        url = 'https://api.github.com/repos/'+package['repository']+'/tarball/'+package['revision']
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            prefix = archive.getmembers()[0].name+'/' + package['prefix']
            for entry in archive.getmembers():
                if not entry.isfile() or not entry.name.startswith(prefix):
                    continue
                relative = Path(entry.name[len(prefix):])
                if relative.is_absolute() or '..' in relative.parts:
                    raise ValueError('unsafe archive path')
                target = a.sdk/package['directory']/relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.extractfile(entry).read())
for path, digest in manifest['sha256'].items():
    actual = hashlib.sha256((a.sdk/path).read_bytes()).hexdigest()
    if actual != digest:
        raise SystemExit('SDK hash mismatch: '+path)
print('Pinned STM SDK source hashes verified')
