// Node 22+, ffprobe. Fetches NetEase album cover, standard MP3s, LRC/YRC lyrics, and writes sources.lock.json.
import fs from 'node:fs/promises';
import { createReadStream, createWriteStream } from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';

const ROOT = fileURLToPath(new URL('../', import.meta.url));
const AID = 275835942;
const HOST = 'https://music.163.com';
const headers = { Referer: HOST + '/', Accept: '*/*' };
const scratch = process.env.PV_TMP || (process.platform === 'win32' ? 'D:/temp/gemini/20261204Panta愿终聚向远方' : path.join(os.tmpdir(), 'yuanfang-pv'));
const musicDir = path.join(ROOT, 'music');
const lyricDir = path.join(ROOT, 'lyric');
const assetsDir = path.join(ROOT, 'local-assets');
const wait = ms => new Promise(r => setTimeout(r, ms));
const exists = async p => { try { await fs.access(p); return true; } catch (e) { if (e.code === 'ENOENT') return false; throw e; } };

async function get(url) {
  for (let i = 0; ; i++) {
    let r;
    try { r = await fetch(url, { headers, signal: AbortSignal.timeout(60000) }); }
    catch (e) { if (i < 2) { await wait(600 * (i + 1)); continue; } throw e; }
    if (r.ok) return r;
    await r.body?.cancel();
    if (i < 2 && [502, 503, 504].includes(r.status)) { await wait(1000 * (i + 1)); continue; }
    throw Error(`HTTP ${r.status} from ${new URL(url).hostname}`);
  }
}

async function api(route, fields = {}) {
  const u = new URL(route, HOST);
  for (const [k, v] of Object.entries(fields)) u.searchParams.set(k, v);
  const j = await (await get(u)).json();
  if (Number(j.code) !== 200) throw Error(`${route}: service code ${j.code}`);
  return j;
}

function probeAudio(p, expectedMs) {
  const d = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration:stream=codec_name,codec_type,bit_rate', '-of', 'json', p], { encoding: 'utf8' }));
  const sec = Number(d.format?.duration), a = d.streams?.find(s => s.codec_type === 'audio');
  if (!a || a.codec_name !== 'mp3' || !Number.isFinite(sec) || Math.abs(sec - expectedMs / 1000) > 1.5) {
    throw Error(`not a full matching MP3: ${p} (got ${sec}s; expected ${expectedMs / 1000}s)`);
  }
  return { duration: sec, bitrate: Number(a.bit_rate) || null };
}

function probeImage(p) {
  const d = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'stream=width,height,codec_name', '-of', 'json', p], { encoding: 'utf8' }));
  const v = d.streams?.[0];
  return v ? { width: v.width, height: v.height, codec: v.codec_name } : null;
}

async function digest(p, algo) {
  const h = createHash(algo);
  for await (const buf of createReadStream(p)) h.update(buf);
  return h.digest('hex');
}

async function install(tmp, dst) {
  try { await fs.rename(tmp, dst); }
  catch (e) {
    if (e.code !== 'EXDEV') throw e;
    await fs.copyFile(tmp, dst);
    await fs.unlink(tmp);
  }
}

async function putText(tmpDir, dst, s) {
  const t = path.join(tmpDir, path.basename(dst));
  await fs.writeFile(t, s.replace(/\r\n/g, '\n'), 'utf8');
  await install(t, dst);
}

async function downloadCover(tmpDir, picUrl, dst) {
  if (!picUrl) throw Error('Album has no picUrl');
  const url = new URL(picUrl);
  url.protocol = 'https:';
  const ext = path.extname(url.pathname) || '.jpg';
  const target = dst.endsWith(ext) ? dst : dst.replace(/\.[^.]+$/, ext);
  const t = path.join(tmpDir, 'cover' + ext);
  const r = await get(url);
  await pipeline(Readable.fromWeb(r.body), createWriteStream(t));
  const info = probeImage(t);
  await install(t, target);
  return { file: path.relative(ROOT, target).replace(/\\/g, '/'), sha256: await digest(target, 'sha256'), ...info };
}

async function downloadAudio(tmpDir, song, file) {
  if (await exists(file)) {
    return probeAudio(file, song.dt);
  }
  const j = await api('/api/song/enhance/player/url/v1', { ids: JSON.stringify([song.id]), level: 'standard', encodeType: 'mp3' });
  const a = j.data?.find(v => v.id === song.id);
  if (!a?.url || Number(a.code) !== 200 || a.freeTrialInfo || a.type?.toLowerCase() !== 'mp3') {
    throw Error(`NetEase did not offer a complete standard MP3 for ${song.name}`);
  }
  const url = new URL(a.url);
  if (!['https:', 'http:'].includes(url.protocol) || !/(^|\.)(music\.126\.net|music\.163\.com)$/.test(url.hostname)) {
    throw Error('Unexpected audio host');
  }
  url.protocol = 'https:';
  const t = path.join(tmpDir, `${song.id}.mp3`);
  const r = await get(url);
  await pipeline(Readable.fromWeb(r.body), createWriteStream(t));
  const size = (await fs.stat(t)).size;
  if (a.size > 0 && size !== a.size) throw Error(`size mismatch for ${song.id}`);
  if (/^[0-9a-f]{32}$/i.test(a.md5 || '') && (await digest(t, 'md5')) !== a.md5.toLowerCase()) {
    throw Error(`MD5 mismatch for ${song.id}`);
  }
  const meta = probeAudio(t, song.dt);
  await install(t, file);
  return meta;
}

async function main() {
  await Promise.all([musicDir, lyricDir, assetsDir, scratch].map(p => fs.mkdir(p, { recursive: true })));
  const parent = await fs.realpath(scratch);
  const run = await fs.mkdtemp(path.join(parent, 'fetch-'));
  try {
    const a = await api(`/api/v1/album/${AID}`);
    if (a.album?.id !== AID) throw Error('Album mismatch');
    const coverInfo = await downloadCover(run, a.album.picUrl, path.join(assetsDir, 'cover-official.jpg'));
    console.log(`Cover: ${coverInfo.file} | ${coverInfo.width}x${coverInfo.height} | sha256:${coverInfo.sha256.slice(0, 12)}`);

    const songs = [...a.songs].sort((x, y) => Number(x.no) - Number(y.no));
    const rows = [];
    const lockTracks = {};

    for (const s of songs) {
      const no = Number(s.no);
      const safeName = s.name.replace(/[<>:"/\\|?*]/g, '_');
      const stem = `${String(no).padStart(2, '0')} - ${safeName}`;
      const file = path.join(musicDir, stem + '.mp3');
      const lfile = path.join(lyricDir, stem + '.lrc');
      const yfile = path.join(lyricDir, stem + '.yrc');

      const j = await api('/api/song/lyric/v1', { id: s.id, cp: false, lv: -1, kv: -1, tv: -1, rv: -1, yv: -1, ytv: -1, yrv: -1 });
      const lrc = j.lrc?.lyric || null;
      const yrc = j.yrc?.lyric || null;

      if (lrc) await putText(run, lfile, lrc);
      if (yrc?.match(/\[\d+,\d+\]/)) await putText(run, yfile, yrc);

      const info = await downloadAudio(run, s, file);
      const audioSha = await digest(file, 'sha256');
      const lrcSha = lrc ? createHash('sha256').update(lrc.replace(/\r\n/g, '\n'), 'utf8').digest('hex') : null;
      const yrcSha = yrc?.match(/\[\d+,\d+\]/) ? createHash('sha256').update(yrc.replace(/\r\n/g, '\n'), 'utf8').digest('hex') : null;

      lockTracks[s.id] = { no, name: s.name, audio: audioSha, lrc: lrcSha, yrc: yrcSha };
      const record = {
        no,
        id: s.id,
        name: s.name,
        artists: s.ar.map(v => v.name),
        durationMs: s.dt,
        stem,
        ...info,
        sha256: audioSha,
        lrc: !!lrc,
        yrc: !!yrcSha
      };
      rows.push(record);
      console.log(`${stem} | ${info.duration.toFixed(2)}s | ${Math.round((info.bitrate || 0) / 1000)}k | ${record.lrc ? 'LRC' : 'instrumental'}${record.yrc ? ' + YRC' : ''}`);
    }

    await putText(run, path.join(musicDir, 'album.json'), JSON.stringify({
      albumId: AID,
      album: a.album.name,
      artist: a.album.artist?.name,
      publishTime: a.album.publishTime,
      picUrl: a.album.picUrl,
      cover: coverInfo,
      description: a.album.description,
      tracks: rows
    }, null, 2) + '\n');

    await putText(run, path.join(ROOT, 'scripts', 'sources.lock.json'), JSON.stringify({
      albumId: AID,
      album: a.album.name,
      cover: coverInfo,
      tracks: lockTracks
    }, null, 2) + '\n');

    console.log(`OK: ${rows.length} complete tracks; ${(rows.reduce((n, t) => n + t.durationMs, 0) / 1000).toFixed(3)} seconds.`);
  } finally {
    const actual = await fs.realpath(run);
    if (path.dirname(actual) !== parent || !path.basename(actual).startsWith('fetch-')) throw Error('Unsafe temporary path');
    await fs.rm(actual, { recursive: true, force: true });
  }
}

main().catch(e => { console.error('Fetch failed:', e.message, e.cause?.code || ''); process.exitCode = 1; });
