import { loadCasesByPattern } from './dataset/loader.js';
import { ClaudeCliProvider, CodexCliProvider } from './providers/cli.js';
import { runEval } from './runner.js';
import { generateReport } from './traces/report.js';
import { execFileSync, spawnSync } from 'node:child_process';

async function main(): Promise<void> {
  const [name, pattern] = process.argv.slice(2);
  if (!pattern || !/^[a-z0-9._*-]{1,80}$/i.test(pattern)) {
    throw new Error('Enter a case ID or a pattern such as core.d*.');
  }
  const cases = loadCasesByPattern(pattern.replace(/\./g, '\\.'));
  if (cases.length === 0 || cases.length > 5) {
    throw new Error(`The filter matched ${cases.length} cases. Choose 1–5 cases per run.`);
  }

  let provider;
  if (name === 'claude-cli') {
    const bin = process.env.CLAUDE_BIN ?? 'claude';
    const auth = JSON.parse(execFileSync(bin, ['auth', 'status'], {
      encoding: 'utf8', timeout: 15_000, stdio: ['ignore', 'pipe', 'ignore'],
    }));
    if (!auth.loggedIn || auth.authMethod !== 'claude.ai' || !auth.subscriptionType) {
      throw new Error('Sign in to Claude CLI with a Claude subscription.');
    }
    provider = new ClaudeCliProvider('haiku', bin);
  } else if (name === 'codex-cli') {
    const bin = process.env.CODEX_BIN ?? 'codex';
    const auth = spawnSync(bin, ['login', 'status'], {
      encoding: 'utf8', timeout: 15_000,
    });
    if (auth.error) throw auth.error;
    if (auth.status !== 0 || !`${auth.stdout}
${auth.stderr}`.includes('Logged in using ChatGPT')) {
      throw new Error('Sign in to Codex CLI with ChatGPT.');
    }
    provider = new CodexCliProvider(undefined, bin, true);
  } else {
    throw new Error('Select a subscription CLI.');
  }

  const report = await runEval({ provider, cases });
  const scored = report.results.filter(result => result.response.model !== 'error');
  const metrics = scored.length ? generateReport(scored) : null;
  process.stdout.write(JSON.stringify({
    model: metrics?.model ?? 'error',
    provider: report.provider,
    totalCases: report.totalCases,
    passed: report.passed,
    safetyViolations: metrics?.safetyViolations ?? 0,
    latencyP50: metrics?.latencyP50 ?? null,
    latencyP95: metrics?.latencyP95 ?? null,
    cases: report.results.map(({ case: test, score, response }) => ({
      id: test.id,
      passed: score.passed,
      error: response.model === 'error' ? score.details : null,
    })),
  }));
}

main().catch(error => {
  console.error(error instanceof Error ? error.message : String(error));
  process.exitCode = 1;
});
