#!/usr/bin/env python3
"""Encode the rendered scene as the full-color animation embedded by GitHub."""
import argparse
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--frames', type=Path,
                    default=Path(os.environ.get('PROFILE_RENDER_DIR', ROOT / 'build/frames')))
args = parser.parse_args()
missing = [f'{i:04d}.png' for i in range(288) if not (args.frames / f'{i:04d}.png').is_file()]
if missing:
    parser.error('Render all 288 frames first. Missing: ' + ', '.join(missing))

target = ROOT / 'assets/field-header.webp'
temporary = target.with_name('field-header.pending.webp')
subprocess.run([
    'ffmpeg', '-hide_banner', '-loglevel', 'warning', '-y',
    '-framerate', '24', '-start_number', '0', '-i', str(args.frames / '%04d.png'),
    '-frames:v', '288', '-c:v', 'libwebp_anim', '-quality', '100',
    '-compression_level', '6', '-loop', '0', '-an', str(temporary),
], check=True)
temporary.replace(target)
print(f'Encoded {target.name}: {target.stat().st_size / 1024 / 1024:.2f} MiB')

