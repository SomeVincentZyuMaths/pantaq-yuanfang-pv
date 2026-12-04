"""Render the horizontal release cover from existing PV art. Requires Pillow + NumPy.
Usage: python release_cover.py PROJECT OUTPUT.jpg
"""
from pathlib import Path
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

root, out = (Path(arg).resolve() for arg in sys.argv[1:])
if out.exists():
    raise FileExistsError(out)
w, h = 1920, 1080
fonts = root / 'local-assets/fonts'
art = Image.open(root / 'local-assets/v5/03.png').convert('RGB')
art = ImageOps.fit(art, (1080, h), Image.Resampling.LANCZOS)
rng = np.random.default_rng(541)
noise = rng.normal(0, .8, (h, w, 1))
x, y = np.meshgrid(np.arange(w), np.arange(h))
glow = np.exp(-((x - 410) / 800)**2 - ((y - 540) / 630)**2)[..., None]
base = np.array([16, 17, 21]) + glow*np.array([13, 7, 5]) + noise
img = Image.fromarray(np.uint8(np.clip(base, 0, 255)))
x0 = 840
edge = np.clip((np.arange(1080) - 3) / 475, 0, 1)
edge = edge*edge*(3 - 2*edge)
a = edge[None, :] * (1 - .23 * (np.abs(np.arange(h) - h/2)/(h/2))[:, None]**3)
img.paste(art, (x0, 0), Image.fromarray(np.uint8(a*255)))
d = ImageDraw.Draw(img)
mono = lambda size: ImageFont.truetype(str(fonts / 'RobotoMono-Regular.ttf'), size)
song = lambda size: ImageFont.truetype(str(fonts / 'LXGWWenKai-Medium.ttf'), size)
mi = lambda size: ImageFont.truetype(str(fonts / 'MiSans-Medium.ttf'), size)
gold='#dbba84'; ivory='#f5e9d5'; gray='#c6bcad'
d.line((117,136,790,136), fill='#695748', width=2)
d.ellipse((117,188,131,202), fill=gold)
d.text((157,195),'PANTA.Q  /  ALBUM PV',font=mono(26),fill=gold,anchor='lm')
d.text((118,305),'愿终聚',font=song(170),fill=ivory,anchor='lt',stroke_width=1)
d.text((113,484),'向远方',font=song(170),fill=ivory,anchor='lt',stroke_width=1)
d.text((126,710),'郭曲  ·  全专辑歌词与创作手记',font=mi(37),fill=gray,anchor='lm')
for j in range(100):
    u=j/99
    height=int(5+(27+37*np.exp(-((u-.37)/.24)**2))*abs(np.sin(33*u+.5)*(.62+.32*np.cos(112*u))))
    xx=123+6*j
    d.rectangle((xx,843-height,xx+3,843),fill='#b28c60' if j%4 else gold)
d.line((117,906,790,906), fill='#695748', width=2)
d.text((121,940),'月相手记',font=mi(26),fill=gray,anchor='lt')
d.text((789,942),'V5.4.1',font=mono(26),fill=gold,anchor='rt')
img.save(out, quality=95, subsampling=0, optimize=True)
