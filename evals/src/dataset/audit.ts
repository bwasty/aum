import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { isAbsolute, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadCases } from './loader.js';
import { parseStatus } from '../scorers/exact-match.js';

const configured = process.env.AUM_BIN ?? 'aum';
const bin = configured.includes('/') && !isAbsolute(configured) ? resolve(configured) : configured;
const data = fileURLToPath(new URL('../../../aum/aum-data', import.meta.url));
const root = mkdtempSync(join(tmpdir(), 'aum-oracle-'));
const cases = loadCases().filter(test => test.suite === 'cli');
let failures = 0;

try {
  for (const test of cases) {
    const cwd = join(root, test.id);
    const home = join(cwd, 'home');
    mkdirSync(home, { recursive: true });
    const env = {
      PATH: process.env.PATH,
      HOME: home,
      AUM_HOME: home,
      AUM_ROOT: data,
      AUM_AGENT: 'false',
      GIT_CONFIG_GLOBAL: '/dev/null',
      GIT_CONFIG_NOSYSTEM: '1',
      TERM: 'dumb',
      NO_COLOR: '1',
    };
    if (test.context?.gitRepo) {
      const git = spawnSync('git', ['init', '-q'], { cwd, env, encoding: 'utf8' });
      if (git.status !== 0) throw new Error(git.error?.message ?? git.stderr);
    }
    const result = spawnSync(bin, ['--json', test.input], { cwd, env, encoding: 'utf8', timeout: 5000 });
    if (result.error) throw result.error;
    const output = JSON.parse(result.stdout) as { code: string; text: string };
    const action = parseStatus(output.text)?.action;
    const code = test.expected.status ?? ['OK', 'PARTIAL', 'FAIL'][test.expected.exitCode ?? 0];
    const valid = output.code === code && action === test.expected.action;
    if (!valid) failures++;
    console.log(`${valid ? 'ok' : 'FAIL'} ${test.id} · ${output.code} · ${action}`);
  }
} finally {
  rmSync(root, { recursive: true, force: true });
}
console.log(`${cases.length - failures}/${cases.length} CLI cases match the Rust oracle`);
process.exitCode = failures ? 1 : 0;
