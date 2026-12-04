"""120s Vertical Album Preview MV (1080x1920, 60fps, MiSans + Apple Music style spring-scrolling word-by-word lyrics)."""
import argparse
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import subprocess as sp

import av
import moderngl as gl
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / 'scripts' / 'preview_vertical_config.json').read_text('utf8'))
ALBUM = json.loads((ROOT / 'music' / 'album.json').read_text('utf8'))

W, H = CFG['width'], CFG['height']
FPS = CFG['fps']
SR = CFG['sampleRate']
SEG = CFG['segmentSec']
FADE = CFG['fadeSec']
DEST = ROOT / 'output' / 'preview'

FONTS_DIR = ROOT / 'local-assets' / 'fonts'
FONT_HEAVY = FONTS_DIR / 'MiSans-Heavy.ttf'
FONT_BOLD = FONTS_DIR / 'MiSans-Bold.ttf'
FONT_SEMIBOLD = FONTS_DIR / 'MiSans-Semibold.ttf'
FONT_MEDIUM = FONTS_DIR / 'MiSans-Medium.ttf'
FONT_MONO = FONTS_DIR / 'RobotoMono-Regular.ttf'
EMOJI_PATH = Path('C:/Windows/Fonts/seguiemj.ttf')


@lru_cache(maxsize=64)
def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size=size)


def is_emoji(ch: str) -> bool:
    cp = ord(ch)
    return (0x1F300 <= cp <= 0x1FAFF) or (0x2600 <= cp <= 0x27BF)


def strip_unsupported(text: str) -> str:
    if EMOJI_PATH.exists():
        return text
    return ''.join(ch for ch in text if not is_emoji(ch))


def measure_mixed(text: str, font_zh, font_en) -> float:
    emoji_font = load_font(EMOJI_PATH, font_zh.size) if EMOJI_PATH.exists() else None
    w = 0.0
    for ch in text:
        if is_emoji(ch) and emoji_font is not None:
            w += emoji_font.getlength(ch)
        elif ord(ch) < 128:
            w += font_en.getlength(ch)
        else:
            w += font_zh.getlength(ch)
    return w


def draw_mixed_text(draw: ImageDraw.ImageDraw, xy, text: str, font_zh, font_en=None, fill=(255, 255, 255, 255), anchor='lt'):
    x, y = xy
    if font_en is None:
        font_en = font_zh
    emoji_font = load_font(EMOJI_PATH, font_zh.size) if EMOJI_PATH.exists() else None
    segments = []
    for ch in text:
        if is_emoji(ch) and emoji_font is not None:
            f = emoji_font
        elif ord(ch) < 128:
            f = font_en
        else:
            f = font_zh
        if segments and segments[-1][0] is f:
            segments[-1][1] += ch
        else:
            segments.append([f, ch])

    total_w = sum(f.getlength(s) for f, s in segments)
    if anchor.startswith('m'):
        x -= total_w / 2.0
    elif anchor.startswith('r'):
        x -= total_w

    cur_x = x
    for f, s in segments:
        draw.text((cur_x, y), s, font=f, fill=fill, anchor='l' + anchor[1:])
        cur_x += f.getlength(s)
    return cur_x


@dataclass(frozen=True)
class WordSpan:
    start_ms: int
    end_ms: int
    char_start: int
    char_end: int
    text: str


@dataclass(frozen=True)
class LyricLine:
    start_ms: int
    end_ms: int
    text: str
    words: tuple[WordSpan, ...]


CREDIT_RE = re.compile(r'^(作词|作曲|编曲|混音|母带|制作|吉他|贝斯|鼓|键盘|和声|录音|监制|出品|联合|企划|宣传|统筹|文案|封面|鸣谢|弦乐|钢琴|小提琴|大提琴|指挥|人声|女声|男声|圆号|长号|小号|长笛|单簧管)\s*[:：]')


def parse_yrc(yrc_path: Path) -> list[LyricLine]:
    if not yrc_path.exists():
        return []
    lines = []
    for raw in yrc_path.read_text('utf8').splitlines():
        m = re.match(r'^\[(\d+),(\d+)\](.*)$', raw)
        if not m:
            continue
        body = m.group(3)
        tokens = re.findall(r'\((\d+),(\d+),\d+\)([^\(]*)', body)
        if not tokens:
            continue
        raw_text = ''.join(t[2] for t in tokens)
        full_text = raw_text.strip()
        if not full_text or CREDIT_RE.match(full_text):
            continue
        lead_spaces = len(raw_text) - len(raw_text.lstrip())
        spans = []
        pos = 0
        raw_pos = 0
        for s_ms, d_ms, ch in tokens:
            w_s = int(s_ms)
            w_e = w_s + max(1, int(d_ms))
            end_raw = raw_pos + len(ch)
            if end_raw <= lead_spaces:
                raw_pos = end_raw
                continue
            clipped = ch[max(0, lead_spaces - raw_pos):]
            raw_pos = end_raw
            if pos + len(clipped) > len(full_text):
                clipped = clipped[:max(0, len(full_text) - pos)]
            if not clipped:
                continue
            spans.append(WordSpan(w_s, w_e, pos, pos + len(clipped), clipped))
            pos += len(clipped)
        if spans:
            lines.append(LyricLine(spans[0].start_ms, spans[-1].end_ms, full_text, tuple(spans)))
    return sorted(lines, key=lambda l: l.start_ms)


def parse_lrc_credits(lrc_path: Path) -> list[str]:
    if not lrc_path.exists():
        return []
    out = []
    for raw in lrc_path.read_text('utf8').splitlines():
        raw = raw.strip()
        if raw.startswith('{'):
            try:
                obj = json.loads(raw)
                txt = ''.join(c.get('tx', '') for c in obj.get('c', [])).strip()
                if txt:
                    out.append(txt)
            except Exception:
                pass
    return out


def smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def unit_cos(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 0.5 - 0.5 * math.cos(math.pi * x)


def build_audio_and_analysis(work: Path, tracks: list[dict], cuts: list[dict]):
    n_tracks = len(tracks)
    seg_samples = round(SEG * SR)
    fade_samples = round(FADE * SR)
    half_fade = fade_samples // 2
    total_samples = n_tracks * seg_samples

    mix = np.zeros((total_samples, 2), dtype=np.float64)
    for i, (m, c) in enumerate(zip(tracks, cuts)):
        mp3 = ROOT / 'music' / f"{m['stem']}.mp3"
        a_start = c['start'] - (FADE / 2.0 if i > 0 else 0.0)
        a_dur = SEG + (FADE / 2.0 if i > 0 else 0.0) + (FADE / 2.0 if i < n_tracks - 1 else 0.0)
        pcm = sp.check_output([
            'ffmpeg', '-v', 'error', '-nostdin',
            '-ss', f'{a_start:.4f}', '-t', f'{a_dur:.4f}',
            '-i', str(mp3), '-ar', str(SR), '-ac', '2', '-f', 'f32le', 'pipe:1'
        ])
        arr = np.frombuffer(pcm, dtype=np.float32).reshape(-1, 2).astype(np.float64)
        dst_start = i * seg_samples - (half_fade if i > 0 else 0)
        n = min(len(arr), total_samples - dst_start)
        chunk = arr[:n].copy()
        if i > 0:
            w = np.sin(np.linspace(0.0, math.pi / 2.0, fade_samples))[:, None]
            k = min(fade_samples, len(chunk))
            chunk[:k] *= w[:k]
        if i < n_tracks - 1:
            w = np.cos(np.linspace(0.0, math.pi / 2.0, fade_samples))[:, None]
            k = min(fade_samples, len(chunk))
            chunk[-k:] *= w[:k]
        mix[dst_start:dst_start + n] += chunk

    peak = float(np.max(np.abs(mix)))
    if peak > 0.96:
        mix *= (0.96 / peak)

    pcm_path = work / 'preview.s24'
    pcm_i32 = np.clip(mix * 8388607.0, -8388608, 8388607).astype('<i4')
    b = pcm_i32.view(np.uint8).reshape(-1, 2, 4)[:, :, :3].tobytes()
    pcm_path.write_bytes(b)

    audio_m4a = work / 'audio.m4a'
    sp.run([
        'ffmpeg', '-v', 'error', '-nostdin', '-y',
        '-f', 's24le', '-ar', str(SR), '-ac', '2', '-i', str(pcm_path),
        '-c:a', 'aac', '-b:a', '256k', '-movie_timescale', str(SR), '-movflags', '+faststart',
        str(audio_m4a)
    ], check=True)
    pcm_path.unlink()

    total_frames = round(n_tracks * SEG * FPS)
    mono = mix.mean(axis=1)
    energies = np.zeros(total_frames, dtype=np.float32)
    bands = np.zeros((total_frames, 24), dtype=np.float32)
    fft_n = 2048
    hann = np.hanning(fft_n)
    freqs = np.fft.rfftfreq(fft_n, 1.0 / SR)
    edges = np.geomspace(50.0, 11000.0, 25)
    band_masks = [(freqs >= edges[k]) & (freqs < edges[k + 1]) for k in range(24)]

    for f in range(total_frames):
        center = round((f + 0.5) * SR / FPS)
        lo = max(0, center - fft_n // 2)
        hi = lo + fft_n
        if hi > len(mono):
            hi = len(mono)
            lo = max(0, hi - fft_n)
        seg = mono[lo:hi]
        if len(seg) < fft_n:
            seg = np.pad(seg, (0, fft_n - len(seg)))
        energies[f] = float(np.sqrt(np.mean(seg * seg)))
        spec = np.abs(np.fft.rfft(seg * hann))
        for k, mask in enumerate(band_masks):
            if np.any(mask):
                bands[f, k] = float(np.mean(spec[mask]))

    energies = np.clip(energies / (np.percentile(energies, 95) + 1e-6), 0.0, 1.3)
    b_scale = np.percentile(bands, 97, axis=0) + 1e-6
    bands = np.clip(np.log1p(bands / b_scale * 4.0) / math.log(5.0), 0.0, 1.0)
    for f in range(1, total_frames):
        energies[f] = 0.72 * energies[f - 1] + 0.28 * energies[f]
        bands[f] = 0.65 * bands[f - 1] + 0.35 * bands[f]

    return audio_m4a, energies, bands


def write_chapters(work: Path, tracks: list[dict]) -> Path:
    parts = [
        ';FFMETADATA1',
        f'title={CFG["title"]}',
        f'album={ALBUM["album"]}',
        f'artist={ALBUM["artist"]}',
        'comment=非官方视觉习作 / MiSans Apple Music 风格竖屏试听预览 / 1080x1920 60fps'
    ]
    seg_samples = round(SEG * SR)
    for i, m in enumerate(tracks):
        parts += [
            '[CHAPTER]',
            f'TIMEBASE=1/{SR}',
            f'START={i * seg_samples}',
            f'END={(i + 1) * seg_samples}',
            f'title={i + 1:02d} · {m["name"]}'
        ]
    p = work / 'chapters.ffmeta'
    p.write_text('\n'.join(parts) + '\n', 'utf8')
    return p


def make_cover_assets(cover_path: Path):
    raw = Image.open(cover_path).convert('RGB')
    bg = raw.resize((H, H), Image.Resampling.LANCZOS)
    bg = bg.crop(((H - W) // 2, 0, (H - W) // 2 + W, H))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=60))
    arr = np.asarray(bg, dtype=np.float32) * 0.26
    yy, xx = np.mgrid[0:H, 0:W]
    nx = (xx - W * 0.50) / (W * 0.65)
    ny = (yy - H * 0.35) / (H * 0.60)
    vig = np.clip(1.14 - 0.52 * (nx * nx + ny * ny), 0.22, 1.0)[..., None]
    bg_dark = np.clip(arr * vig, 0, 255).astype(np.uint8)

    card_sz = 580
    card = raw.resize((card_sz, card_sz), Image.Resampling.LANCZOS).convert('RGBA')
    mask = Image.new('L', (card_sz, card_sz), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, card_sz - 1, card_sz - 1), radius=34, fill=255)
    card.putalpha(mask)
    border = Image.new('RGBA', (card_sz, card_sz), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border)
    bd.rounded_rectangle((1, 1, card_sz - 2, card_sz - 2), radius=34, outline=(255, 255, 255, 52), width=2)
    card = Image.alpha_composite(card, border)
    return bg_dark, card


def build_top_rail_layers(tracks: list[dict], cuts: list[dict]):
    rail_h = 60
    left, right, top, bar_h = 64, W - 64, 34, 10
    rw = right - left
    pitch = rw / len(tracks)

    wash = Image.new('RGBA', (W, rail_h), (0, 0, 0, 0))
    ink = Image.new('RGBA', (W, rail_h), (0, 0, 0, 0))
    dw, di = ImageDraw.Draw(wash), ImageDraw.Draw(ink)

    for i, c in enumerate(cuts):
        col = tuple(c['color'])
        x0 = round(left + i * pitch) + 3
        x1 = round(left + (i + 1) * pitch) - 3
        dw.rounded_rectangle((x0, top, x1, top + bar_h), radius=5, fill=(*col, 62))
        di.rounded_rectangle((x0, top, x1, top + bar_h), radius=5, fill=(*col, 248))

    return wash, ink, left, rw, rail_h


def build_track_header_layer(idx: int, m: dict, cut: dict) -> Image.Image:
    """Clean Apple Music inspired vertical header using MiSans + RobotoMono."""
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = tuple(cut['color'])

    f_top = load_font(FONT_MEDIUM, 22)
    f_mono = load_font(FONT_MONO, 22)
    f_sub = load_font(FONT_SEMIBOLD, 24)
    f_artist = load_font(FONT_MEDIUM, 28)

    short_title = strip_unsupported(m['name'])
    draw_mixed_text(d, (66, 86), f"{idx + 1:02d} / {len(ALBUM['tracks']):02d}  ·  {short_title}", f_top, f_top, fill=(238, 242, 248, 215), anchor='lt')
    d.text((W - 66, 86), f"《{ALBUM['album']}》2025", font=f_top, fill=(210, 216, 228, 160), anchor='rt')

    # Centered metadata below cover (y=170..750) and spectrum (y=776..840)
    cx = W // 2
    sub_str = f"TRACK {idx + 1:02d}  ·  {cut['subtitle']}"
    draw_mixed_text(d, (cx, 876), sub_str, f_sub, f_mono, fill=(*col, 242), anchor='mm')

    title = strip_unsupported(m['name'])
    title_size = 70 if len(title) <= 8 else (58 if len(title) <= 13 else 48)
    f_title = load_font(FONT_HEAVY, title_size)
    draw_mixed_text(d, (cx, 948), title, f_title, f_title, fill=(255, 255, 255, 255), anchor='mm')

    artists_str = '   ×   '.join(m['artists'])
    d.text((cx, 1018), artists_str, font=f_artist, fill=(215, 222, 235, 210), anchor='mm')

    d.line((140, 1064, W - 140, 1064), fill=(255, 255, 255, 28), width=1)
    return img


def wrap_lyric_line(text: str, font_zh, max_w: int) -> list[tuple[int, int, str]]:
    if measure_mixed(text, font_zh, font_zh) <= max_w:
        return [(0, len(text), text)]
    mid = len(text) // 2
    best = mid
    best_dist = 999
    for idx, ch in enumerate(text):
        if ch in ' ，,、' and abs(idx - mid) < best_dist:
            best_dist = abs(idx - mid)
            best = idx + 1
    if best_dist > 5:
        best = mid
    r1 = text[:best].rstrip()
    r2 = text[best:].lstrip()
    r2_offset = len(text) - len(text[best:].lstrip())
    return [(0, len(r1), r1), (r2_offset, r2_offset + len(r2), r2)]


class LyricScroller:
    """Computes Apple Music style smooth vertical scroll offset + per-line visual states."""
    STAGE_W = W
    STAGE_H = 720
    FOCUS_Y = 230  # Active line vertical anchor inside stage
    LINE_GAP = 38

    def __init__(self, lines: list[LyricLine]):
        self.lines = lines
        self.f_active = load_font(FONT_BOLD, 60)
        self.f_other = load_font(FONT_SEMIBOLD, 46)
        self.max_w = W - 136  # 944px
        self.rows_active = [wrap_lyric_line(l.text, self.f_active, self.max_w) for l in lines]
        self.heights = [len(rows) * 76 + self.LINE_GAP for rows in self.rows_active]
        # Cumulative Y center of each line in virtual scroll space
        self.y_pos = []
        acc = 0.0
        for h in self.heights:
            self.y_pos.append(acc + h * 0.5)
            acc += h

    def active_index(self, source_ms: float) -> tuple[int, float]:
        """Return (current_idx, scroll_progress) where scroll animates smoothly over 420ms before/at line onset."""
        if not self.lines:
            return -1, 0.0
        # Find latest line whose start_ms - 260 <= source_ms
        idx = 0
        for i, l in enumerate(self.lines):
            if source_ms >= l.start_ms - 260:
                idx = i
            else:
                break
        if source_ms < self.lines[0].start_ms - 260:
            return 0, float(self.y_pos[0])

        # Smooth spring-like glide from prev line y to current line y over 420ms
        cur_start = self.lines[idx].start_ms - 260
        if idx > 0 and source_ms < cur_start + 420:
            t = ease_out_cubic((source_ms - cur_start) / 420.0)
            scroll_y = self.y_pos[idx - 1] * (1.0 - t) + self.y_pos[idx] * t
        else:
            scroll_y = self.y_pos[idx]
        return idx, scroll_y


def render_apple_lyrics(
    scroller: LyricScroller,
    credits: list[str],
    source_ms: float,
    accent: tuple[int, int, int],
    alpha_scale: float = 1.0,
) -> Image.Image:
    """Render smooth-scrolling Apple Music style word-by-word karaoke lyrics."""
    img = Image.new('RGBA', (LyricScroller.STAGE_W, LyricScroller.STAGE_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = W // 2

    if not scroller.lines:
        f_inst = load_font(FONT_BOLD, 38)
        f_cred = load_font(FONT_MEDIUM, 28)
        d.text((cx, 120), "〔 纯音乐 · INSTRUMENTAL 〕", font=f_inst, fill=(*accent, round(242 * alpha_scale)), anchor='mt')
        y = 200
        for row in credits[:8]:
            d.text((cx, y), row, font=f_cred, fill=(228, 234, 246, round(195 * alpha_scale)), anchor='mt')
            y += 46
        return img

    active_idx, scroll_y = scroller.active_index(source_ms)
    f_main = scroller.f_active

    # Render visible window of lines [active_idx - 2 .. active_idx + 4]
    for i in range(max(0, active_idx - 2), min(len(scroller.lines), active_idx + 5)):
        line = scroller.lines[i]
        rows = scroller.rows_active[i]
        block_h = len(rows) * 76
        # Staggered vertical position relative to focus point
        center_y = LyricScroller.FOCUS_Y + (scroller.y_pos[i] - scroll_y)
        top_y = center_y - block_h * 0.5

        if top_y + block_h < -20 or top_y > LyricScroller.STAGE_H + 20:
            continue

        # Vertical edge fade mask (top & bottom smooth dissolve)
        edge_alpha = 1.0
        if center_y < 140:
            edge_alpha = smoothstep((center_y - 20) / 120.0)
        elif center_y > LyricScroller.STAGE_H - 140:
            edge_alpha = smoothstep((LyricScroller.STAGE_H - 20 - center_y) / 120.0)

        # Line emphasis: active line is bright & crisp, past/future lines gracefully recede
        is_active = (i == active_idx and source_ms >= line.start_ms - 260)
        dist_lines = abs(i - active_idx)
        base_alpha = alpha_scale * edge_alpha
        if not is_active:
            dim = 0.42 if dist_lines == 1 else (0.22 if dist_lines == 2 else 0.12)
            # Smooth transition when upcoming line is about to become active
            if i == active_idx + 1 and line.start_ms - source_ms < 400:
                dim = dim + (0.9 - dim) * smoothstep((400 - (line.start_ms - source_ms)) / 400.0)
            col_dim = (210, 220, 238, round(255 * base_alpha * dim))
            y_row = top_y
            for _, _, r_text in rows:
                draw_mixed_text(d, (cx, y_row), r_text, scroller.f_other, scroller.f_other, fill=col_dim, anchor='mt')
                y_row += 64
            continue

        # Active line: word-by-word Apple Music float + glow + warm highlight + underline
        past_chars = 0
        live_word = None
        live_frac = 0.0
        for w in line.words:
            if source_ms < w.start_ms:
                break
            if source_ms < w.end_ms:
                live_word = w
                eff_dur = min(w.end_ms - w.start_ms, 1400)
                live_frac = max(0.0, min(1.0, (source_ms - w.start_ms) / max(1, eff_dur)))
                break
            past_chars = w.char_end

        col_past = (255, 255, 255, round(252 * base_alpha))
        col_live = (255, 214, 102, round(255 * base_alpha))
        col_glow = (*accent, round(125 * base_alpha))
        col_wait = (198, 210, 232, round(128 * base_alpha))

        y_row = top_y
        for r_lo, r_hi, r_text in rows:
            row_w = measure_mixed(r_text, f_main, f_main)
            cur_x = cx - row_w / 2.0
            for idx_in_row, ch in enumerate(r_text):
                g_idx = r_lo + idx_in_row
                adv = f_main.getlength(ch)
                if live_word is not None and live_word.char_start <= g_idx < live_word.char_end:
                    # Gentle Apple Music float lift (-5px peak)
                    lift = -5.0 * math.sin(math.pi * min(1.0, live_frac * 1.15))
                    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                        d.text((cur_x + dx, y_row + lift + dy), ch, font=f_main, fill=col_glow, anchor='lt')
                    d.text((cur_x, y_row + lift), ch, font=f_main, fill=col_live, anchor='lt')
                    ul_y = y_row + 68
                    d.rounded_rectangle((cur_x, ul_y, cur_x + adv * max(0.28, live_frac), ul_y + 5), radius=2, fill=(*accent, round(250 * base_alpha)))
                elif g_idx < past_chars:
                    d.text((cur_x, y_row), ch, font=f_main, fill=col_past, anchor='lt')
                    d.rectangle((cur_x, y_row + 69, cur_x + adv, y_row + 72), fill=(*accent, round(95 * base_alpha)))
                else:
                    d.text((cur_x, y_row), ch, font=f_main, fill=col_wait, anchor='lt')
                cur_x += adv
            y_row += 78

    return img


BG_VERT = '''#version 330
out vec2 uv;
void main() {
    vec2 q = vec2(gl_VertexID & 1, gl_VertexID >> 1);
    uv = q;
    gl_Position = vec4(2.0 * q.x - 1.0, 2.0 * q.y - 1.0, 0.0, 1.0);
}'''

BG_FRAG = '''#version 330
uniform sampler2D bgTex;
uniform float timeSec;
uniform float energy;
uniform vec3 accent;
uniform int trackIdx;
in vec2 uv;
out vec4 fragColor;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main() {
    vec2 p = (uv - 0.5) * (0.94 - 0.015 * sin(timeSec * 0.18)) + 0.5;
    p += vec2(0.010 * sin(timeSec * 0.13), 0.008 * cos(timeSec * 0.11));
    vec3 col = texture(bgTex, vec2(p.x, 1.0 - p.y)).rgb;
    col = mix(col, vec3(dot(col, vec3(0.299, 0.587, 0.114))) * accent * 1.45, 0.36);

    // Breathing radial glow behind cover card (top-center around y=0.76 in GL)
    vec2 cCenter = vec2(0.50, 0.76);
    vec2 diff = (uv - cCenter) * vec2(1.0, 1.7778);
    float dist = length(diff);
    float glow = exp(-dist * 2.9) * (0.18 + 0.24 * energy);
    col += accent * glow;

    // Soft ambient bloom behind scrolling lyric stage
    vec2 lDiff = (uv - vec2(0.50, 0.25)) * vec2(1.0, 1.7778);
    float lDist = length(lDiff);
    float angle = atan(lDiff.y, lDiff.x);
    float ray = 0.5 + 0.5 * sin(angle * (3.0 + float(trackIdx % 4)) + timeSec * 0.35 + float(trackIdx));
    col += accent * exp(-lDist * 2.4) * (0.04 + 0.06 * ray + 0.06 * energy);

    vec2 drift = (trackIdx == 8) ? vec2(sin(timeSec * 0.6) * 0.2, timeSec * 0.45) : vec2(timeSec * 0.14, -timeSec * 0.09);
    vec2 grid = uv * vec2(36.0, 64.0) + drift;
    vec2 gid = floor(grid);
    vec2 gfrac = fract(grid) - 0.5;
    float rnd = hash21(gid + float(trackIdx) * 7.13);
    if (rnd > 0.935) {
        float star = smoothstep(0.20, 0.0, length(gfrac)) * (0.35 + 0.65 * sin(timeSec * 2.2 + rnd * 40.0));
        col += mix(vec3(0.95, 0.92, 0.85), accent, 0.45) * star * 0.45;
    }

    fragColor = vec4(col, 1.0);
}'''

QUAD_FRAG = '''#version 330
uniform sampler2D tex;
uniform float alpha;
in vec2 uv;
out vec4 fragColor;
void main() {
    vec4 c = texture(tex, vec2(uv.x, 1.0 - uv.y));
    fragColor = vec4(c.rgb, c.a * alpha);
}'''


def open_encoder(path: Path):
    cont = av.open(str(path), mode='w')
    for codec_name in ('h264_nvenc', 'libx264'):
        try:
            stream = cont.add_stream(codec_name, rate=FPS)
            stream.width = W
            stream.height = H
            stream.pix_fmt = 'yuv420p'
            stream.time_base = Fraction(1, FPS)
            if codec_name == 'h264_nvenc':
                stream.options = {'preset': 'p5', 'cq': '19', 'rc': 'vbr', 'bf': '2'}
            else:
                stream.options = {'preset': 'medium', 'crf': '18'}
            return cont, stream, codec_name
        except Exception:
            cont.close()
            cont = av.open(str(path), mode='w')
    raise RuntimeError('No H264 encoder available')


def verify_and_board(movie: Path, tracks: list[dict]):
    data = json.loads(sp.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(movie)]))
    v = next(s for s in data['streams'] if s['codec_type'] == 'video')
    a = next(s for s in data['streams'] if s['codec_type'] == 'audio')
    expected_frames = round(len(tracks) * SEG * FPS)
    assert (v['width'], v['height'], v['pix_fmt'], v['codec_name']) == (W, H, 'yuv420p', 'h264')
    assert int(v['nb_frames']) == expected_frames, (v['nb_frames'], expected_frames)
    assert a['codec_name'] == 'aac' and a['channels'] == 2 and int(a['sample_rate']) == SR
    sp.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(movie), '-map', '0:v:0', '-map', '0:a:0', '-f', 'null', '-'], check=True)

    cols, rows = 6, 2
    cw, ch = 260, 490
    board = Image.new('RGB', (cols * cw, rows * ch), (18, 20, 28))
    d = ImageDraw.Draw(board)
    f_cap = load_font(FONT_MEDIUM, 18)
    with av.open(str(movie)) as cont:
        for i, m in enumerate(tracks):
            sec = i * SEG + 5.0
            cont.seek(round(sec * 1_000_000))
            frame = next(cont.decode(video=0))
            rgb = frame.to_ndarray(format='rgb24')
            thumb = Image.fromarray(rgb).resize((240, 427), Image.Resampling.LANCZOS)
            bx = (i % cols) * cw + 10
            by = (i // cols) * ch + 10
            board.paste(thumb, (bx, by))
            cap = strip_unsupported(f"{i + 1:02d} · {m['name']}")
            draw_mixed_text(d, (bx + 120, by + 455), cap, f_cap, f_cap, fill=(238, 236, 228), anchor='mm')
    board_path = DEST / CFG['boardName']
    board.save(board_path, quality=92)
    print('Saved board:', board_path, flush=True)


def main(work: Path):
    work.mkdir(parents=True, exist_ok=True)
    DEST.mkdir(parents=True, exist_ok=True)
    tracks = ALBUM['tracks']
    cuts = CFG['cuts']
    assert len(tracks) == len(cuts) == 12

    print('Mixing 120s audio & analyzing spectrum...', flush=True)
    audio_m4a, energies, bands = build_audio_and_analysis(work, tracks, cuts)
    chapters = write_chapters(work, tracks)

    bg_dark, cover_card = make_cover_assets(ROOT / ALBUM['cover']['file'])
    wash_img, ink_img, rail_left, rail_w, rail_h = build_top_rail_layers(tracks, cuts)

    track_scrollers = []
    track_credits = []
    track_headers = []
    for i, (m, c) in enumerate(zip(tracks, cuts)):
        track_scrollers.append(LyricScroller(parse_yrc(ROOT / 'lyric' / f"{m['stem']}.yrc")))
        track_credits.append(parse_lrc_credits(ROOT / 'lyric' / f"{m['stem']}.lrc"))
        track_headers.append(build_track_header_layer(i, m, c))

    ctx = gl.create_standalone_context(require=330)
    bg_prog = ctx.program(vertex_shader=BG_VERT, fragment_shader=BG_FRAG)
    bg_vao = ctx.vertex_array(bg_prog, [])
    quad_prog = ctx.program(vertex_shader=BG_VERT, fragment_shader=QUAD_FRAG)
    quad_vao = ctx.vertex_array(quad_prog, [])

    bg_tex = ctx.texture((W, H), 3, bg_dark.tobytes())
    bg_tex.filter = (gl.LINEAR, gl.LINEAR)
    cover_tex = ctx.texture(cover_card.size, 4, cover_card.tobytes())
    cover_tex.filter = (gl.LINEAR, gl.LINEAR)
    hdr_tex = ctx.texture((W, H), 4)
    hdr_tex.filter = (gl.LINEAR, gl.LINEAR)
    lyr_tex = ctx.texture((LyricScroller.STAGE_W, LyricScroller.STAGE_H), 4)
    lyr_tex.filter = (gl.LINEAR, gl.LINEAR)
    rail_tex = ctx.texture((W, rail_h), 4)
    rail_tex.filter = (gl.LINEAR, gl.LINEAR)
    spec_tex = ctx.texture((720, 64), 4)
    spec_tex.filter = (gl.LINEAR, gl.LINEAR)

    fbo_tex = ctx.texture((W, H), 3)
    fbo = ctx.framebuffer(color_attachments=[fbo_tex])

    raw_mp4 = work / 'picture.mp4'
    out_cont, stream, codec_name = open_encoder(raw_mp4)
    print(f'Rendering {round(len(tracks) * SEG * FPS)} frames @ {W}x{H} {FPS}fps using {codec_name}...', flush=True)

    seg_frames = round(SEG * FPS)
    half_fade_frames = round(FADE * FPS / 2.0)
    total_frames = len(tracks) * seg_frames
    spec_img = Image.new('RGBA', (720, 64), (0, 0, 0, 0))

    with out_cont:
        for i, (m, c) in enumerate(zip(tracks, cuts)):
            hdr_tex.write(track_headers[i].tobytes())
            accent = tuple(c['color'])
            accent_f = (accent[0] / 255.0, accent[1] / 255.0, accent[2] / 255.0)
            a_f = i * seg_frames
            b_f = (i + 1) * seg_frames

            for n in range(a_f, b_f):
                local_t = (n - a_f) / FPS
                source_ms = (c['start'] + local_t) * 1000.0
                global_t = n / FPS
                en = float(energies[n])

                ui_alpha = 1.0
                if i > 0 and n - a_f < half_fade_frames:
                    ui_alpha = unit_cos((n - a_f) / max(1, half_fade_frames))
                elif i < len(tracks) - 1 and b_f - n <= half_fade_frames:
                    ui_alpha = unit_cos((b_f - n) / max(1, half_fade_frames))

                lyr_img = render_apple_lyrics(track_scrollers[i], track_credits[i], source_ms, accent, ui_alpha)
                lyr_tex.write(lyr_img.tobytes())

                spec_img.paste((0, 0, 0, 0), (0, 0, 720, 64))
                sd = ImageDraw.Draw(spec_img)
                b_vals = bands[n]
                for k in range(24):
                    bh = max(4, round(float(b_vals[k]) * 48))
                    alpha_b = round((100 + 140 * float(b_vals[k])) * ui_alpha)
                    xr = 360 + k * 14 + 4
                    xl = 360 - (k + 1) * 14 - 4
                    sd.rounded_rectangle((xr, 32 - bh // 2, xr + 6, 32 + bh // 2), radius=3, fill=(*accent, alpha_b))
                    sd.rounded_rectangle((xl, 32 - bh // 2, xl + 6, 32 + bh // 2), radius=3, fill=(*accent, alpha_b))
                spec_tex.write(spec_img.tobytes())

                front_x = round(rail_left + rail_w * (n / total_frames))
                rail_comp = wash_img.copy()
                if front_x > 0:
                    rail_comp.paste(ink_img.crop((0, 0, min(W, front_x), rail_h)), (0, 0))
                rail_tex.write(rail_comp.tobytes())

                fbo.use()
                ctx.viewport = (0, 0, W, H)
                ctx.disable(gl.BLEND)
                bg_tex.use(0)
                bg_prog['bgTex'].value = 0
                bg_prog['timeSec'].value = global_t
                bg_prog['energy'].value = en
                bg_prog['accent'].value = accent_f
                bg_prog['trackIdx'].value = i
                bg_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                ctx.enable(gl.BLEND)
                ctx.blend_func = (gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA)

                # Cover card (580x580 at y=168..748)
                scale = 1.0 + 0.014 * en
                cw = round(580 * scale)
                cx0 = (W - cw) // 2
                cy0 = 168 - (cw - 580) // 2
                ctx.viewport = (cx0, H - cy0 - cw, cw, cw)
                cover_tex.use(1)
                quad_prog['tex'].value = 1
                quad_prog['alpha'].value = 1.0
                quad_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                ctx.viewport = (0, 0, W, H)
                hdr_tex.use(2)
                quad_prog['tex'].value = 2
                quad_prog['alpha'].value = ui_alpha
                quad_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                # Spectrum bars at y=774..838
                ctx.viewport = (180, H - 838, 720, 64)
                spec_tex.use(3)
                quad_prog['tex'].value = 3
                quad_prog['alpha'].value = 1.0
                quad_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                # Apple Music scrolling lyric stage (y=1085..1805)
                ctx.viewport = (0, H - 1805, LyricScroller.STAGE_W, LyricScroller.STAGE_H)
                lyr_tex.use(4)
                quad_prog['tex'].value = 4
                quad_prog['alpha'].value = 1.0
                quad_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                ctx.viewport = (0, H - rail_h, W, rail_h)
                rail_tex.use(5)
                quad_prog['tex'].value = 5
                quad_prog['alpha'].value = 1.0
                quad_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                rgb_bytes = fbo.read(components=3, alignment=1)
                rgb_arr = np.frombuffer(rgb_bytes, dtype=np.uint8).reshape(H, W, 3)[::-1].copy()
                vframe = av.VideoFrame.from_ndarray(rgb_arr, format='rgb24').reformat(format='yuv420p')
                vframe.pts = n
                vframe.time_base = Fraction(1, FPS)
                if n % seg_frames == 0:
                    vframe.pict_type = av.video.frame.PictureType.I
                for pkt in stream.encode(vframe):
                    out_cont.mux(pkt)

            print(f"  Rendered {i + 1:02d}/12: {m['name']} ({b_f}/{total_frames} frames)", flush=True)

        for pkt in stream.encode():
            out_cont.mux(pkt)

    ctx.release()
    final_mp4 = DEST / CFG['outputName']
    sp.run([
        'ffmpeg', '-y', '-v', 'error',
        '-i', str(raw_mp4), '-i', str(audio_m4a),
        '-f', 'ffmetadata', '-i', str(chapters),
        '-map', '0:v', '-map', '1:a', '-map_metadata', '2', '-map_chapters', '2',
        '-c:v', 'copy', '-c:a', 'copy',
        '-movie_timescale', str(SR), '-movflags', '+faststart',
        str(final_mp4)
    ], check=True)
    verify_and_board(final_mp4, tracks)
    print('Done:', final_mp4, flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--work', type=Path, required=True)
    main(p.parse_args().work)
