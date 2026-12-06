#!/usr/bin/env python3
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
environment = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', str(ROOT / 'tests'), '-p', 'test_*.py', '-v'], env=environment, check=True)
cache = ROOT / '.build/swift-cache'
cache.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT / '.build', prefix='state-tests-') as directory:
    directory = Path(directory)
    shutil.copy2(ROOT / 'tests/StateTests.swift', directory / 'main.swift')
    subprocess.run(['/usr/bin/swiftc', str(ROOT / 'src/Localization.swift'), str(ROOT / 'src/ConnectionState.swift'), str(directory / 'main.swift'),
        '-module-cache-path', str(cache), '-o', str(directory / 'state-tests')], check=True)
    subprocess.run([str(directory / 'state-tests'), str(ROOT / 'assets/Localization.json')], check=True)
