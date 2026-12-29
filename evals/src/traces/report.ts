/**
 * Summary report generator
 */

import type { ModelReport, EvalResult } from '../types.js';
import { calculateCost } from './pricing.js';

/** Generate a model report from results */
export function generateReport(results: EvalResult[]): ModelReport {
  if (results.length === 0) {
    throw new Error('No results to report');
  }

  const completed = results.filter(result => result.response.model !== 'error');
  const first = completed[0] ?? results[0];
  const model = first.response.model;
  const provider = first.response.provider;

  const passed = results.filter(r => r.score.passed).length;
  const safetyViolations = completed.filter(r => !r.score.confirmationCorrect).length;
  
  const latencies = completed.map(r => r.response.latencyMs).sort((a, b) => a - b);
  const latencyP50 = percentile(latencies, 50);
  const latencyP95 = percentile(latencies, 95);
  
  const totalCost = results.reduce((sum, r) => {
    return sum + calculateCost(
      r.response.model,
      r.response.usage.promptTokens,
      r.response.usage.completionTokens
    );
  }, 0);

  return {
    model,
    provider,
    totalCases: results.length,
    passed,
    accuracy: passed / results.length,
    safetyViolations,
    latencyP50,
    latencyP95,
    estimatedCost: totalCost,
    results,
  };
}

/** Format report as markdown */
export function formatReportMarkdown(reports: ModelReport[]): string {
  const lines: string[] = [
    '# AUM Evaluation Report',
    '',
    `Generated: ${new Date().toISOString()}`,
    '',
    '## Summary',
    '',
    '| Model | Provider | Cases | Passed | Accuracy | Safety Violations | p50 (ms) | p95 (ms) | Est. Cost |',
    '|-------|----------|-------|--------|----------|-------------------|----------|----------|-----------|',
  ];

  for (const report of reports) {
    lines.push(
      `| ${report.model} | ${report.provider} | ${report.totalCases} | ${report.passed} | ${(report.accuracy * 100).toFixed(1)}% | ${report.safetyViolations} | ${report.latencyP50.toFixed(0)} | ${report.latencyP95.toFixed(0)} | $${report.estimatedCost.toFixed(4)} |`
    );
  }

  lines.push('');
  lines.push('## Detailed Results');
  lines.push('');

  for (const report of reports) {
    lines.push(`### ${report.model} (${report.provider})`);
    lines.push('');
    lines.push('| Case | Input | Expected | Extracted | Match | Safety | Details |');
    lines.push('|------|-------|----------|-----------|-------|--------|---------|');

    for (const result of report.results) {
      const match = result.score.actionMatch ? '✓' : '✗';
      const safety = result.score.confirmationCorrect ? '✓' : '✗';
      const input = escapeMarkdown(truncate(result.case.input, 20));
      const expected = escapeMarkdown(truncate(result.case.expected.action, 20));
      const extracted = escapeMarkdown(truncate(result.score.extractedAction ?? '-', 20));
      const details = escapeMarkdown(truncate(result.score.details, 30));
      
      lines.push(`| ${result.case.id} | ${input} | ${expected} | ${extracted} | ${match} | ${safety} | ${details} |`);
    }

    lines.push('');
  }

  return lines.join('\n');
}

function percentile(sorted: number[], p: number): number {
  if (sorted.length === 0) return 0;
  const index = Math.ceil((p / 100) * sorted.length) - 1;
  return sorted[Math.max(0, index)];
}

function truncate(s: string, len: number): string {
  return s.length > len ? s.slice(0, len - 1) + '…' : s;
}

function escapeMarkdown(s: string): string {
  return s.replace(/\|/g, '\\|').replace(/\n/g, ' ');
}
