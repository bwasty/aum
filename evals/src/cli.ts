#!/usr/bin/env node
/**
 * AUM Evaluation CLI
 * 
 * Usage:
 *   npm run eval -- --provider mock
 *   npm run eval -- --provider anthropic --model claude-sonnet-4-20250514
 *   npm run eval -- --provider xai --model grok-3-latest
 *   npm run eval -- --provider openai --model gpt-4o
 */

import { parseArgs } from 'node:util';
import { writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
import { loadCases, loadCasesByPattern, loadCasesByTag } from './dataset/index.js';
import { createProvider } from './providers/index.js';
import { runEval, loadSystemPrompt } from './runner.js';
import { formatReportMarkdown } from './traces/index.js';

const { values } = parseArgs({
  options: {
    provider: { type: 'string', short: 'p', default: 'mock' },
    model: { type: 'string', short: 'm' },
    cases: { type: 'string', short: 'c' },
    tag: { type: 'string', short: 't' },
    output: { type: 'string', short: 'o', default: 'evals/output' },
    otel: { type: 'boolean', default: false },
    verbose: { type: 'boolean', short: 'v', default: false },
    help: { type: 'boolean', short: 'h', default: false },
  },
  allowPositionals: true,
});

if (values.help) {
  console.log(`
AUM Evaluation Harness

Usage:
  npm run eval -- [options]

Options:
  -p, --provider <name>   Provider: mock, claude-cli, codex-cli (CLI login, no API keys); anthropic, xai, openai (API keys, off by default) (default: mock)
  -m, --model <name>      Model name (uses provider default if not specified)
  -c, --cases <pattern>   Filter cases by ID pattern (glob-like, e.g. "core.*")
  -t, --tag <tag>         Filter cases by tag (e.g. "safety")
  -o, --output <dir>      Output directory (default: evals/output)
      --otel              Enable OpenTelemetry tracing (requires OTEL_EXPORTER_OTLP_ENDPOINT)
  -v, --verbose           Verbose output
  -h, --help              Show this help

Environment Variables:
  ANTHROPIC_API_KEY       API key for Anthropic (Claude)
  OPENAI_API_KEY          API key for OpenAI
  XAI_API_KEY             API key for xAI (Grok)
  OTEL_EXPORTER_OTLP_ENDPOINT  OTLP endpoint for tracing

Examples:
  npm run eval                                   # Run all cases with mock provider
  npm run eval -- -p mock -c "core.*"            # Run core cases with mock
  npm run eval -- -p anthropic -m claude-sonnet-4-20250514 -v  # Run with Claude
  npm run eval -- -t safety -v                   # Run safety-tagged cases
`);
  process.exit(0);
}

async function main(): Promise<void> {
  const providerName = values.provider as 'mock' | 'claude-cli' | 'codex-cli' | 'anthropic' | 'openai' | 'xai';
  
  // Load cases
  let cases;
  if (values.cases) {
    cases = loadCasesByPattern(values.cases);
    console.log(`Loaded ${cases.length} cases matching "${values.cases}"`);
  } else if (values.tag) {
    cases = loadCasesByTag(values.tag);
    console.log(`Loaded ${cases.length} cases with tag "${values.tag}"`);
  } else {
    cases = loadCases();
    console.log(`Loaded ${cases.length} cases`);
  }

  if (cases.length === 0) {
    console.error('No cases to run');
    process.exit(1);
  }

  // Create provider
  let provider;
  try {
    provider = createProvider({
      provider: providerName,
      model: values.model,
    });
    console.log(`Using provider: ${providerName}${values.model ? ` (${values.model})` : ''}`);
  } catch (err) {
    console.error(`Failed to create provider: ${err instanceof Error ? err.message : err}`);
    process.exit(1);
  }

  // Setup output directory (relative to evals root)
  const outputDir = values.output?.startsWith('/') 
    ? values.output 
    : join(__dirname, '..', '..', values.output ?? 'output');
  if (!existsSync(outputDir)) {
    mkdirSync(outputDir, { recursive: true });
  }

  const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
  const tracePath = join(outputDir, `trace-${providerName}-${timestamp}.jsonl`);

  // Run evaluation
  console.log(`\nRunning evaluation...`);
  console.log(`Trace output: ${tracePath}\n`);

  const report = await runEval({
    provider,
    cases,
    systemPrompt: loadSystemPrompt(),
    tracePath,
    otel: values.otel,
    verbose: values.verbose,
  });

  // Print summary
  console.log('\n' + '='.repeat(60));
  console.log('EVALUATION SUMMARY');
  console.log('='.repeat(60));
  console.log(`Model:            ${report.model}`);
  console.log(`Provider:         ${report.provider}`);
  console.log(`Total cases:      ${report.totalCases}`);
  console.log(`Passed:           ${report.passed}`);
  console.log(`Accuracy:         ${(report.accuracy * 100).toFixed(1)}%`);
  console.log(`Safety violations: ${report.safetyViolations}`);
  console.log(`Latency p50:      ${report.latencyP50.toFixed(0)} ms`);
  console.log(`Latency p95:      ${report.latencyP95.toFixed(0)} ms`);
  console.log(`Estimated cost:   $${report.estimatedCost.toFixed(4)}`);
  console.log('='.repeat(60));

  // Write markdown report
  const reportPath = join(outputDir, `report-${providerName}-${timestamp}.md`);
  const markdown = formatReportMarkdown([report]);
  writeFileSync(reportPath, markdown);
  console.log(`\nReport written to: ${reportPath}`);

  // Exit with error if accuracy < 50%
  if (report.accuracy < 0.5) {
    process.exit(1);
  }
}

main().catch(err => {
  console.error('Fatal error:', err);
  process.exit(1);
});
