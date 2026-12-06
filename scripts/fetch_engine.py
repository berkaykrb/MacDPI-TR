#!/usr/bin/env python3
"""Fetch the pinned official engine; verify before extracting any bytes."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]

def fetch():
    metadata = json.loads((ROOT / 'vendor/engine.json').read_text())
    destination = ROOT / 'vendor/spoofdpi'
    if destination.exists() and hashlib.sha256(destination.read_bytes()).hexdigest() == metadata['binary_sha256']:
        return destination
    request = urllib.request.Request(metadata['url'], headers={'User-Agent': 'MacDPI-TR-build'})
    with urllib.request.urlopen(request, timeout=60) as response:
        archive = response.read(30 * 1024 * 1024)
    if hashlib.sha256(archive).hexdigest() != metadata['archive_sha256']:
        raise RuntimeError('Official archive SHA-256 mismatch')
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:gz') as tar:
        member = next(m for m in tar.getmembers() if Path(m.name).name == 'spoofdpi' and m.isfile())
        data = tar.extractfile(member).read()
    if hashlib.sha256(data).hexdigest() != metadata['binary_sha256']:
        raise RuntimeError('Engine SHA-256 mismatch')
    temporary = destination.with_suffix('.tmp')
    temporary.write_bytes(data)
    temporary.chmod(0o755)
    temporary.replace(destination)
    return destination

if __name__ == '__main__':
    print(fetch())
