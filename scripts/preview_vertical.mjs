// Build 120s Vertical Preview MV (1080x1920, 60fps) using uv + Python 3.12 + ModernGL + FFmpeg.
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';

const root = fileURLToPath(new URL('../', import.meta.url));
const parent = path.resolve(process.env.PV_TMP || (process.platform === 'win32' ? 'D:/temp/gemini/20261204Panta愿终聚向远方' : path.join(os.tmpdir(), 'yuanfang-pv')));
await fs.mkdir(parent, { recursive: true });
const expected = await fs.realpath(parent);
const work = await fs.mkdtemp(path.join(expected, 'vpreview-'));
const env = { ...process.env, TMP: work, TEMP: work, TMPDIR: work, PYTHONDONTWRITEBYTECODE: '1', PYTHONUTF8: '1' };

function run(cmd, args) {
  const r = spawnSync(cmd, args, { cwd: root, env, stdio: 'inherit' });
  if (r.error) throw r.error;
  if (r.status !== 0) throw Error(`${path.basename(cmd)} exited ${r.status ?? r.signal}`);
}

try {
  const venv = path.join(work, 'venv');
  const py = path.join(venv, process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  run('uv', ['venv', '--python', '3.12', venv]);
  run('uv', ['pip', 'install', '--python', py, '-r', path.join(root, 'scripts', 'requirements.txt')]);
  run(py, ['-B', '-X', 'utf8', path.join(root, 'scripts', 'preview_vertical.py'), '--work', work]);
} finally {
  const actual = await fs.realpath(work);
  if (path.dirname(actual) !== expected || !path.basename(actual).startsWith('vpreview-')) {
    throw Error('Unsafe temporary path');
  }
  await fs.rm(actual, { recursive: true, force: true, maxRetries: 4, retryDelay: 300 });
}
