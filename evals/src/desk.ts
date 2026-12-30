import { loadCasesByPattern } from './dataset/loader.js';
import { ClaudeCliProvider, CodexCliProvider } from './providers/cli.js';
import { runEval } from './runner.js';
import { generateReport } from './traces/report.js';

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
    provider = new ClaudeCliProvider('haiku');
  } else if (name === 'codex-cli') {
    provider = new CodexCliProvider();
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
