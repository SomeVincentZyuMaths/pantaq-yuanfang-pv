"""Build karaoke-free SubRip subtitles from the same YRC and timing as the PV."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from fractions import Fraction

TOKEN = re.compile(r'\((\d+),(\d+),\d+\)([^()]*)')
ROW = re.compile(r'^\[\d+,\d+\]')
CREDIT = re.compile(r'^(?:作词|作曲|编曲|制作人?|混音|母带|录音|钢琴|吉他|圆号|长号|制作统筹|贝斯|鼓|和声|弦乐|小提琴|人声编辑)\s*[:：]')


def data(path):
    return json.loads(path.read_text('utf-8-sig'))


def lyrics(path):
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text('utf-8-sig').splitlines():
        if not ROW.match(line):
            continue
        tokens = TOKEN.findall(line)
        text = ''.join(s for _, _, s in tokens).strip()
        if not text:
            continue
        glyphs = []
        for ms, dur, s in tokens:
            for i, c in enumerate(s):
                if not c.isspace():
                    a = (int(ms) + Fraction(int(dur)*i, len(s))) / 1000
                    b = (int(ms) + Fraction(int(dur)*(i+1), len(s))) / 1000
                    glyphs.append((c, a, b))
        if glyphs:
            rows.append((text, glyphs))
    return rows


def chapters(file, tracks):
    meta = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_chapters','-show_format','-of','json',str(file)]))
    ch = meta['chapters']
    if len(ch) != len(tracks):
        raise ValueError(f'{file}: expected {len(tracks)} chapters')
    spans = []
    for row, tr in zip(ch, tracks, strict=True):
        expected = f'{tr["no"]:02d} · {tr["name"]}'
        if row.get('tags', {}).get('title') != expected:
            raise ValueError(f'Unexpected chapter, expected {expected}: {row}')
        tick = Fraction(row['time_base'])
        spans.append((row['start']*tick,row['end']*tick))
    if spans[0][0] != 0 or any(a[1] != b[0] for a,b in zip(spans,spans[1:])):
        raise ValueError(f'Non-contiguous chapters in {file}')
    if abs(spans[-1][1] - Fraction(meta['format']['duration'])) > Fraction(1,100):
        raise ValueError(f'Unexpected film duration in {file}')
    return spans


def sampler(rows, phrases, cut, length):
    glyphs = [g for _, line in rows for g in line]
    source = ''.join(c for c, _, _ in glyphs)
    matched = []
    last = 0
    for phrase in phrases:
        text = ''.join(c for row in phrase for c in row if not c.isspace())
        pos = source.find(text, last)
        while pos != -1 and not cut-Fraction(1,2) <= glyphs[pos][1] < cut+length:
            pos = source.find(text, pos+1)
        if pos == -1 or (matched and pos != last):
            raise ValueError(f'Cannot match the displayed sampler phrase: {phrase}')
        last = pos+len(text)
        matched.append((glyphs[pos][1]-cut, glyphs[last-1][2]-cut, '\n'.join(phrase)))
    for bare_a, bare_b, text in matched:
        yield bare_a, bare_b, text


def line_cues(rows):
    cues = []
    for text, glyphs in rows:
        if CREDIT.match(text):
            continue
        start, end = glyphs[0][1], glyphs[-1][2]
        widths = [b-a for _,a,b in glyphs]
        # Provider sometimes spreads one tag line evenly over a long instrumental break.
        # Keep the line readable without leaving it hanging over the entire break.
        if end-start >= 19 and max(widths) > Fraction(21,10) and max(widths)-min(widths) < Fraction(5,100):
            end = start+6
        cues.append((start,end,text))
    return sorted(cues,key=lambda x:x[0])


def segment(cues, start, end, lead):
    length = end-start
    for index, (a,b,text) in enumerate(cues):
        stop = min(length, b+Fraction(32,100), cues[index+1][0]-lead if index+1 < len(cues) else length)
        begin = max(Fraction(0),a-lead)
        if stop > begin:
            yield start+begin,start+stop,text


def stamp(ms):
    seconds, part = divmod(ms,1000)
    minutes, seconds = divmod(seconds,60)
    hours, minutes = divmod(minutes,60)
    return f'{hours:02}:{minutes:02}:{seconds:02},{part:03}'


def encode(cues, total):
    output = []
    last = 0
    for a,b,text in cues:
        a,b = round(a*1000),round(b*1000)
        if a == b:
            continue
        if not last <= a < b <= round(total*1000):
            raise ValueError(f'Overlapping or out of range: {a} {b} {text}')
        output.append(f'{len(output)+1}\n{stamp(a)} --> {stamp(b)}\n{text}')
        last = b
    return len(output), '\n\n'.join(output)+'\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2])
    parser.add_argument('--p1',type=Path)
    parser.add_argument('--p2',type=Path)
    parser.add_argument('--out',type=Path,help='Defaults to ROOT/subtitles')
    args = parser.parse_args()
    root = args.root.resolve()
    files = []
    for name, override in [('P1',args.p1),('P2',args.p2)]:
        if override:
            files.append(override)
        else:
            media = root/'output/v5.4.1'
            candidates = list(media.glob(f'{name}-愿终聚向远方-*.mp4')) or list(media.glob(f'{name}-*.mp4'))
            if len(candidates) != 1:
                parser.error(f'Cannot find a single {name} MP4; pass --{name.lower()} explicitly')
            files.append(candidates[0])
    tracks = sorted(data(root/'music/album.json')['tracks'],key=lambda t:t['no'])
    cuts = data(root/'scripts/preview_vertical_config.json')['cuts']
    pages = data(root/'scripts/vertical_v3_pages.json')
    spans = [chapters(f,tracks) for f in files]
    one,two = [],[]
    for tr,cut,page,p1,p2 in zip(tracks,cuts,pages,*spans,strict=True):
        if tr['no'] != cut['no'] or tr['no'] != page['id'] or p1[1]-p1[0] != 10:
            raise ValueError(f'Unexpected sampler config for {tr["name"]}')
        rows = lyrics(root/'lyric'/(tr['stem']+'.yrc'))
        phrases = page.get('phrases',[])
        if phrases and not rows:
            raise FileNotFoundError(f'Missing vocal YRC for {tr["name"]}')
        short = list(sampler(rows,phrases,Fraction(str(cut['start'])),p1[1]-p1[0]))
        one.extend(segment(short,*p1,Fraction(75,1000)))
        two.extend(segment(line_cues(rows),*p2,Fraction(55,1000)))
    dest = args.out or root/'subtitles'
    dest.mkdir(parents=True,exist_ok=True)
    for filename, cues, times in [('P1-preview-v5.4.1.srt',one,spans[0]),('P2-full-album-v5.4.1.srt',two,spans[1])]:
        count, text = encode(cues,times[-1][1])
        (dest/filename).write_text(text,encoding='utf-8',newline='\n')
        print(f'{filename}: {count} cues')


if __name__ == '__main__':
    main()
