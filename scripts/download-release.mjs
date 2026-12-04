import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';

// Usage: node scripts/download-release.mjs [destination]
const tag = 'v5.4.1';
const repo = 'SomeVincentZyuMaths/pantaq-yuanfang-pv';
const destination = process.argv[2]
  ? resolve(process.argv[2])
  : fileURLToPath(new URL('../output/v5.4.1/', import.meta.url));
const result = spawnSync('gh', [
  'release', 'download', tag, '--repo', repo, '--dir', destination, '--skip-existing',
  '--pattern', 'P1-preview-v5.4.1.mp4', '--pattern', 'P2-full-album-v5.4.1.mp4',
  '--pattern', 'cover-v5.4.1.jpg',
], { stdio: 'inherit' });
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
