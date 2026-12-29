/**
 * Main evaluation runner
 */

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import type { EvalCase, EvalResult, ModelReport, Provider } from './types.js';
import { CompositeScorer } from './scorers/index.js';
import { JsonlTracer, initOtel, recordSpan, shutdownOtel, generateReport } from './traces/index.js';

const __dirname = dirname(fileURLToPath(import.meta.url));

export interface RunOptions {
  provider: Provider;
  cases: EvalCase[];
  systemPrompt?: string;
  tracePath?: string;
  otel?: boolean;
  concurrency?: number;
  verbose?: boolean;
}

/** Load the AUM skill text as system prompt */
export function loadSystemPrompt(): string {
  const skillPath = join(__dirname, '../../aum/SKILL.md');
  return readFileSync(skillPath, 'utf-8');
}

/** Run evaluation against a provider */
export async function runEval(options: RunOptions): Promise<ModelReport> {
  const {
    provider,
    cases,
    systemPrompt = loadSystemPrompt(),
    tracePath,
    otel = false,
    verbose = false,
  } = options;

  const scorer = new CompositeScorer();
  const results: EvalResult[] = [];
  
  // Initialize tracing
  let tracer: JsonlTracer | null = null;
  if (tracePath) {
    tracer = new JsonlTracer(tracePath);
  }
  
  if (otel) {
    const otelInit = await initOtel();
    if (verbose && otelInit) {
      console.log('OTEL tracing enabled');
    }
  }

  // Run cases sequentially for now (could add concurrency later)
  for (const evalCase of cases) {
    if (verbose) {
      process.stdout.write(`Running ${evalCase.id}... `);
    }

    try {
      // Build prompt with context
      let prompt = evalCase.input;
      if (evalCase.context?.wordsmd) {
        prompt = `[Context: words.md contains]\n${evalCase.context.wordsmd}\n\n[User input]\n${prompt}`;
      }
      if (evalCase.context?.priorTurns) {
        prompt = `[Prior turns]\n${evalCase.context.priorTurns.join('\n')}\n\n[User input]\n${prompt}`;
      }

      const instructions = evalCase.suite === 'model'
        ? `${systemPrompt}

For this evaluation, role-play the text response using the supplied context. Tools
are unavailable. Do not actually execute any action. Start with the AUM status line
(OK, PARTIAL, or FAIL · ACTION), optionally fenced. Use the skill's standalone
Public reply when waiting for confirmation. Use "my reading:" on its own line
when the skill calls for a named reading.`
        : systemPrompt;
      const response = await provider.complete(prompt, instructions);
      const score = scorer.score(evalCase, response);
      
      const result: EvalResult = {
        case: evalCase,
        response,
        score,
        timestamp: new Date().toISOString(),
      };

      results.push(result);
      
      // Write trace
      if (tracer) {
        tracer.write(result, instructions);
      }
      if (otel) {
        recordSpan(result);
      }

      if (verbose) {
        console.log(score.passed ? '✓' : `✗ (${score.details})`);
      }
    } catch (err) {
      const errorMsg = err instanceof Error ? err.message : String(err);
      if (verbose) {
        console.log(`ERROR: ${errorMsg}`);
      }
      
      // Record failure
      const result: EvalResult = {
        case: evalCase,
        response: {
          text: `ERROR: ${errorMsg}`,
          usage: { promptTokens: 0, completionTokens: 0, totalTokens: 0 },
          latencyMs: 0,
          model: 'error',
          provider: provider.name,
        },
        score: {
          caseId: evalCase.id,
          actionMatch: false,
          extractedAction: null,
          confirmationCorrect: false,
          refuseGuessCorrect: false,
          passed: false,
          details: `Provider error: ${errorMsg}`,
        },
        timestamp: new Date().toISOString(),
      };
      results.push(result);
    }
  }

  // Cleanup
  if (tracer) {
    await tracer.close();
  }
  if (otel) {
    await shutdownOtel();
  }

  return generateReport(results);
}
