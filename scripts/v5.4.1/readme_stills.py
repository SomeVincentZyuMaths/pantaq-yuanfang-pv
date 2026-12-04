"""Build README images from the final P2. Needs Python/Pillow, and ffmpeg on PATH.
Usage: python readme_stills.py PROJECT EMPTY_OUTPUT_DIRECTORY
"""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFont

root, dest = map(lambda s: Path(s).resolve(), sys.argv[1:])
assert dest.is_dir() and not any(dest.iterdir()), 'Use an empty output directory'
local = root / 'output/v5.4.1'
(video,) = local.glob('P2*.mp4')
book = json.loads((root / 'output/v5.3/审片参考/逐句与分页时间表.json').read_text('utf-8-sig'))
tracks = sorted(json.loads((root / 'music/album.json').read_text('utf-8-sig'))['tracks'], key=lambda t: t['no'])
fonts = root / 'local-assets/fonts'
mono = ImageFont.truetype(str(fonts / 'RobotoMono-Regular.ttf'), 18)
body = ImageFont.truetype(str(fonts / 'MiSans-Medium.ttf'), 24)

def take(at):
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-nostdin', '-ss', f'{at:.6f}', '-i', str(video),
                                   '-map', '0:v:0', '-an', '-frames:v', '1', '-vf', 'scale=360:640:flags=lanczos',
                                   '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1'])
    return Image.frombytes('RGB', (360, 640), raw)

def choose(row, track):
    """Find a full page and, for vocal tracks, a concurrently displayed lyric."""
    intervals = [(p['start'] + .7, p['end'] - .5) for p in row['pages'] if p['complete'] and p['end'] > p['start'] + 2]
    assert intervals, track['name']
    target = intervals[0][0] + min(9, (intervals[0][1] - intervals[0][0])/2)
    yrc = root / 'lyric' / (track['stem'] + '.yrc')
    candidates = []
    if yrc.is_file():
        for line in yrc.read_text('utf-8-sig').splitlines():
            match = re.match(r'^\[(\d+),(\d+)\]', line)
            if not match:
                continue
            words = re.sub(r'\(\d+,\d+,\d+\)', '', line[match.end():]).strip()
            if not 5 <= len(words) <= 24 or re.search('[:：]', words):
                continue
            start, dur = (int(x) / 1000 for x in match.groups())
            at = start + min(dur * .55, 3)
            if dur >= 1 and any(lo <= at <= hi for lo, hi in intervals):
                candidates.append(at)
    return min(candidates, key=lambda p: abs(p-target)) if candidates else target

assert len(book) == len(tracks) == 12
for group in range(4):
    plate = Image.new('RGB', (1128, 726), '#191a1d')
    draw = ImageDraw.Draw(plate)
    for i in range(3):
        row, track = book[group*3+i], tracks[group*3+i]
        assert row['no'] == track['no']
        at = row['sample_start']/48000 + choose(row, track)
        x = 12 + i*372
        plate.paste(take(at), (x, 12))
        sec = int(at)
        title = track['name'].replace('🥶','')
        draw.text((x+4, 660), title, font=body, fill='#f2e6d6')
        draw.text((x+4, 694), f'{track["no"]:02}  /  {sec//60:02}:{sec%60:02}', font=mono, fill='#cbad80')
        print(track['no'], title, f'{at:.3f}')
    plate.save(dest / f'p2-tracks-{group*3+1:02}-{group*3+3:02}.jpg', quality=90, subsampling=0, optimize=True)

cover = Image.open(local / 'cover-v5.4.1.jpg').convert('RGB')
cover.thumbnail((1440, 810), Image.Resampling.LANCZOS)
cover.save(dest / 'cover-preview.jpg', quality=89, subsampling=0, optimize=True)
shutil.copyfile(local / '审片参考/P2-大封面与手记频谱对照.jpg', dest / 'p2-layout-comparison.jpg')
