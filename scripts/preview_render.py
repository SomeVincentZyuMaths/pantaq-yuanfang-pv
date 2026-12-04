"""120s Album Preview MV (12 tracks x 10s, 1080p60, word-by-word YRC karaoke highlight)."""
import argparse
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import subprocess as sp
import sys

import av
import moderngl as gl
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / 'scripts' / 'preview_config.json').read_text('utf8'))
ALBUM = json.loads((ROOT / 'music' / 'album.json').read_text('utf8'))

W, H = CFG['width'], CFG['height']
FPS = CFG['fps']
SR = CFG['sampleRate']
SEG = CFG['segmentSec']
FADE = CFG['fadeSec']
DEST = ROOT / 'output' / 'preview'

WENKAI_PATH = ROOT / 'local-assets' / 'fonts' / 'LXGWWenKai-Medium.ttf'
MASHAN_PATH = ROOT / 'local-assets' / 'fonts' / 'MaShanZheng-Regular.ttf'
EMOJI_PATH = Path('C:/Windows/Fonts/seguiemj.ttf')


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size=size)


def is_emoji(ch: str) -> bool:
    cp = ord(ch)
    return (0x1F300 <= cp <= 0x1FAFF) or (0x2600 <= cp <= 0x27BF)


def strip_unsupported(text: str, font: ImageFont.FreeTypeFont) -> str:
    # Remove emoji if no emoji font is available to avoid tofu boxes
    if EMOJI_PATH.exists():
        return text
    return ''.join(ch for ch in text if not is_emoji(ch))


def draw_mixed_text(draw: ImageDraw.ImageDraw, xy, text: str, font_zh, font_en=None, fill=(255, 255, 255, 255), anchor='lt'):
    """Draw text with fallback for emoji/latin so no tofu box ever appears."""
    x, y = xy
    if font_en is None:
        font_en = font_zh
    emoji_font = load_font(EMOJI_PATH, font_zh.size) if EMOJI_PATH.exists() else None
    # Measure total width if anchor starts with 'm' or 'r'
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
        x -= total_w / 2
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
        line_start = int(m.group(1))
        line_dur = int(m.group(2))
        body = m.group(3)
        tokens = re.findall(r'\((\d+),(\d+),\d+\)([^\(]*)', body)
        if not tokens:
            continue
        full_text = ''.join(t[2] for t in tokens).strip()
        if not full_text or CREDIT_RE.match(full_text):
            continue
        # Rebuild spans matching stripped text indices
        raw_text = ''.join(t[2] for t in tokens)
        lead_spaces = len(raw_text) - len(raw_text.lstrip())
        spans = []
        pos = 0
        raw_pos = 0
        for s_ms, d_ms, ch in tokens:
            w_s = int(s_ms)
            w_e = w_s + max(1, int(d_ms))
            end_raw = raw_pos + len(ch)
            # Clip leading whitespace before stripped text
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


def unit_cos(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 0.5 - 0.5 * math.cos(math.pi * x)


def build_audio_and_analysis(work: Path, tracks: list[dict], cuts: list[dict]):
    """Mix 12 x 10s segments with 0.75s equal-power crossfade and return per-frame energy + spectrum."""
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

    # Peak normalize safely if needed
    peak = float(np.max(np.abs(mix)))
    if peak > 0.96:
        mix *= (0.96 / peak)

    pcm_path = work / 'preview.s24'
    pcm_i32 = np.clip(mix * 8388607.0, -8388608, 8388607).astype('<i4')
    # Pack 24-bit little-endian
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

    # Compute per-frame RMS energy and 32-band spectrum
    total_frames = round(n_tracks * SEG * FPS)
    mono = mix.mean(axis=1)
    energies = np.zeros(total_frames, dtype=np.float32)
    bands = np.zeros((total_frames, 32), dtype=np.float32)
    fft_n = 2048
    hann = np.hanning(fft_n)
    freqs = np.fft.rfftfreq(fft_n, 1.0 / SR)
    edges = np.geomspace(45.0, 12000.0, 33)
    band_masks = [(freqs >= edges[k]) & (freqs < edges[k + 1]) for k in range(32)]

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

    # Normalize & smooth temporally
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
        'comment=非官方视觉习作 / 十二曲两分钟试听预览 / 1080p60'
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
    # Blurred dark cosmos background
    bg = raw.resize((W, W), Image.Resampling.LANCZOS)
    bg = bg.crop((0, (W - H) // 2, W, (W - H) // 2 + H))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=46))
    arr = np.asarray(bg, dtype=np.float32) * 0.28
    # Vignette
    yy, xx = np.mgrid[0:H, 0:W]
    nx = (xx - W * 0.48) / (W * 0.65)
    ny = (yy - H * 0.50) / (H * 0.65)
    vig = np.clip(1.15 - 0.55 * (nx * nx + ny * ny), 0.25, 1.0)[..., None]
    bg_dark = np.clip(arr * vig, 0, 255).astype(np.uint8)

    # Rounded square cover card (620x620)
    card_sz = 620
    card = raw.resize((card_sz, card_sz), Image.Resampling.LANCZOS).convert('RGBA')
    mask = Image.new('L', (card_sz, card_sz), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, card_sz - 1, card_sz - 1), radius=28, fill=255)
    card.putalpha(mask)
    # Subtle inner border
    border = Image.new('RGBA', (card_sz, card_sz), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border)
    bd.rounded_rectangle((1, 1, card_sz - 2, card_sz - 2), radius=28, outline=(255, 244, 224, 58), width=2)
    card = Image.alpha_composite(card, border)
    return bg_dark, card


def build_top_rail_layers(tracks: list[dict], cuts: list[dict]):
    """Pre-render wash & ink layers for the 12-track top progress rail."""
    rail_h = 84
    left, right, top, bar_h = 56, W - 56, 26, 12
    rw = right - left
    pitch = rw / len(tracks)
    f_label = load_font(WENKAI_PATH, 19)

    wash = Image.new('RGBA', (W, rail_h), (0, 0, 0, 0))
    ink = Image.new('RGBA', (W, rail_h), (0, 0, 0, 0))
    dw, di = ImageDraw.Draw(wash), ImageDraw.Draw(ink)

    for i, (m, c) in enumerate(zip(tracks, cuts)):
        col = tuple(c['color'])
        x0 = round(left + i * pitch) + 3
        x1 = round(left + (i + 1) * pitch) - 3
        dw.rounded_rectangle((x0, top, x1, top + bar_h), radius=5, fill=(*col, 62))
        di.rounded_rectangle((x0, top, x1, top + bar_h), radius=5, fill=(*col, 245))

        label = f"{i + 1:02d} {m['name']}"
        label = strip_unsupported(label, f_label)
        # Truncate cleanly if wider than slot
        max_tw = (x1 - x0) - 8
        while f_label.getlength(label) > max_tw and len(label) > 4:
            label = label[:-2] + '…'
        dw.text((x0 + 3, top + bar_h + 7), label, font=f_label, fill=(210, 218, 232, 130), anchor='lt')
        di.text((x0 + 3, top + bar_h + 7), label, font=f_label, fill=(255, 246, 226, 245), anchor='lt')

    return wash, ink, left, rw, rail_h


def build_track_header_layer(idx: int, m: dict, cut: dict) -> Image.Image:
    """Pre-render static track header (album badge, track no/subtitle, big title, artist credits)."""
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = tuple(cut['color'])

    f_badge = load_font(WENKAI_PATH, 22)
    f_sub = load_font(WENKAI_PATH, 24)
    f_artist = load_font(WENKAI_PATH, 28)

    # Top-right album tag
    d.text((W - 64, 108), f"Panta.Q 郭曲 ·《{ALBUM['album']}》2025", font=f_badge, fill=(224, 228, 238, 165), anchor='rt')

    # Right column starts at x = 830
    rx = 830
    # Track index dot + subtitle
    d.ellipse((rx, 242, rx + 12, 254), fill=(*col, 245))
    d.text((rx + 24, 248), f"TRACK {idx + 1:02d} / {len(ALBUM['tracks']):02d}   ·   {cut['subtitle']}", font=f_sub, fill=(*col, 235), anchor='lm')

    # Main Title: MaShanZheng for CJK, WenKai for Latin/Emoji
    title = strip_unsupported(m['name'], f_artist)
    has_cjk = any('\u4e00' <= ch <= '\u9fff' for ch in title)
    title_size = 76 if len(title) <= 8 else (64 if len(title) <= 13 else 54)
    f_title_zh = load_font(MASHAN_PATH if has_cjk else WENKAI_PATH, title_size)
    f_title_en = load_font(WENKAI_PATH, round(title_size * 0.88))
    draw_mixed_text(d, (rx, 336), title, f_title_zh, f_title_en, fill=(252, 248, 238, 252), anchor='lm')

    # Artist credits
    artists_str = '   ◆   '.join(m['artists'])
    d.line((rx, 404, rx + 42, 404), fill=(*col, 210), width=2)
    d.text((rx + 56, 404), artists_str, font=f_artist, fill=(214, 220, 232, 215), anchor='lm')

    # Subtle divider above lyric stage
    d.line((rx, 488, W - 80, 488), fill=(255, 255, 255, 28), width=1)
    return img


def wrap_lyric_line(line: LyricLine, font_zh, font_en, max_w: int) -> list[tuple[int, int, str]]:
    """Split a LyricLine into visual rows [(char_lo, char_hi, row_text), ...] without exceeding max_w."""
    text = line.text
    if font_zh.getlength(text) <= max_w:
        return [(0, len(text), text)]
    # Split near middle or at space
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


def render_karaoke_overlay(
    lines: list[LyricLine],
    credits: list[str],
    source_ms: float,
    accent: tuple[int, int, int],
    alpha_scale: float = 1.0,
) -> Image.Image:
    """Render word-by-word karaoke highlight + next line preview, or instrumental credits."""
    img = Image.new('RGBA', (W, 480), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rx = 830
    max_w = W - 80 - rx  # ~1010 px

    if not lines:
        # Instrumental track: show elegant emblem + credits
        f_inst = load_font(WENKAI_PATH, 38)
        f_cred = load_font(WENKAI_PATH, 24)
        d.text((rx, 54), "〔 纯音乐 · Instrumental 〕", font=f_inst, fill=(*accent, round(240 * alpha_scale)), anchor='lt')
        y = 124
        for row in credits[:7]:
            d.text((rx, y), row, font=f_cred, fill=(224, 230, 242, round(190 * alpha_scale)), anchor='lt')
            y += 38
        return img

    # Find active line (or most recently finished within 900ms, or upcoming within 260ms)
    active_idx = -1
    for i, l in enumerate(lines):
        if l.start_ms - 240 <= source_ms <= l.end_ms + 850:
            active_idx = i
            # Prefer next line if it already started
            if i + 1 < len(lines) and source_ms >= lines[i + 1].start_ms - 180:
                continue
            break

    if active_idx < 0:
        # Check if between lines: show upcoming line gently
        starts = [l.start_ms for l in lines]
        nxt = bisect_right(starts, source_ms)
        if nxt < len(lines) and lines[nxt].start_ms - source_ms < 2500:
            f_next = load_font(WENKAI_PATH, 36)
            d.text((rx, 70), lines[nxt].text, font=f_next, fill=(184, 196, 218, round(130 * alpha_scale)), anchor='lt')
        return img

    cur = lines[active_idx]
    f_main = load_font(WENKAI_PATH, 50)
    f_next = load_font(WENKAI_PATH, 32)
    rows = wrap_lyric_line(cur, f_main, f_main, max_w)

    # Determine word-by-word highlight state at source_ms
    # Compute active word and fraction
    past_chars = 0
    live_word = None
    live_frac = 0.0
    for w in cur.words:
        if source_ms < w.start_ms:
            break
        if source_ms < w.end_ms:
            live_word = w
            # Clamp overly long sustained tail so glow feels responsive
            eff_dur = min(w.end_ms - w.start_ms, 1400)
            live_frac = max(0.0, min(1.0, (source_ms - w.start_ms) / max(1, eff_dur)))
            break
        past_chars = w.char_end

    # Fade in/out envelope
    fade_in = smoothstep((source_ms - (cur.start_ms - 240)) / 180.0)
    next_start = lines[active_idx + 1].start_ms - 180 if active_idx + 1 < len(lines) else cur.end_ms + 850
    fade_out = 1.0 - smoothstep((source_ms - (min(cur.end_ms + 650, next_start) - 180)) / 180.0)
    env = alpha_scale * fade_in * fade_out

    # Colors: Past (warm ivory), Live (luminous gold-orange), Wait (misty slate)
    col_past = (248, 245, 236, round(245 * env))
    col_live = (255, 206, 92, round(255 * env))
    col_glow = (255, 148, 56, round(110 * env))
    col_wait = (176, 188, 210, round(140 * env))

    y_row = 46
    for r_lo, r_hi, r_text in rows:
        cur_x = float(rx)
        # Render character-by-character / span-by-span for exact pixel alignment
        # Walk each character in row
        for idx_in_row, ch in enumerate(r_text):
            g_idx = r_lo + idx_in_row
            adv = f_main.getlength(ch)
            if live_word is not None and live_word.char_start <= g_idx < live_word.char_end:
                # Active singing/speaking word: subtle glow + gold-orange highlight + progress underline
                for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                    d.text((cur_x + dx, y_row + dy), ch, font=f_main, fill=col_glow, anchor='lt')
                d.text((cur_x, y_row), ch, font=f_main, fill=col_live, anchor='lt')
                # Underline beneath active character
                ul_y = y_row + 58
                d.rounded_rectangle((cur_x, ul_y, cur_x + adv * max(0.25, live_frac), ul_y + 4), radius=2, fill=(*accent, round(245 * env)))
            elif g_idx < past_chars:
                d.text((cur_x, y_row), ch, font=f_main, fill=col_past, anchor='lt')
                # Subtle completed underline
                d.rectangle((cur_x, y_row + 59, cur_x + adv, y_row + 61), fill=(*accent, round(85 * env)))
            else:
                d.text((cur_x, y_row), ch, font=f_main, fill=col_wait, anchor='lt')
            cur_x += adv
        y_row += 76

    # Next line preview
    if active_idx + 1 < len(lines):
        nxt = lines[active_idx + 1]
        if nxt.start_ms - source_ms < 5000:
            nxt_y = y_row + 20
            d.text((rx, nxt_y), nxt.text, font=f_next, fill=(182, 194, 216, round(115 * env)), anchor='lt')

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
    // Gentle Ken Burns drift on blurred oil-painting cosmos
    vec2 p = (uv - 0.5) * (0.94 - 0.015 * sin(timeSec * 0.18)) + 0.5;
    p += vec2(0.012 * sin(timeSec * 0.13), 0.008 * cos(timeSec * 0.11));
    vec3 col = texture(bgTex, vec2(p.x, 1.0 - p.y)).rgb;
    // Per-track subtle color grading so every song carries its own mood
    col = mix(col, vec3(dot(col, vec3(0.299, 0.587, 0.114))) * accent * 1.45, 0.36);

    // Breathing radial glow behind cover art (left side around x=0.25, y=0.50)
    vec2 cCenter = vec2(0.245, 0.50);
    vec2 diff = (uv - cCenter) * vec2(1.7778, 1.0);
    float dist = length(diff);
    float glow = exp(-dist * 3.1) * (0.16 + 0.24 * energy);
    col += accent * glow;

    // Right-side atmospheric motif unique per track
    vec2 rDiff = (uv - vec2(0.76, 0.54)) * vec2(1.7778, 1.0);
    float rDist = length(rDiff);
    float angle = atan(rDiff.y, rDiff.x);
    float ray = 0.5 + 0.5 * sin(angle * (3.0 + float(trackIdx % 4)) + timeSec * 0.4 + float(trackIdx));
    col += accent * exp(-rDist * 2.2) * (0.06 + 0.08 * ray + 0.09 * energy);

    // Subtle drifting starlight / snow (track 8="我觉得冷") / comet dust
    vec2 drift = (trackIdx == 8) ? vec2(sin(timeSec * 0.6) * 0.2, timeSec * 0.45) : vec2(timeSec * 0.16, -timeSec * 0.08);
    vec2 grid = uv * vec2(64.0, 36.0) + drift;
    vec2 gid = floor(grid);
    vec2 gfrac = fract(grid) - 0.5;
    float rnd = hash21(gid + float(trackIdx) * 7.13);
    if (rnd > 0.935) {
        float star = smoothstep(0.20, 0.0, length(gfrac)) * (0.35 + 0.65 * sin(timeSec * 2.2 + rnd * 40.0));
        col += mix(vec3(0.95, 0.92, 0.85), accent, 0.45) * star * 0.48;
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
            # Trigger codec open test with dummy? av opens on first encode
            return cont, stream, codec_name
        except Exception:
            cont.close()
            cont = av.open(str(path), mode='w')
    raise RuntimeError('No H264 encoder available')


def verify_and_board(movie: Path, tracks: list[dict], work: Path):
    data = json.loads(sp.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(movie)]))
    v = next(s for s in data['streams'] if s['codec_type'] == 'video')
    a = next(s for s in data['streams'] if s['codec_type'] == 'audio')
    expected_frames = round(len(tracks) * SEG * FPS)
    assert (v['width'], v['height'], v['pix_fmt'], v['codec_name']) == (W, H, 'yuv420p', 'h264')
    assert int(v['nb_frames']) == expected_frames, (v['nb_frames'], expected_frames)
    assert a['codec_name'] == 'aac' and a['channels'] == 2 and int(a['sample_rate']) == SR
    sp.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(movie), '-map', '0:v:0', '-map', '0:a:0', '-f', 'null', '-'], check=True)

    # 3 cols x 4 rows contact sheet
    cols, rows = 3, 4
    cw, ch = 420, 260
    board = Image.new('RGB', (cols * cw, rows * ch), (18, 20, 28))
    d = ImageDraw.Draw(board)
    f_cap = load_font(WENKAI_PATH, 20)
    with av.open(str(movie)) as cont:
        for i, m in enumerate(tracks):
            sec = i * SEG + 5.0
            cont.seek(round(sec * 1_000_000))
            frame = next(cont.decode(video=0))
            rgb = frame.to_ndarray(format='rgb24')
            thumb = Image.fromarray(rgb).resize((400, 225), Image.Resampling.LANCZOS)
            bx = (i % cols) * cw + 10
            by = (i // cols) * ch + 8
            board.paste(thumb, (bx, by))
            cap = strip_unsupported(f"{i + 1:02d} · {m['name']}", f_cap)
            d.text((bx + 4, by + 229), cap, font=f_cap, fill=(238, 236, 228), anchor='lt')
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

    # Parse all lyrics & pre-build track headers
    track_lyrics = []
    track_credits = []
    track_headers = []
    for i, (m, c) in enumerate(zip(tracks, cuts)):
        track_lyrics.append(parse_yrc(ROOT / 'lyric' / f"{m['stem']}.yrc"))
        track_credits.append(parse_lrc_credits(ROOT / 'lyric' / f"{m['stem']}.lrc"))
        track_headers.append(build_track_header_layer(i, m, c))

    ctx = gl.create_standalone_context(require=330)
    bg_prog = ctx.program(vertex_shader=BG_VERT, fragment_shader=BG_FRAG)
    bg_vao = ctx.vertex_array(bg_prog, [])
    quad_prog = ctx.program(vertex_shader=BG_VERT, fragment_shader=QUAD_FRAG)
    quad_vao = ctx.vertex_array(quad_prog, [])

    # Textures
    bg_tex = ctx.texture((W, H), 3, bg_dark.tobytes())
    bg_tex.filter = (gl.LINEAR, gl.LINEAR)
    cover_tex = ctx.texture(cover_card.size, 4, cover_card.tobytes())
    cover_tex.filter = (gl.LINEAR, gl.LINEAR)
    hdr_tex = ctx.texture((W, H), 4)
    hdr_tex.filter = (gl.LINEAR, gl.LINEAR)
    lyr_tex = ctx.texture((W, 480), 4)
    lyr_tex.filter = (gl.LINEAR, gl.LINEAR)
    rail_tex = ctx.texture((W, rail_h), 4)
    rail_tex.filter = (gl.LINEAR, gl.LINEAR)
    spec_tex = ctx.texture((1010, 64), 4)
    spec_tex.filter = (gl.LINEAR, gl.LINEAR)

    fbo_tex = ctx.texture((W, H), 3)
    fbo = ctx.framebuffer(color_attachments=[fbo_tex])

    raw_mp4 = work / 'picture.mp4'
    out_cont, stream, codec_name = open_encoder(raw_mp4)
    print(f'Rendering {round(len(tracks) * SEG * FPS)} frames @ {W}x{H} {FPS}fps using {codec_name}...', flush=True)

    seg_frames = round(SEG * FPS)
    half_fade_frames = round(FADE * FPS / 2.0)
    total_frames = len(tracks) * seg_frames
    spec_img = Image.new('RGBA', (1010, 64), (0, 0, 0, 0))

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

                # Crossfade alpha for track UI
                ui_alpha = 1.0
                if i > 0 and n - a_f < half_fade_frames:
                    ui_alpha = unit_cos((n - a_f) / max(1, half_fade_frames))
                elif i < len(tracks) - 1 and b_f - n <= half_fade_frames:
                    ui_alpha = unit_cos((b_f - n) / max(1, half_fade_frames))

                # Render dynamic karaoke + spectrum + top rail on CPU (fast small regions)
                lyr_img = render_karaoke_overlay(track_lyrics[i], track_credits[i], source_ms, accent, ui_alpha)
                lyr_tex.write(lyr_img.tobytes())

                # Spectrum bars (32 slim bars at x=830..1840)
                spec_img.paste((0, 0, 0, 0), (0, 0, 1010, 64))
                sd = ImageDraw.Draw(spec_img)
                b_vals = bands[n]
                for k in range(32):
                    bh = max(4, round(float(b_vals[k]) * 52))
                    bx = k * 18
                    sd.rounded_rectangle((bx, 60 - bh, bx + 7, 60), radius=3, fill=(*accent, round((110 + 130 * float(b_vals[k])) * ui_alpha)))
                spec_tex.write(spec_img.tobytes())

                # Composite top rail progress
                front_x = round(rail_left + rail_w * (n / total_frames))
                rail_comp = wash_img.copy()
                if front_x > 0:
                    rail_comp.paste(ink_img.crop((0, 0, min(W, front_x), rail_h)), (0, 0))
                rail_tex.write(rail_comp.tobytes())

                # GPU Pass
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

                # Draw cover card with subtle breathing scale
                scale = 1.0 + 0.012 * en
                cw = round(620 * scale)
                cx0 = 118 - (cw - 620) // 2
                cy0 = 230 - (cw - 620) // 2
                ctx.viewport = (cx0, H - cy0 - cw, cw, cw)
                cover_tex.use(1)
                quad_prog['tex'].value = 1
                quad_prog['alpha'].value = 1.0
                quad_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                # Track header
                ctx.viewport = (0, 0, W, H)
                hdr_tex.use(2)
                quad_prog['tex'].value = 2
                quad_prog['alpha'].value = ui_alpha
                quad_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                # Spectrum bars (placed under artist credits at x=830, y=428..492)
                ctx.viewport = (830, H - 486, 1010, 64)
                spec_tex.use(3)
                quad_prog['tex'].value = 3
                quad_prog['alpha'].value = 1.0
                quad_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                # Karaoke lyric stage (x=0..W, y=500..980)
                ctx.viewport = (0, H - 980, W, 480)
                lyr_tex.use(4)
                quad_prog['tex'].value = 4
                quad_prog['alpha'].value = 1.0
                quad_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                # Top progress rail (x=0..W, y=0..rail_h)
                ctx.viewport = (0, H - rail_h, W, rail_h)
                rail_tex.use(5)
                quad_prog['tex'].value = 5
                quad_prog['alpha'].value = 1.0
                quad_vao.render(gl.TRIANGLE_STRIP, vertices=4)

                # Readback RGB & encode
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
    verify_and_board(final_mp4, tracks, work)
    print('Done:', final_mp4, flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--work', type=Path, required=True)
    main(p.parse_args().work)
