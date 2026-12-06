#!/usr/bin/env python3
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
from fetch_engine import fetch

ROOT = Path(__file__).resolve().parents[1]
VERSION = '1.3.0'

def make_icon(destination, cache):
    iconset = cache / 'AppIcon.iconset'
    iconset.mkdir(parents=True, exist_ok=True)
    source = ROOT / 'assets/AppIcon.png'
    for points in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            pixels = points * scale
            suffix = '@2x' if scale == 2 else ''
            name = iconset / ('icon_%dx%d%s.png' % (points, points, suffix))
            subprocess.run(['/usr/bin/sips', '-z', str(pixels), str(pixels), str(source), '--out', str(name)],
                check=True, stdout=subprocess.DEVNULL)
    subprocess.run(['/usr/bin/iconutil', '-c', 'icns', str(iconset), '-o', str(destination)], check=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'dist/MacDPI TR.app')
    parser.add_argument('--engine', type=Path)
    args = parser.parse_args()
    engine = args.engine or fetch()
    meta = json.loads((ROOT / 'vendor/engine.json').read_text())
    if hashlib.sha256(engine.read_bytes()).hexdigest() != meta['binary_sha256']:
        raise RuntimeError('Engine integrity check failed')
    output = args.output.resolve()
    if output.suffix != '.app':
        raise ValueError('--output must end in .app')
    output.parent.mkdir(parents=True, exist_ok=True)
    cache = ROOT / '.build/swift-cache'
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='macdpi-build-', dir=output.parent) as directory:
        app = Path(directory) / output.name
        resources = app / 'Contents/Resources'
        macos = app / 'Contents/MacOS'
        resources.mkdir(parents=True)
        macos.mkdir()
        for name in ('controller.py', 'diagnostics.py', 'localization.py'):
            shutil.copy2(ROOT / 'src' / name, resources / name)
        shutil.copy2(ROOT / 'assets/Localization.json', resources / 'Localization.json')
        shutil.copy2(engine, resources / 'spoofdpi')
        shutil.copy2(ROOT / 'vendor/SPOOFDPI-LICENSE.txt', resources / 'SPOOFDPI-LICENSE.txt')
        shutil.copy2(ROOT / 'LICENSE', resources / 'WRAPPER-LICENSE.txt')
        make_icon(resources / 'AppIcon.icns', cache)
        info = {
            'CFBundleName': 'MacDPI TR', 'CFBundleDisplayName': 'MacDPI TR',
            'CFBundleIdentifier': 'dev.macdpi.tr', 'CFBundleVersion': '4',
            'CFBundleShortVersionString': VERSION, 'CFBundlePackageType': 'APPL',
            'CFBundleExecutable': 'MacDPI-TR', 'LSMinimumSystemVersion': '13.0',
            'NSHighResolutionCapable': True,
            'CFBundleIconFile': 'AppIcon',
            'CFBundleDevelopmentRegion': 'en', 'CFBundleLocalizations': ['en', 'tr'],
            'NSHumanReadableCopyright': 'MacDPI TR wrapper: MIT. SpoofDPI: Apache-2.0.'
        }
        (app / 'Contents/Info.plist').write_bytes(plistlib.dumps(info))
        subprocess.run(['/usr/bin/swiftc', *[str(ROOT / 'src' / name) for name in ('Localization.swift', 'ConnectionState.swift', 'App.swift', 'main.swift')],
            '-O', '-target', 'arm64-apple-macosx13.0', '-module-cache-path', str(cache), '-framework', 'Cocoa',
            '-o', str(macos / 'MacDPI-TR')], check=True)
        subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(app)], check=True)
        subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(app)], check=True)
        # Replace only this build product, after a complete successful build.
        if output.exists():
            shutil.rmtree(output)
        shutil.move(str(app), output)
    print(output)

if __name__ == '__main__':
    main()
